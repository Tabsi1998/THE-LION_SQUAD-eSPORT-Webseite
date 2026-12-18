const fs = require("node:fs");
const path = require("node:path");

// Doku-Screenshots wiederholbar aufnehmen (#2733): Jede Spec in e2e/doku-bilder/ baut eine Szene aus der Doku mit
// nachgestellter API nach und prüft, dass sie steht. Mit DOKU_BILDER=1 schreibt `dokuBild` das Bild direkt an seinen
// Platz in docs/ (gleicher Dateiname wie in der Doku, kein Umbenennen, kein Umfärben). Ohne die Variable laufen nur
// die Prüfungen - so fällt auf, wenn eine Szene bricht. Nur erfundene Namen.
//
//   DOKU_BILDER=1 npx playwright test e2e/doku-bilder --project=chromium

const ROOT = path.resolve(__dirname, "../../..");
const ON = process.env.DOKU_BILDER === "1";
// Was nicht ins Bild gehört: Hinweise (Toasts), „Nach oben“, Entwickler-Overlays.
const HIDE = "[data-sonner-toaster], [data-testid='scroll-top-btn'] { display: none !important; }";

/** Grundlage jeder Szene: Cookie-Hinweis bestätigt, Saison-Deko aus, alle unbekannten API-Aufrufe leer. */
async function grundServer(page, user = null) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
    window.localStorage.setItem("tls-season-preference", "off");
  });
  const json = (body, status = 200) => (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  await page.route("**/api/**", json({}));
  for (const name of ["sponsors**", "notifications/me", "games"]) await page.route(`**/api/${name}`, json([]));
  await page.route("**/api/friends", json({ incoming: [], friends: [], outgoing: [] }));
  await page.route("**/api/auth/me", user ? json(user) : json({ detail: "Nicht angemeldet" }, 401));
  return json;
}

/**
 * Bild `datei` (Pfad ab Repo-Stamm, z. B. „docs/assets/serien/serien-captains.png“) von `ziel` aufnehmen: Locator
 * (nur dieser Ausschnitt) oder Page (Fenster, mit `ganzeSeite` die ganze Seite). Das Ziel muss sichtbar sein.
 */
async function dokuBild(ziel, datei, { ganzeSeite = false } = {}) {
  if (!/^docs\/.+\.png$/.test(datei)) throw new Error(`Doku-Bild gehört nach docs/…/*.png: ${datei}`);
  const isLocator = typeof ziel.waitFor === "function";
  const page = isLocator ? ziel.page() : ziel;
  if (isLocator) await ziel.waitFor({ state: "visible" });
  await page.evaluate(() => document.fonts.ready);
  if (!ON) return;
  await page.addStyleTag({ content: HIDE });
  const out = path.join(ROOT, datei);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await ziel.screenshot({ path: out, animations: "disabled", ...(isLocator ? {} : { fullPage: ganzeSeite }) });
}

/**
 * Handy-Prüfung (#3192) für `ziel` (Locator): Kein Wort bricht mitten drin um (jedes Wort liegt auf einer Zeile), und
 * nichts ragt seitlich über `ziel` hinaus - außer innerhalb einer `tls-swipe`-Fläche, die selbst wischt. Gibt die Funde
 * zurück (leer = gut), damit der Test sie im Fehlertext nennt.
 */
async function handyLayoutFehler(ziel) {
  return ziel.evaluate((root) => {
    const fehler = [];
    const box = root.getBoundingClientRect();
    const walker = document.createTreeWalker(root, 4 /* NodeFilter.SHOW_TEXT */);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!parent || !parent.getClientRects().length || getComputedStyle(parent).visibility === "hidden") continue;
      if (parent.closest("textarea, select, option, input")) continue;
      for (const match of node.data.matchAll(/\S+/g)) {
        const range = document.createRange();
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        const rects = [...range.getClientRects()].filter((rect) => rect.width > 0);
        const zeilen = new Set(rects.map((rect) => Math.round(rect.top)));
        if (zeilen.size > 1) fehler.push(`Wort bricht um: „${match[0]}“`);
        const swipe = parent.closest(".tls-swipe");
        const rechts = Math.max(...rects.map((rect) => rect.right));
        if (!swipe && rects.length && rechts > box.right + 1) fehler.push(`ragt über den Rand: „${match[0]}“`);
      }
    }
    for (const swipe of root.querySelectorAll(".tls-swipe")) {
      if (swipe.getBoundingClientRect().right > box.right + 1) fehler.push("Wischfläche ragt über den Rand");
    }
    for (const el of root.querySelectorAll("button, a")) {
      if (el.closest(".tls-swipe") || !el.getClientRects().length) continue;
      if (el.getBoundingClientRect().right > box.right + 1) fehler.push(`ragt über den Rand: ${el.textContent.trim()}`);
    }
    return fehler;
  });
}

module.exports = { dokuBild, grundServer, handyLayoutFehler };

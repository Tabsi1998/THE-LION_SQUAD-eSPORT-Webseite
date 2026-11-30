const fs = require("node:fs");
const path = require("node:path");
const { test, expect } = require("@playwright/test");
const { mockLongApi, PAGES, PAGES_STAGE1 } = require("./fixtures/longTextMocks");

// Nichts Wichtiges mit „…“ (#1314, Teil 1): Auf Start, News, Events, Kalender, Verein, Galerie, Hilfe, Glocke, Kopf,
// Suche und Verwaltung steht bei 320, 390 und 1440 px kein Titel, Name, Datum, Ort, Zustand oder keine Rolle mit „…“ -
// mit langen, aber echten Werten (e2e/fixtures/longTextMocks.js). Gekürzt werden dürfen nur Vorschau-Texte (Absätze und
// Vorschau-Zeilen), die Balken im Monatsraster und der eigene Name im Kopf (beide ganz im title). Dazu: kein seitliches
// Scrollen. Die API ist nachgestellt, es geht nie ins Netz.
// Stufe 1: Turnierliste, Turnier- und Fast-Lap-Seite, Über uns, Vorstand, Dashboard und Profil bei 360, 390 und 1440 px;
// dazu bricht der Seitentitel neben dem Teilen-Knopf nie mitten im Wort um („Crosspla / y Cup“). Mit
// NO_ELLIPSIS_SHOTS=<Ordner> legt Stufe 1 Bildschirmfotos ab.

const WIDTHS = [[320, 700], [390, 844], [1440, 900]];
const WIDTHS_STAGE1 = [[360, 760], [390, 844], [1440, 900]];
const SHOTS = process.env.NO_ELLIPSIS_SHOTS || "";

/** Sichtbare Elemente, deren Text abgeschnitten ist (text-overflow: ellipsis oder line-clamp), ohne die erlaubten. */
function cutTexts() {
  const allowed = (el) => el.matches("p")
    || /-preview-/.test(el.getAttribute("data-testid") || "")
    || Boolean(el.closest('[data-testid^="calendar-bar-"], [data-testid="nav-user"]'));
  const found = [];
  for (const el of document.querySelectorAll("body *")) {
    if (!el.getClientRects().length) continue;
    const style = window.getComputedStyle(el);
    if (style.visibility === "hidden") continue;
    const ellipsis = style.textOverflow === "ellipsis" && el.scrollWidth > el.clientWidth + 1;
    const clamp = style.webkitLineClamp && style.webkitLineClamp !== "none" && el.scrollHeight > el.clientHeight + 1;
    if (!ellipsis && !clamp) continue;
    const text = (el.textContent || "").trim();
    if (!text || allowed(el)) continue;
    found.push(`${el.closest("[data-testid]")?.getAttribute("data-testid") || el.tagName}: ${text.slice(0, 50)}`);
  }
  return found;
}

/**
 * Wörter im Element, die über zwei Zeilen laufen - nur solche, die allein in die Zeile der Seite passen würden (Breite
 * der Zeile um den Titel, samt Platz des Teilen-Knopfs). Nach einem Bindestrich („24h-“ / „Layout“) darf es umbrechen.
 */
function brokenWords(testId) {
  const el = document.querySelector(`[data-testid="${testId}"]`);
  if (!el) return [`${testId} fehlt`];
  const width = (el.parentElement || el).getBoundingClientRect().width;
  const broken = [];
  const walker = document.createTreeWalker(el, window.NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    for (const match of node.textContent.matchAll(/[^\s-]+-?/g)) {
      const range = document.createRange();
      range.setStart(node, match.index);
      range.setEnd(node, match.index + match[0].length);
      const rects = [...range.getClientRects()].filter((rect) => rect.width > 0);
      const lines = new Set(rects.map((rect) => Math.round(rect.top)));
      const total = rects.reduce((sum, rect) => sum + rect.width, 0);
      if (lines.size > 1 && total <= width) broken.push(match[0]);
    }
  }
  return broken;
}

async function open(page, item) {
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await mockLongApi(page, { user: item.user });
  await page.goto(item.path);
  if (item.ready) await expect(page.getByTestId(item.ready).first()).toBeVisible({ timeout: 15_000 });
  else await expect(page.locator("h1").first()).toBeVisible({ timeout: 15_000 });
  if (item.prepare) await item.prepare(page);
  await page.evaluate(() => document.fonts?.ready);
}

async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
}

test.describe("Nichts Wichtiges mit „…“", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breiten werden hier selbst gesetzt");
  test.use({ reducedMotion: "reduce" });

  for (const item of PAGES) {
    test(`${item.key}: kein Titel, Name oder Datum abgeschnitten, kein seitliches Scrollen`, async ({ page }) => {
      test.setTimeout(90_000);
      for (const [width, height] of WIDTHS) {
        await page.setViewportSize({ width, height });
        await open(page, item);
        expect(await page.evaluate(cutTexts), `${item.path} bei ${width} px`).toEqual([]);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect(overflow, `${item.path} bei ${width} px: kein Querlauf`).toBeLessThanOrEqual(1);
      }
    });
  }

  for (const item of PAGES_STAGE1) {
    test(`Stufe 1 – ${item.key}: nichts abgeschnitten, kein Wort im Titel zerrissen, kein seitliches Scrollen`, async ({ page }) => {
      test.setTimeout(90_000);
      for (const [width, height] of WIDTHS_STAGE1) {
        await page.setViewportSize({ width, height });
        await open(page, item);
        await shot(page, `${item.key}-${width}`);
        // Weich: jede Breite meldet ihre Funde, auch wenn eine schmalere schon etwas gefunden hat.
        expect.soft(await page.evaluate(cutTexts), `${item.path} bei ${width} px`).toEqual([]);
        if (item.title) expect.soft(await page.evaluate(brokenWords, item.title), `${item.path} bei ${width} px: Titel nur an Wortgrenzen`).toEqual([]);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect.soft(overflow, `${item.path} bei ${width} px: kein Querlauf`).toBeLessThanOrEqual(1);
      }
    });
  }
});

const fs = require("node:fs");
const path = require("node:path");
const { test, expect } = require("@playwright/test");
const { mockLongApi, PAGES, PAGES_STAGE1, F_BOARD, F_BOARD_BEST, LEADERBOARD_PATH } = require("./fixtures/longTextMocks");
const { mockStage2Api, PAGES_STAGE2 } = require("./fixtures/longTextMocksStage2");

// Nichts Wichtiges mit „…“ (#1314, Teil 1): Auf Start, News, Events, Kalender, Verein, Galerie, Hilfe, Glocke, Kopf,
// Suche und Verwaltung steht bei 320, 390 und 1440 px kein Titel, Name, Datum, Ort, Zustand oder keine Rolle mit „…“ -
// mit langen, aber echten Werten (e2e/fixtures/longTextMocks.js). Gekürzt werden dürfen nur Vorschau-Texte (Absätze und
// Vorschau-Zeilen), die Balken im Monatsraster und der eigene Name im Kopf (beide ganz im title). Dazu: kein seitliches
// Scrollen. Die API ist nachgestellt, es geht nie ins Netz.
// Stufe 1: Turnierliste, Turnier- und Fast-Lap-Seite, Über uns, Vorstand, Dashboard und Profil bei 360, 390, 768 und
// 1440 px (einzelne Seiten dazu bei kritischen Breiten). Kein Wort reißt mitten im Wort - in keinem sichtbaren Text der
// Seite, auch nicht im Seitentitel neben dem Teilen-Knopf („Crosspla / y Cup“) und im Band „Neue Bestzeit!“. Mit
// NO_ELLIPSIS_SHOTS=<Ordner> legen Stufe 1 und 2 Bildschirmfotos ab.
// Stufe 2: Turnierbaum, Spielplan, Spielseite, Teamliste und Teamseite, Erfolge, Mitglieder, Spieler, Partner, Server
// und Nachrichten (e2e/fixtures/longTextMocksStage2.js) - dieselben Prüfungen, dazu gleich hohe Karten in einer Reihe.

const WIDTHS = [[320, 700], [390, 844], [1440, 900]];
const WIDTHS_STAGE1 = [[360, 760], [390, 844], [768, 1024], [1440, 900]];
const SHOTS = process.env.NO_ELLIPSIS_SHOTS || "";

/** Sichtbare Elemente, deren Text abgeschnitten ist (text-overflow: ellipsis oder line-clamp), ohne die erlaubten. */
function cutTexts() {
  const allowed = (el) => el.matches("p")
    || /-preview-/.test(el.getAttribute("data-testid") || "")
    || Boolean(el.closest('[data-testid^="calendar-bar-"], [data-testid="nav-user"], [data-preview]'));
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

/**
 * Wörter in allen sichtbaren Texten der Seite (oder unter `root`), die mitten im Wort über zwei Zeilen laufen, obwohl
 * sie allein in die Zeile der Seite (Breite minus 2 × 16 px Rand) passen würden - etwa ein Name in einer zu schmalen
 * Spalte („Papadopoulo/s-“) oder „TURNIER/E“ in einer zu schmalen Kachel. Erlaubt: Umbruch nach Bindestrich, Strich
 * oder Schrägstrich und die deutsche Silbentrennung mit Trennstrich (`hyphens: auto` ab zehn Buchstaben, `tls-wrap`).
 * Spielernamen mit Unterstrich („xX_Nebelwolf_Xx.Rudel“) sind kein Wort aus dem Wörterbuch - sie dürfen direkt nach
 * `_`, `.`, `-` und `@` umbrechen (<BreakableName>), nicht mitten im Teil. Unsichtbare und nur für Vorlesehilfen
 * gedachte Texte (1 px) zählen nicht.
 *
 * Review (Stufe 2): Trennen heißt Trennstrich. Passt ein Wort ab zehn Buchstaben auch getrennt nicht in seine Spalte
 * (jede Silbe breiter als der Platz, „Weltmeister-schafts…“ in 73 px), bricht der Browser es per `overflow-wrap:
 * anywhere` ohne Trennstrich - das ist ein Zwangsbruch und wird gemeldet. Erkannt an einem unsichtbaren Klon des
 * Kastens mit `overflow-wrap: normal`: bleibt das Wort dort in einer Zeile und ragt aus dem Kasten, hat erst das
 * „anywhere“ es zerrissen. Kann der Browser gar nicht trennen (kein Wörterbuch), gilt die Regel ab zehn Buchstaben.
 */
function brokenTexts(root) {
  const scope = root ? document.querySelector(root) : document.body;
  if (!scope) return [`${root} fehlt`];
  const limit = document.documentElement.clientWidth - 32;
  const found = new Set();
  const probe = document.createElement("div");
  probe.lang = "de";
  probe.style.cssText = "position:absolute;visibility:hidden;left:0;top:0;width:60px;font:16px sans-serif;hyphens:auto;-webkit-hyphens:auto;overflow-wrap:normal";
  probe.textContent = "Vereinsmitglieder";
  document.body.appendChild(probe);
  const canHyphenate = probe.scrollWidth <= probe.clientWidth + 1;
  probe.remove();
  const sheet = document.createElement("style");
  sheet.textContent = "[data-break-probe], [data-break-probe] * { overflow-wrap: normal !important; word-break: normal !important; }";
  document.head.appendChild(sheet);
  /** Würde das Wort ohne „anywhere“ aus seinem Kasten ragen? (Klon mit gleicher Breite, Pfad zum Textknoten) */
  const forcedBreak = (node, start, length) => {
    let box = node.parentElement;
    while (box.parentElement && window.getComputedStyle(box).display === "inline") box = box.parentElement;
    const path = [];
    for (let current = node; current !== box; current = current.parentNode) path.unshift([...current.parentNode.childNodes].indexOf(current));
    const clone = box.cloneNode(true);
    clone.setAttribute("data-break-probe", "");
    clone.removeAttribute("data-testid");
    clone.style.position = "absolute";
    clone.style.visibility = "hidden";
    clone.style.left = "0";
    clone.style.top = "0";
    clone.style.boxSizing = "border-box";
    clone.style.width = `${box.getBoundingClientRect().width}px`;
    clone.style.maxWidth = "none";
    box.parentElement.appendChild(clone);
    let text = clone;
    for (const index of path) text = text.childNodes[index];
    let block = text.parentElement;
    while (block !== clone && window.getComputedStyle(block).display === "inline") block = block.parentElement;
    const blockStyle = window.getComputedStyle(block);
    const right = block.getBoundingClientRect().right - parseFloat(blockStyle.paddingRight) - parseFloat(blockStyle.borderRightWidth);
    const range = document.createRange();
    range.setStart(text, start);
    range.setEnd(text, start + length);
    const rects = [...range.getClientRects()].filter((rect) => rect.width > 0.5);
    const tops = [];
    for (const rect of rects) if (!tops.some((top) => Math.abs(top - rect.top) < 3)) tops.push(rect.top);
    const overflows = tops.length < 2 && rects.some((rect) => rect.right > right + 1);
    clone.remove();
    return overflows;
  };
  /** Das Zeichen vor jedem Zeilenwechsel im Wort - so steht fest, wo es umgebrochen ist. */
  const lineBreaks = (node, start, text) => {
    const chars = [];
    let previous = null;
    for (let index = 0; index < text.length; index += 1) {
      const range = document.createRange();
      range.setStart(node, start + index);
      range.setEnd(node, start + index + 1);
      const rect = [...range.getClientRects()].find((box) => box.width > 0.5);
      if (!rect) continue;
      if (previous !== null && Math.abs(rect.top - previous) >= 3) chars.push(text[index - 1]);
      previous = rect.top;
    }
    return chars;
  };
  const walker = document.createTreeWalker(scope, window.NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const parent = node.parentElement;
    if (!parent || !node.textContent.trim() || parent.closest("script, style, noscript, template")) continue;
    if (parent.getBoundingClientRect().width < 2) continue;
    const style = window.getComputedStyle(parent);
    if (style.visibility === "hidden") continue;
    const hyphenates = (style.hyphens || style.webkitHyphens) === "auto";
    for (const match of node.textContent.matchAll(/[^\s\-/–—]+[-/–—]?/g)) {
      const range = document.createRange();
      range.setStart(node, match.index);
      range.setEnd(node, match.index + match[0].length);
      const rects = [...range.getClientRects()].filter((rect) => rect.width > 0.5);
      if (rects.length < 2) continue;
      const tops = [];
      for (const rect of rects) if (!tops.some((top) => Math.abs(top - rect.top) < 3)) tops.push(rect.top);
      if (tops.length < 2) continue;
      const total = rects.reduce((sum, rect) => sum + rect.width, 0);
      if (total > limit) continue;
      // Benutzernamen (Review Stufe 2): ein Umbruch direkt nach `_`, `.`, `-` oder `@` ist erlaubt (<BreakableName>
      // setzt dort <wbr>) - bricht das Wort sonst irgendwo, zählt es, auch mit Unterstrich („xX_Nebelwolf_Xx.Rud / el“).
      if (lineBreaks(node, match.index, match[0]).every((char) => "_.-@".includes(char))) continue;
      const word = match[0].replace(/[-/–—]$/, "");
      if (hyphenates && word.length >= 10 && (!canHyphenate || !forcedBreak(node, match.index, word.length))) continue;
      found.add(`${parent.closest("[data-testid]")?.getAttribute("data-testid") || parent.tagName}: ${match[0]}`);
    }
  }
  sheet.remove();
  return [...found];
}

/** Wörter mit eigenem Bindestrich, die im Element über zwei Zeilen laufen („Herbst- / LAN 2026“, Review K2). */
function splitPhrases([testId, phrases]) {
  const el = document.querySelector(`[data-testid="${testId}"]`);
  if (!el) return [`${testId} fehlt`];
  const split = [];
  const walker = document.createTreeWalker(el, window.NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    for (const phrase of phrases) {
      const at = node.textContent.indexOf(phrase);
      if (at < 0) continue;
      const range = document.createRange();
      range.setStart(node, at);
      range.setEnd(node, at + phrase.length);
      const tops = [];
      for (const rect of range.getClientRects()) if (rect.width > 0.5 && !tops.some((top) => Math.abs(top - rect.top) < 3)) tops.push(rect.top);
      if (tops.length > 1) split.push(phrase);
    }
  }
  return split;
}

/** Raster mit zwei Spalten und ungerader Kachelzahl, deren letzte Kachel allein eine halbe Zeile füllt (Review K7). */
function loneTiles(testIds) {
  const found = [];
  for (const testId of testIds) {
    const grid = document.querySelector(`[data-testid="${testId}"]`);
    if (!grid) continue;
    const columns = window.getComputedStyle(grid).gridTemplateColumns.split(" ").filter(Boolean).length;
    const tiles = [...grid.children].filter((tile) => tile.getClientRects().length);
    if (columns !== 2 || tiles.length % 2 === 0) continue;
    const last = tiles[tiles.length - 1].getBoundingClientRect().width;
    if (last < grid.getBoundingClientRect().width - 1) found.push(`${testId}: letzte von ${tiles.length} Kacheln halb breit`);
  }
  return found;
}

/** Elemente (`selector`), die in mehr als einer Zeile stehen - etwa eine Rolle, die nie getrennt werden darf. */
function multiLine(selector) {
  return [...document.querySelectorAll(selector)].filter((el) => el.getClientRects().length).filter((el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    const tops = [];
    for (const rect of range.getClientRects()) if (rect.width > 0.5 && !tops.some((top) => Math.abs(top - rect.top) < 3)) tops.push(rect.top);
    return tops.length > 1;
  }).map((el) => `${el.getAttribute("data-testid") || el.tagName}: ${el.textContent.trim()}`);
}

/**
 * Wischleiste (`selector`, Review Stufe 2): läuft sie über den Rand, ist das erste angeschnittene Bild deutlich zu sehen
 * (30 bis 85 %) - als Hinweis zum Wischen, nicht nur ein Streifen und nicht so, dass der Rand genau zwischen zwei Bildern liegt.
 */
function weakPeek([selector, item]) {
  const strip = document.querySelector(selector);
  if (!strip || strip.scrollWidth <= strip.clientWidth + 1) return [];
  const edge = strip.getBoundingClientRect().right;
  for (const face of strip.querySelectorAll(item)) {
    const rect = face.getBoundingClientRect();
    if (rect.right <= edge) continue;
    const shown = Math.max(0, edge - rect.left) / rect.width;
    return shown >= 0.3 && shown <= 0.85 ? [] : [`${selector}: das angeschnittene Bild ist zu ${Math.round(shown * 100)} % zu sehen`];
  }
  return [];
}

/** Karten (`selector`), die nebeneinander in einer Reihe stehen, aber verschieden hoch sind - Raster ohne gleiche Höhe. */
function unevenRows(selector) {
  const cards = [...document.querySelectorAll(selector)].filter((card) => card.getClientRects().length);
  const rows = new Map();
  for (const card of cards) {
    const rect = card.getBoundingClientRect();
    const key = [...rows.keys()].find((top) => Math.abs(top - rect.top) < 2) ?? rect.top;
    rows.set(key, [...(rows.get(key) || []), rect.height]);
  }
  return [...rows.values()].filter((heights) => heights.length > 1 && Math.max(...heights) - Math.min(...heights) > 1)
    .map((heights) => `${selector}: ${heights.map((height) => Math.round(height)).join(" / ")} px`);
}

async function open(page, item) {
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await (item.mock || mockLongApi)(page, { user: item.user });
  await page.goto(item.path);
  // 30 s: beim ersten Aufruf übersetzt der Entwicklungsserver die Seite erst (kalter Start mit zwei Workern).
  if (item.ready) await expect(page.getByTestId(item.ready).first()).toBeVisible({ timeout: 30_000 });
  else await expect(page.locator("h1").first()).toBeVisible({ timeout: 30_000 });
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
    test(`Stufe 1 – ${item.key}: nichts abgeschnitten, kein Wort zerrissen, kein seitliches Scrollen`, async ({ page }) => {
      test.setTimeout(120_000);
      for (const [width, height] of [...WIDTHS_STAGE1, ...(item.extraWidths || [])]) {
        await page.setViewportSize({ width, height });
        await open(page, item);
        await shot(page, `${item.key}-${width}`);
        // Weich: jede Breite meldet ihre Funde, auch wenn eine schmalere schon etwas gefunden hat.
        expect.soft(await page.evaluate(cutTexts), `${item.path} bei ${width} px`).toEqual([]);
        expect.soft(await page.evaluate(brokenTexts), `${item.path} bei ${width} px: kein Wort mitten im Wort umbrochen`).toEqual([]);
        if (item.title) expect.soft(await page.evaluate(brokenWords, item.title), `${item.path} bei ${width} px: Titel nur an Wortgrenzen`).toEqual([]);
        if (item.grids) expect.soft(await page.evaluate(loneTiles, item.grids), `${item.path} bei ${width} px: keine halbe Kachel allein`).toEqual([]);
        if (item.together) expect.soft(await page.evaluate(splitPhrases, [item.title, item.together]), `${item.path} bei ${width} px: nicht am eigenen Bindestrich getrennt`).toEqual([]);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect.soft(overflow, `${item.path} bei ${width} px: kein Querlauf`).toBeLessThanOrEqual(1);
      }
    });
  }

  for (const stage2 of PAGES_STAGE2) {
    const item = { ...stage2, mock: mockStage2Api };
    test(`Stufe 2 – ${item.key}: nichts abgeschnitten, kein Wort zerrissen, kein seitliches Scrollen`, async ({ page }) => {
      test.setTimeout(120_000);
      for (const [width, height] of [...WIDTHS_STAGE1, ...(item.extraWidths || [])]) {
        await page.setViewportSize({ width, height });
        await open(page, item);
        await shot(page, `stage2-${item.key}-${width}`);
        expect.soft(await page.evaluate(cutTexts), `${item.path} bei ${width} px`).toEqual([]);
        expect.soft(await page.evaluate(brokenTexts), `${item.path} bei ${width} px: kein Wort mitten im Wort umbrochen`).toEqual([]);
        for (const selector of item.rows || []) {
          expect.soft(await page.evaluate(unevenRows, selector), `${item.path} bei ${width} px: Karten einer Reihe gleich hoch`).toEqual([]);
        }
        for (const selector of item.singleLine || []) {
          expect.soft(await page.evaluate(multiLine, selector), `${item.path} bei ${width} px: in einer Zeile`).toEqual([]);
        }
        if (item.peek) expect.soft(await page.evaluate(weakPeek, item.peek), `${item.path} bei ${width} px: Wisch-Hinweis`).toEqual([]);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect.soft(overflow, `${item.path} bei ${width} px: kein Querlauf`).toBeLessThanOrEqual(1);
      }
    });
  }

  // Schritt-Leiste kompakt (Review Stufe 2): die unsichtbaren Namen der übrigen Schritte halten nur die Zeilenhöhe - sie
  // dürfen die Leiste bei 320 px nicht breiter machen (kein Querlauf in der Leiste, kein seitliches Scrollen).
  test("Schritt-Leiste kompakt bei 320 px: kein Querlauf", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 700 });
    await open(page, { ...PAGES_STAGE2.find((row) => row.key === "teams"), mock: mockStage2Api });
    const result = await page.evaluate(() => {
      const host = document.createElement("div");
      host.style.cssText = "width:288px;margin:0 16px";
      host.innerHTML = `<ol class="tls-steps" data-compact style="--tls-steps:5">${["Anmeldung", "Warteliste", "Startgeld", "Check-in", "Turnier"].map((label, index) => `<li class="tls-steps__item" data-state="${index === 1 ? "current" : index < 1 ? "done" : "open"}"><span class="tls-steps__bar"></span><span class="tls-steps__label"><span class="tls-steps__count">${index + 1}/5 · </span><span class="tls-steps__name">${label}</span></span></li>`).join("")}</ol>`;
      (document.querySelector("main") || document.body).prepend(host);
      const list = host.firstElementChild;
      const out = { list: list.scrollWidth - list.clientWidth, page: document.documentElement.scrollWidth - document.documentElement.clientWidth };
      host.remove();
      return out;
    });
    expect(result).toEqual({ list: 0, page: 0 });
  });

  // Das Band „Neue Bestzeit!“ (#1585) erscheint nur, wenn beim Nachladen eine neue Bestzeit kommt: Der Gast mit dem
  // längsten Namen fährt vor. Sein Name reißt am Handy nicht mitten im Wort, das Band bleibt niedrig.
  test("Stufe 1 – Fast Lap: Band „Neue Bestzeit!“ mit langem Namen", async ({ page }) => {
    test.setTimeout(120_000);
    const fastlap = PAGES_STAGE1.find((item) => item.key === "fastlap");
    for (const [width, height] of [[360, 760], [390, 844], [768, 1024]]) {
      await page.setViewportSize({ width, height });
      await open(page, fastlap);
      let best = false;
      await page.route((url) => url.pathname === LEADERBOARD_PATH, (route) => route.fulfill({
        status: 200, contentType: "application/json", body: JSON.stringify(best ? F_BOARD_BEST : F_BOARD),
      }));
      best = true;
      // Ohne Änderungsstrom lädt die Bestenliste alle zehn Sekunden nach.
      const band = page.getByTestId("f1-best-flash");
      await expect(band).toBeVisible({ timeout: 25_000 });
      expect.soft(await page.evaluate(brokenTexts, '[data-testid="f1-best-flash"]'), `Band bei ${width} px`).toEqual([]);
      const bandHeight = await band.evaluate((node) => node.getBoundingClientRect().height);
      // Höchstens drei Zeilen (Kopf mit Zeit, Name in zwei Zeilen) - vorher waren es bei 360 px sechs (164 px).
      expect.soft(bandHeight, `Band bei ${width} px: höchstens drei Zeilen hoch`).toBeLessThanOrEqual(100);
      await shot(page, `fastlap-band-${width}`);
    }
  });
});

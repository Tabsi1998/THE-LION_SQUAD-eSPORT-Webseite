const { test, expect } = require("@playwright/test");
const { mockLongApi, EVENT_LAN } = require("./fixtures/longTextMocks");

// Lesetext wie in einem Magazin (#1308): News-Artikel, Event-Beschreibung, Datenschutz und Impressum mit schlimmen,
// aber echten Inhalten (break-ui) - Zwischentitel mit Emojis, ein Wort ohne Bruchstelle, eine breite Tabelle, ein großes
// Bild, ein Zitat über zwei Zeilen, Listen und ein Link allein im Absatz. Geprüft bei 390, 768, 1440 und 2560 px:
// - Die Seite scrollt nie seitlich; Zeilen haben im Mittel höchstens 70 Zeichen, keine mehr als 75 (gezählt; die
//   Spalte ist 46ch breit, weil die Null in Outfit breiter ist als ein mittlerer Buchstabe) und stehen links bündig.
// - Text 16 px am Handy, 17 px ab 1440 px, Zeilenabstand 1,65; der Vorspann ist sichtbar größer und heller.
// - Zwischentitel stehen normal geschrieben und ohne Emoji am Anfang; Emojis im Text bleiben.
// - Listen tragen den kurzen cyanen Strich, Zitate den goldenen Strich und sind kursiv, ein Link allein im Absatz steht
//   als „… →“; Links im Fließtext sind nicht nur an der Farbe erkennbar.
// - axe: Kontrast (color-contrast) und Links im Text (link-in-text-block) ohne Fund im Lesetext.
// Mit SHOT_DIR (und SHOT_TAG, z. B. „vorher“/„nachher“) entstehen Bilder von News-Artikel und Datenschutz bei 390 und
// 1440 px. Die API ist nachgestellt, alle Inhalte sind erfunden.

const WIDTHS = [[390, 844], [768, 1024], [1440, 900], [2560, 1440]];
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const LONG_WORD = "Donaudampfschifffahrtsgesellschaftskapitänsmützenabzeichenhersteller";
const PHOTO = "/api/static/lesetext-foto.svg";
const SYMBOL = "/api/static/lesetext-symbol.svg";
const TROPHY = "/api/static/lesetext-pokal.svg";
const ICON = `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="#FFD700"/></svg>`;
const SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900"><rect width="1600" height="900" fill="#1F1F24"/><circle cx="800" cy="450" r="260" fill="#23AAE1" opacity="0.5"/></svg>`;

const CONTENT = [
  "Was für ein Abend in Wörgl! Zwölf Stationen liefen ab dem Nachmittag durch, und bis kurz vor Mitternacht war an jedem Platz etwas los. Wer zwischendurch eine Pause brauchte, fand sie im Chill-Bereich mit Sofas, Tee und dem großen Bildschirm, auf dem die Finalrunden liefen. 🎮",
  "",
  "## 🚀🏁 Noch mehr Highlights",
  "Das Finale war knapp: Zwei Fahrer lagen nach drei Rennen punktgleich, erst das letzte Rennen auf der Regenbogen-Strecke hat entschieden. Ein großes Danke an alle, die mitgefiebert haben – und an das Orga-Team, das bis drei Uhr früh aufgeräumt hat.",
  "",
  `Ein Wort, das nicht bricht: ${LONG_WORD} – und eine Adresse: https://lionsquad.example/news/rueckblick-finale-woergl-mit-sehr-langem-pfad-ohne-bindestrich`,
  "",
  "### 🎮🕹️ Was wir gelernt haben",
  "- Mehr Steckdosenleisten, als man glaubt",
  "- Ein **zweiter Router** für die Turnier-Stationen",
  "- Rechtzeitig Pizza bestellen – nicht erst, wenn alle Hunger haben",
  "",
  "1. Anmeldung bis Freitag",
  "2. Check-in ab 13:00 Uhr",
  "3. Erstes Rennen um 14:00 Uhr",
  "",
  "> „Ich habe noch nie so knapp gewonnen. Das letzte Rennen war Nervenkitzel pur.“",
  "> – Jörg, Sieger im Kart-Cup",
  "",
  "Mehr zum Turnier steht auf der [Turnierseite](/tournaments/herbst-lan-mk) – dort findest du auch den Turnierbaum.",
  "",
  "[Zur Turnierseite](/tournaments/herbst-lan-mk)",
  "",
  `![Siegerehrung](${PHOTO})`,
  "",
  "[Ergebnisse beim Verband](https://esport-verband.example/ergebnisse)",
  "",
  `Unser Zeichen ![Löwe](${SYMBOL}) steht im Satz.`,
  "",
  `![Pokal](${TROPHY})`,
  "",
  "| Platz | Name | Team | Punkte | Rennen | Beste Runde | Strecke |",
  "| --- | --- | --- | --- | --- | --- | --- |",
  "| 1 | Jörg Hinterberger | Die unaufhaltsamen Nebelwölfe | 58 | 4 | 1:24,587 | Regenbogen-Boulevard |",
  "| 2 | Aleksandra Wiśniewska-Kowalczyk | Lion Squad Rot | 58 | 4 | 1:25,012 | Wario-Stadion |",
  "",
  "Zum Schluss ein `inline-code-wert-der-sehr-lang-ist-und-nicht-bricht` und ein Satz mit *Betonung*.",
].join("\n");

const NEWS = {
  id: "n-lesetext", slug: "rueckblick-finale-woergl", title: "Rückblick: das Finale in Wörgl", category: "turnier", visibility: "public",
  published_at: "2026-11-19T10:00:00+00:00", created_at: "2026-11-19T10:00:00+00:00", author_name: "Orga-Team", banner_url: "",
  excerpt: "Zwölf Stationen, 48 Fahrerinnen und Fahrer und ein Finale, das erst in der letzten Runde entschieden wurde.",
  content: CONTENT, content_embeds: [], mentioned_users: [],
};

const LEGAL_TEXT = "Wir verarbeiten personenbezogene Daten nur, soweit es für den Betrieb der Vereinsplattform nötig ist: für dein Konto, für Anmeldungen zu Turnieren und Events und für den Versand von Nachrichten, die du bestellt hast. Rechtsgrundlage ist Art. 6 Abs. 1 lit. b DSGVO.";
const PRIVACY = {
  title: "Datenschutzerklärung", intro: "Informationen zur Verarbeitung personenbezogener Daten auf dieser Vereinsplattform.",
  updated_at: "2026-11-01T10:00:00+00:00", legal_ready: true,
  sections: [
    { id: "verantwortlich", title: "Verantwortlich", blocks: [{ type: "info", rows: [["Verein", "THE LION SQUAD – eSports"], ["E-Mail", "[datenschutz@lionsquad.example](mailto:datenschutz@lionsquad.example)"]] }] },
    { id: "zwecke", title: "Zwecke der Verarbeitung", blocks: [{ type: "p", text: LEGAL_TEXT }, { type: "list", items: ["Konto und Anmeldung", "Turniere, Events und Ergebnisse", `Ein sehr langes Wort: ${LONG_WORD}`] }, { type: "p", text: "Mehr dazu steht in den [Nutzungsbedingungen](/terms)." }] },
    { id: "rechte", title: "Deine Rechte", blocks: [{ type: "p", text: `${LEGAL_TEXT} Du hast das Recht auf **Auskunft**, Berichtigung, Löschung und Einschränkung der Verarbeitung.` }] },
  ],
};
const IMPRINT = {
  title: "Impressum", intro: "Anbieterkennzeichnung, Offenlegung und Kontaktinformationen des Vereins.", legal_ready: true,
  sections: [
    { id: "anbieter", title: "Medieninhaber", blocks: [{ type: "info", rows: [["Name", "THE LION SQUAD – eSports"], ["ZVR", "123456789"], ["Anschrift", "Vereinsheim im Kulturhaus Großweikersdorf, Hauptplatz 12, 3701 Großweikersdorf, Österreich"], ["E-Mail", "[vorstand.und.datenschutz@lionsquad.example](mailto:vorstand.und.datenschutz@lionsquad.example)"]] }, { type: "p", text: LEGAL_TEXT }] },
    { id: "offenlegung", title: "Offenlegung", blocks: [{ type: "p", text: LEGAL_TEXT }, { type: "list", items: ["Vereinszweck: Förderung des eSports", "Vorstand laut Vereinsregister"] }] },
  ],
};

const EVENT = {
  ...EVENT_LAN,
  description: [
    "Drei Tage zocken, Turniere spielen und gemeinsam essen. Bring deinen Controller mit – Bildschirme, Strom und gute Laune stellen wir. Für Eltern gibt es am Samstag eine Führung durch die Stationen.",
    "",
    "## 🎮 Was dich erwartet",
    "- Freies Spielen an zwölf Stationen",
    "- Drei Turniere mit Sachpreisen 🏆",
    "",
    "### 🍕 Essen und Trinken",
    "Pizza am Freitag, Frühstück am Samstag und Sonntag. Getränke gibt es an der Bar zum Selbstkostenpreis.",
  ].join("\n"),
};

async function mockReading(page) {
  await mockLongApi(page);
  await page.route(`**${PHOTO}`, (route) => route.fulfill({ status: 200, contentType: "image/svg+xml", body: SVG }));
  for (const icon of [SYMBOL, TROPHY]) await page.route(`**${icon}`, (route) => route.fulfill({ status: 200, contentType: "image/svg+xml", body: ICON }));
  await page.route(`**/api/news/${NEWS.slug}`, (route) => route.fulfill(json(NEWS)));
  await page.route("**/api/settings/public/legal/privacy", (route) => route.fulfill(json(PRIVACY)));
  await page.route("**/api/settings/public/legal/imprint", (route) => route.fulfill(json(IMPRINT)));
  await page.route(`**/api/events/${EVENT.slug}`, (route) => route.fulfill(json(EVENT)));
}

/** Maße des Lesetexts: Spalte, Schrift, Vorspann, Zwischentitel, Listen, Zitate - in einem Schritt gemessen. */
async function readingFacts(page, { root, lead }) {
  return page.evaluate(({ rootSel, leadSel }) => {
    const doc = document.documentElement;
    const roots = [...document.querySelectorAll(rootSel)];
    const prose = roots.flatMap((node) => (node.matches(".prose-cms") ? [node] : [...node.querySelectorAll(".prose-cms")]));
    // Absätze des Fließtexts: ohne Link-Absatz, Bild, Tabelle, Liste und Zitat.
    const paragraphs = prose.flatMap((node) => [...node.querySelectorAll("p")])
      .filter((p) => !p.classList.contains("prose-cms-more") && !p.querySelector("img") && !p.closest("li, td, th, blockquote"));
    const leadNodeInText = leadSel ? document.querySelector(leadSel) : null;
    const body = paragraphs.find((p) => p !== leadNodeInText) || paragraphs[0];
    const style = getComputedStyle(body);
    // Breite von „0“ in der Schrift des Absatzes = 1ch.
    const probe = document.createElement("span");
    probe.textContent = "0";
    probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap";
    body.append(probe);
    const ch = probe.getBoundingClientRect().width;
    probe.remove();
    // Zeichen je Zeile im längsten Absatz (ohne die letzte Zeile).
    // Der Absatz mit den meisten Wörtern - ein Wort ohne Bruchstelle oder eine lange Adresse sagt nichts über die Zeilenlänge.
    const words = (p) => p.textContent.split(/\s+/).filter((word) => word.length <= 25).length;
    const longest = paragraphs.filter((p) => p !== leadNodeInText).sort((a, b) => words(b) - words(a))[0];
    const lines = new Map();
    const walker = document.createTreeWalker(longest, window.NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      for (let index = 0; index < node.length; index += 1) {
        const range = document.createRange();
        range.setStart(node, index);
        range.setEnd(node, index + 1);
        const rect = range.getClientRects()[0];
        if (!rect) continue;
        const top = Math.round(rect.top);
        lines.set(top, (lines.get(top) || 0) + 1);
      }
    }
    const perLine = [...lines.values()];
    const leadNode = leadSel ? document.querySelector(leadSel) : null;
    const leadStyle = leadNode ? getComputedStyle(leadNode) : null;
    const headings = prose.flatMap((node) => [...node.querySelectorAll("h1, h2, h3")]).map((node) => ({
      text: node.textContent, transform: getComputedStyle(node).textTransform, family: getComputedStyle(node).fontFamily,
    }));
    // Die Textspalte: Absätze, Listen, Zitate (Bilder, Tabellen und Code dürfen die ganze Spalte nehmen).
    const textBlocks = prose.flatMap((node) => [...node.querySelectorAll("p, ul, ol, blockquote, dl")]).filter((node) => !node.closest("li, td") && !node.querySelector("img"));
    const widest = Math.max(...textBlocks.map((node) => node.getBoundingClientRect().width));
    const list = prose.flatMap((node) => [...node.querySelectorAll("ul")])[0];
    const quote = prose.flatMap((node) => [...node.querySelectorAll("blockquote")])[0];
    const inlineLink = prose.flatMap((node) => [...node.querySelectorAll("p:not(.prose-cms-more) > a")]).find((a) => a.closest("p").textContent.trim() !== a.textContent.trim());
    return {
      pageOverflow: doc.scrollWidth - doc.clientWidth,
      fontSize: Math.round(Number.parseFloat(style.fontSize) * 10) / 10,
      lineHeight: Number.parseFloat(style.lineHeight) / Number.parseFloat(style.fontSize),
      ch,
      widest,
      left: Math.min(...prose.map((node) => Math.round(node.getBoundingClientRect().left))),
      lefts: [...new Set(prose.map((node) => Math.round(node.getBoundingClientRect().left)))],
      perLine: perLine.length > 1 ? Math.max(...perLine.slice(0, -1)) : perLine[0] || 0,
      avgPerLine: perLine.length > 1 ? perLine.slice(0, -1).reduce((sum, count) => sum + count, 0) / (perLine.length - 1) : perLine[0] || 0,
      lead: leadStyle ? { size: Math.round(Number.parseFloat(leadStyle.fontSize) * 10) / 10, color: leadStyle.color } : null,
      bodyColor: style.color,
      headings,
      listStyle: list ? getComputedStyle(list).listStyleType : null,
      markerColor: list ? getComputedStyle(list.querySelector("li"), "::marker").color : null,
      quote: quote ? { border: getComputedStyle(quote).borderLeftColor, style: getComputedStyle(quote).fontStyle, width: getComputedStyle(quote).borderLeftWidth } : null,
      inlineLink: inlineLink ? { line: getComputedStyle(inlineLink).textDecorationLine, color: getComputedStyle(inlineLink).color } : null,
    };
  }, { rootSel: root, leadSel: lead });
}

/** axe: Kontrast und Links im Fließtext, nur im Lesetext. */
async function axeReading(page, include) {
  // Ohne Bewegung: Eingeblendetes steht sofort in voller Deckkraft, axe misst die Endfarben (wie prueftor-a11y).
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.waitForTimeout(400);
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  return page.evaluate(async (selectors) => {
    const result = await window.axe.run({ include: selectors.map((selector) => [selector]) }, {
      runOnly: { type: "rule", values: ["color-contrast", "link-in-text-block"] },
    });
    return result.violations.map((violation) => `${violation.id}: ${violation.nodes.map((node) => `${node.target.join(" ")} (${node.any?.[0]?.message || ""})`).join(", ")}`);
  }, include);
}

const brightness = (color) => (color.match(/[\d.]+/g) || []).slice(0, 3).map(Number).reduce((sum, value) => sum + value, 0)
  * Number((color.match(/[\d.]+/g) || [])[3] ?? 1);

async function shot(page, name, width) {
  if (!process.env.SHOT_DIR) return;
  const tag = process.env.SHOT_TAG ? `${process.env.SHOT_TAG}-` : "";
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: `${process.env.SHOT_DIR}/${tag}${name}-${width}.png`, fullPage: true });
}

test.describe("Lesetext (#1308)", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");

  for (const [width, height] of WIDTHS) {
    test(`News-Artikel bei ${width} px: 70 Zeichen, Vorspann, Zwischentitel ohne Emoji, nichts läuft über`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await mockReading(page);
      await page.goto(`/news/${NEWS.slug}`);
      await expect(page.getByRole("heading", { level: 1, name: NEWS.title })).toBeVisible();
      await expect(page.locator("[data-testid='news-article'] .prose-cms table")).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      if (width === 390 || width === 1440) await shot(page, "news", width);

      const facts = await readingFacts(page, { root: "[data-testid='news-article']", lead: "[data-testid='news-lead']" });
      expect(facts.pageOverflow, "Seite scrollt seitlich").toBeLessThanOrEqual(1);
      expect(facts.fontSize, "Text 16 px am Handy, 17 px am PC").toBe(width >= 1440 ? 17 : width <= 390 ? 16 : facts.fontSize);
      expect(facts.fontSize).toBeGreaterThanOrEqual(16);
      expect(facts.fontSize).toBeLessThanOrEqual(17);
      expect(facts.lineHeight).toBeCloseTo(1.65, 2);
      expect(facts.widest, `Textspalte höchstens 70ch (${(70 * facts.ch).toFixed(0)} px)`).toBeLessThanOrEqual(70 * facts.ch + 1);
      expect(facts.lefts, "Text und Teile stehen links bündig").toHaveLength(1);
      // Das Kriterium aus #1308: höchstens 70 Zeichen je Zeile (mit Leerzeichen) - gezählt, nicht nur an „0“ gemessen.
      // In einer Schrift mit verschieden breiten Buchstaben schwankt das je Zeile: im Mittel höchstens 70, keine über 75.
      expect(facts.avgPerLine, "Zeichen je Zeile im Mittel").toBeLessThanOrEqual(70);
      expect(facts.perLine, "Zeichen in der längsten Zeile").toBeLessThanOrEqual(75);
      if (width >= 768) expect(facts.perLine, "Zeile nutzt die Spalte").toBeGreaterThanOrEqual(55);
      expect(facts.lead, "Vorspann").not.toBeNull();
      expect(facts.lead.size - facts.fontSize, "Vorspann sichtbar größer").toBeGreaterThanOrEqual(1);
      expect(brightness(facts.lead.color), "Vorspann heller als der Text").toBeGreaterThan(brightness(facts.bodyColor));
      expect(facts.headings.map((heading) => heading.text)).toEqual(["Noch mehr Highlights", "Was wir gelernt haben"]);
      for (const heading of facts.headings) {
        expect(heading.transform).toBe("none");
        expect(heading.family).toMatch(/Outfit/);
      }
      expect(facts.listStyle, "Liste mit Strich").toContain("–");
      expect(facts.markerColor, "Strich in Cyan").toBe("rgb(35, 170, 225)");
      expect(facts.quote).toEqual({ border: "rgb(255, 215, 0)", style: "italic", width: "3px" });
      expect(facts.inlineLink.line, "Link im Text nicht nur an der Farbe erkennbar").toBe("underline");
      await expect(page.locator("[data-testid='news-article'] .prose-cms")).toContainText("Pause brauchte");
      await expect(page.locator("[data-testid='news-article'] .prose-cms").first()).toContainText("🎮");

      // Ein Link allein im Absatz: „Zur Turnierseite →“ - der Pfeil ist Schmuck und wird nicht vorgelesen.
      const more = page.locator("[data-testid='news-article'] .prose-cms-more > a[href^='/']");
      await expect(more).toHaveText("Zur Turnierseite");
      expect(await more.evaluate((node) => getComputedStyle(node, "::after").content)).toMatch(/→/);
      // Ein Link auf eine fremde Seite trägt „↗“ statt „→“ - ebenfalls nicht vorgelesen.
      const away = page.locator("[data-testid='news-article'] .prose-cms-more > a[href^='https:']");
      await expect(away).toHaveText("Ergebnisse beim Verband");
      const awayArrow = await away.evaluate((node) => getComputedStyle(node, "::after").content);
      expect(awayArrow).toMatch(/↗/);
      expect(awayArrow).not.toMatch(/→/);

      // Kleine Bilder: ein Symbol im Satz bleibt in der Zeile, ein kleines Bild allein im Absatz behält seine Größe.
      const icons = await page.locator("[data-testid='news-article'] .prose-cms").first().evaluate((node, sources) => {
        const [inline, alone] = sources.map((src) => node.querySelector(`img[src="${src}"]`));
        const text = inline.closest("p");
        // Zeilen aus dem Text allein; das Bild steht in einer davon (seine Mitte liegt in der Höhe der Zeile).
        const rects = [...text.childNodes].filter((child) => child.nodeType === 3).flatMap((child) => {
          const range = document.createRange();
          range.selectNodeContents(child);
          return [...range.getClientRects()];
        });
        const lineTops = new Set(rects.map((rect) => Math.round(rect.top)));
        const icon = inline.getBoundingClientRect();
        const middle = icon.top + icon.height / 2;
        const inLine = rects.some((rect) => middle >= rect.top - 2 && middle <= rect.bottom + 2);
        return { inlineDisplay: getComputedStyle(inline).display, inlineLines: inLine ? lineTops.size : lineTops.size + 1, inlineWidth: icon.width, aloneWidth: alone.getBoundingClientRect().width };
      }, [SYMBOL, TROPHY]);
      expect(icons.inlineDisplay, "Symbol im Satz bleibt inline").not.toBe("block");
      // 24 px Bild plus 1 px Rahmen links und rechts.
      expect(icons.inlineWidth).toBeLessThanOrEqual(26);
      expect(icons.aloneWidth, "kleines Bild nie größer als im Original").toBeLessThanOrEqual(26);
      if (width >= 768) expect(icons.inlineLines, "Satz mit Symbol bleibt eine Zeile").toBe(1);

      // Bild und Tabelle: das Bild am Handy über die ganze Spalte, die Tabelle wischt in ihrem Rahmen.
      const media = await page.locator("[data-testid='news-article'] .prose-cms").first().evaluate((node) => {
        const img = node.querySelector("img");
        const table = node.querySelector(".prose-cms-table");
        return {
          img: img.getBoundingClientRect().width, column: node.getBoundingClientRect().width,
          tableRight: table.getBoundingClientRect().right, columnRight: node.getBoundingClientRect().right, table: table.getBoundingClientRect().width,
        };
      });
      if (width < 640) expect(Math.abs(media.img - media.column), "Bild über die ganze Breite").toBeLessThanOrEqual(1);
      expect(media.img).toBeLessThanOrEqual(media.column + 0.5);
      expect(media.tableRight, "Tabelle bleibt in der Spalte").toBeLessThanOrEqual(media.columnRight + 1);
      if (width >= 1440) expect(media.table, "Tabelle nimmt am PC die ganze Spalte, nicht nur die Textbreite").toBeGreaterThan(facts.widest + 50);

      if (width === 390 || width === 1440) {
        expect(await axeReading(page, ["[data-testid='news-article']"])).toEqual([]);
      }
    });
  }

  for (const [width, height] of WIDTHS) {
    test(`Datenschutz und Impressum bei ${width} px: derselbe Lesetext wie in den News`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await mockReading(page);
      for (const [path, name] of [["/privacy", "datenschutz"], ["/imprint", "impressum"]]) {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
        await page.evaluate(() => document.fonts.ready);
        if ((name === "datenschutz" && width !== 2560) || (name === "impressum" && (width === 768 || width === 1440))) await shot(page, name, width);
        await expect(page.locator("[data-testid='legal-body'] section").first()).toBeVisible();
        const facts = await readingFacts(page, { root: "[data-testid='legal-body']", lead: "[data-testid='legal-intro']" });
        expect(facts.pageOverflow, `${path}: Seite scrollt seitlich`).toBeLessThanOrEqual(1);
        expect(facts.fontSize).toBeGreaterThanOrEqual(16);
        expect(facts.fontSize).toBeLessThanOrEqual(17);
        if (width >= 1440) expect(facts.fontSize).toBe(17);
        if (width <= 390) expect(facts.fontSize).toBe(16);
        expect(facts.lineHeight).toBeCloseTo(1.65, 2);
        expect(facts.widest, `${path}: Textspalte höchstens 70ch`).toBeLessThanOrEqual(70 * facts.ch + 1);
        expect(facts.avgPerLine, `${path}: Zeichen je Zeile im Mittel`).toBeLessThanOrEqual(70);
        expect(facts.perLine, `${path}: Zeichen in der längsten Zeile`).toBeLessThanOrEqual(75);
        expect(facts.lead.size - facts.fontSize, `${path}: Vorspann sichtbar größer`).toBeGreaterThanOrEqual(1);
        expect(facts.listStyle).toContain("–");
        for (const heading of facts.headings) expect(heading.family).toMatch(/Outfit/);
        // Begriff/Wert-Zeilen: ab 640 px nebeneinander - die Wertspalte bleibt breit genug für Adresse und Mail.
        if (width >= 640) {
          const values = await page.locator("[data-testid='legal-body'] dd").evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().width));
          expect(values.length).toBeGreaterThan(0);
          expect(Math.min(...values), `${path}: Wertspalte zu schmal`).toBeGreaterThanOrEqual(360);
        }
        if (width === 390 || width === 1440) expect(await axeReading(page, ["[data-testid='legal-body']", "[data-testid='legal-intro']"])).toEqual([]);
      }
    });
  }

  for (const [width, height] of WIDTHS) {
    test(`Event-Beschreibung bei ${width} px: Vorspann, Zwischentitel ohne Emoji, 70 Zeichen`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await mockReading(page);
      await page.goto(`/events/${EVENT.slug}`);
      const description = page.getByTestId("event-description");
      await expect(description).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      const facts = await readingFacts(page, { root: "[data-testid='event-description']", lead: "[data-testid='event-description'] > p:first-child" });
      expect(facts.pageOverflow).toBeLessThanOrEqual(1);
      expect(facts.widest).toBeLessThanOrEqual(70 * facts.ch + 1);
      expect(facts.avgPerLine, "Zeichen je Zeile im Mittel").toBeLessThanOrEqual(70);
      expect(facts.perLine, "Zeichen in der längsten Zeile").toBeLessThanOrEqual(75);
      expect(facts.lead.size - facts.fontSize, "Vorspann sichtbar größer").toBeGreaterThanOrEqual(1);
      expect(facts.headings.map((heading) => heading.text)).toEqual(["Was dich erwartet", "Essen und Trinken"]);
      await expect(description).toContainText("Sachpreisen 🏆");
    });
  }
});

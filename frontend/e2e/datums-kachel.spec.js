const { test, expect } = require("@playwright/test");

// Datums-Kachel (#1318): Startseite („Nächste Termine“) und Kalender bei 390, 768, 1440 und 2560 px. Die Kachel steht
// links in der Zeile, 52 px breit (im Kalender „Als Nächstes“ ab 1024 px 64 px), der Kopf trägt die Farbe der Art und
// besteht den Kontrast (axe color-contrast). Kein Querlauf. API und Uhr: e2e/fixtures/datumsKachelMocks.js. Bilder hängen
// am Test (und in SHOT_DIR, wenn gesetzt); den Bildvergleich mit main macht e2e/bildvergleich/datums-kachel.spec.js.

const SHOTS = process.env.SHOT_DIR || "";
const WIDTHS = [390, 768, 1440, 2560];
const { mockApi } = require("./fixtures/datumsKachelMocks");
// Die dunklen Fassungen je Art (docs/category-colors.json, kindsDark) als rgb() - so meldet sie der Browser.
const HEAD = { event: "rgb(118, 85, 204)", tournament: "rgb(28, 109, 148)", fastlap: "rgb(14, 127, 115)" };

/** Kontrast der Kachel-Köpfe nach WCAG AA (axe color-contrast) - nur die Kacheln. */
async function headContrast(page) {
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  return page.evaluate(async () => {
    const result = await window.axe.run({ include: [[".tls-date-tile"]] }, { runOnly: { type: "rule", values: ["color-contrast"] } });
    return { violations: result.violations.flatMap((violation) => violation.nodes.map((node) => `${node.target.join(" ")} – ${node.any.map((check) => check.message).join(" ")}`)), passes: result.passes.length, incomplete: result.incomplete.flatMap((entry) => entry.nodes.map((node) => `${node.target.join(" ")} – ${node.any.map((check) => check.message).join(" ")}`)) };
  });
}

async function tileBox(tile) {
  return tile.evaluate((node) => {
    const box = node.getBoundingClientRect();
    const row = node.closest("a").getBoundingClientRect();
    return { width: Math.round(box.width), left: Math.round(box.left - row.left), head: getComputedStyle(node.querySelector(".tls-date-tile__head")).backgroundColor };
  });
}

test.describe("Datums-Kachel", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");

  for (const width of WIDTHS) {
    test(`Startseite und Kalender bei ${width} px`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 });
      await mockApi(page);

      await page.goto("/");
      const next = page.getByTestId("home-next-up");
      await expect(next).toBeVisible();
      const cases = [
        ["tournament-heute-cup", "tournament", ["heute", "2", "Dez"]],
        ["event-winter-lan", "event", ["heute", "30.–2.", "Nov–Dez"]],
        ["fastlap-winter-lap", "fastlap", ["Sa", "5", "Dez"]],
        ["tournament-winter-cup", "tournament", ["Sa", "12", "Dez"]],
      ];
      for (const [key, kind, [head, day, month]] of cases) {
        const tile = next.getByTestId(`home-next-tile-${key}`);
        await expect(tile.locator(".tls-date-tile__head")).toHaveText(head);
        await expect(tile.locator(".tls-date-tile__day")).toHaveText(day);
        await expect(tile.locator(".tls-date-tile__month")).toHaveText(month);
        const box = await tileBox(tile);
        expect(box.width, key).toBe(52);
        expect(box.left, `${key}: links in der Zeile`).toBeLessThanOrEqual(12);
        expect(box.head, key).toBe(HEAD[kind]);
      }
      // Neben der Kachel kein zweites Datum: das mehrtägige Event sagt nur, wie viele Tage es sind.
      // (Die Kachel selbst liest „Montag, 30. November bis …“ vor - gemessen wird nur der Text daneben.)
      const lanText = await next.getByTestId("home-next-event-winter-lan").evaluate((row) => row.querySelector(":scope > div").textContent);
      expect(lanText).toContain("3 Tage");
      expect(lanText).not.toContain("November");
      // Der Tag „30.–2.“ passt in die Kachel, nichts ragt hinaus.
      const clipped = await next.locator(".tls-date-tile__day, .tls-date-tile__month, .tls-date-tile__head").evaluateAll((nodes) => nodes.filter((node) => node.scrollWidth > node.clientWidth + 1).map((node) => node.textContent));
      expect(clipped).toEqual([]);
      // axe misst nur, was im Bild ist - erst hinscrollen.
      await next.scrollIntoViewIfNeeded();
      const homeContrast = await headContrast(page);
      expect(homeContrast.violations).toEqual([]);
      expect(homeContrast.passes, homeContrast.incomplete.join("\n")).toBeGreaterThan(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
      const homeShot = await next.screenshot();
      await testInfo.attach(`startseite-${width}.png`, { body: homeShot, contentType: "image/png" });
      if (SHOTS) await next.screenshot({ path: `${SHOTS}/kachel-start-${width}.png` });

      // Kalender: am Handy die Liste (52 px), ab Tablet der Monat mit „Als Nächstes“ (ab 1024 px 64 px).
      await page.goto("/calendar");
      const phone = width < 768;
      const scope = page.getByTestId(phone ? "calendar-list" : "calendar-upcoming");
      await expect(scope).toBeVisible();
      const lan = scope.getByTestId("calendar-tile-event-e-lan");
      await expect(lan.locator(".tls-date-tile__head")).toHaveText("heute");
      await expect(lan.locator(".tls-date-tile__day")).toHaveText("30.–2.");
      await expect(lan).toContainText("Montag, 30. November bis Mittwoch, 2. Dezember");
      const lanBox = await tileBox(lan);
      expect(lanBox.width).toBe(!phone && width >= 1024 ? 64 : 52);
      expect(lanBox.head).toBe(HEAD.event);
      const lapBox = await tileBox(scope.getByTestId("calendar-tile-fastlap-f-lap"));
      expect(lapBox.head).toBe(HEAD.fastlap);
      await expect(scope.getByTestId("calendar-item-tournament-t-cup")).toContainText("19:00");
      await lan.scrollIntoViewIfNeeded();
      const calendarContrast = await headContrast(page);
      expect(calendarContrast.violations).toEqual([]);
      expect(calendarContrast.passes).toBeGreaterThan(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
      await testInfo.attach(`kalender-${width}.png`, { body: await scope.screenshot(), contentType: "image/png" });
      if (SHOTS) await scope.screenshot({ path: `${SHOTS}/kachel-kalender-${width}.png` });
    });
  }
});

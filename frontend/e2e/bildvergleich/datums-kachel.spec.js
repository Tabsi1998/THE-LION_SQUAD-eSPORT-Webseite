const { test, expect } = require("@playwright/test");
const { mockApi } = require("../fixtures/datumsKachelMocks");

// Bildvergleich der Datums-Kachel (#1318): Startseite („Nächste Termine“) und Kalender (am Handy die Liste, sonst
// „Als Nächstes“) bei 390, 768, 1440 und 2560 px. Rahmen wie in vereinsseiten.spec.js: nur im Projekt „pc“, die Breiten
// setzt der Test selbst; die Uhr steht fest (Mittwoch, 2. Dezember 2026, 11:00 in Wien), alle Daten sind erfunden.
// Maße, Farben und Kontrast misst e2e/datums-kachel.spec.js. Anleitung: docs/entwicklung/bildvergleich.md.

const WIDTHS = [390, 768, 1440, 2560];

test.describe("Bildvergleich der Datums-Kachel", () => {
  test.skip(process.env.BILDVERGLEICH !== "1", "nur mit BILDVERGLEICH=1 (docs/entwicklung/bildvergleich.md)");

  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "pc", "die Breiten setzt der Test selbst - einmal reicht");
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  });

  for (const width of WIDTHS) {
    test(`Startseite und Kalender bei ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 });
      await mockApi(page, { fixed: true });

      await page.goto("/");
      const next = page.getByTestId("home-next-up");
      await expect(next.locator(".tls-date-tile")).toHaveCount(4);
      await page.evaluate(() => document.fonts.ready);
      await expect(next).toHaveScreenshot(`kachel-start-${width}.png`);

      await page.goto("/calendar");
      const scope = page.getByTestId(width < 768 ? "calendar-list" : "calendar-upcoming");
      await expect(scope.getByTestId("calendar-tile-event-e-lan")).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await expect(scope).toHaveScreenshot(`kachel-kalender-${width}.png`);
    });
  }
});

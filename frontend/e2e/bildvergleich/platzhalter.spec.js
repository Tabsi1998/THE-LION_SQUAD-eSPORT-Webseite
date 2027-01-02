const { test, expect } = require("@playwright/test");
const { WIDTHS, mockApi, settle } = require("./platzhalter-daten");

// Bildvergleich der Platzhalter-Bilder (#1319): Spielerliste und Turnierbaum bei 390, 768, 1440 und 2560 px - dieselbe
// Person ohne Foto trägt an beiden Stellen dieselben zwei Buchstaben und dieselbe Farbe, Vereinsmitglieder in der
// Spielerliste die kleine Krone. Rahmen, Uhr und Ablauf wie in kartenarten.spec.js; läuft nur im Projekt „pc“, die
// Breiten setzt der Test selbst. Die Aufnahme läuft auch auf main - deshalb prüft sie hier nur Elemente, die es dort
// schon gibt; Buchstaben, Farbe und Krone prüft e2e/platzhalter.spec.js bei jedem Lauf. Daten in platzhalter-daten.js.
// Anleitung: docs/entwicklung/bildvergleich.md.

test.describe("Bildvergleich der Platzhalter-Bilder", () => {
  test.skip(process.env.BILDVERGLEICH !== "1", "nur mit BILDVERGLEICH=1 (docs/entwicklung/bildvergleich.md)");

  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "pc", "die Breiten setzt der Test selbst - einmal reicht");
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  });

  for (const width of WIDTHS) {
    test(`Spielerliste bei ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      await mockApi(page);
      await page.goto("/players");
      await settle(page, page.getByTestId("player-card-kartkoenigin"));
      await expect(page).toHaveScreenshot(`platzhalter-spielerliste-${width}.png`, { fullPage: true, mask: [page.getByTestId("footer-version")] });
    });

    test(`Turnierbaum bei ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      await mockApi(page);
      await page.goto("/tournaments/sommer-cup/bracket");
      const first = page.getByTestId("bracket-match-v2-m1");
      await settle(page, first);
      await expect(page).toHaveScreenshot(`platzhalter-turnierbaum-${width}.png`, { fullPage: true, mask: [page.getByTestId("footer-version")] });
    });
  }
});

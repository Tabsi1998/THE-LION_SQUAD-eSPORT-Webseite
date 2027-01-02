const { test, expect } = require("@playwright/test");
const { mockApi } = require("./formularfelder-daten");

// Bildvergleich der Formular-Felder (#1326): Registrieren und Kontakt mit ausgelösten Fehlern und einem richtig
// ausgefüllten Feld bei 390, 768, 1440 und 2560 px. Rahmen wie in datums-kachel.spec.js: nur im Projekt „pc“, die
// Breiten setzt der Test selbst; alle Daten sind erfunden. Weil die Aufnahme auch auf main läuft, wartet sie nur auf
// Elemente, die es dort schon gibt. Maße, Farben, Häkchen und axe misst e2e/formularfelder.spec.js.
// Anleitung: docs/entwicklung/bildvergleich.md.

const WIDTHS = [390, 768, 1440, 2560];

test.describe("Bildvergleich der Formular-Felder", () => {
  test.skip(process.env.BILDVERGLEICH !== "1", "nur mit BILDVERGLEICH=1 (docs/entwicklung/bildvergleich.md)");

  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "pc", "die Breiten setzt der Test selbst - einmal reicht");
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
    await mockApi(page);
  });

  for (const width of WIDTHS) {
    test(`Registrieren und Kontakt bei ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 });

      await page.goto("/register");
      const register = page.locator("form:has([data-testid=register-submit])");
      await page.getByTestId("register-email").fill("neonfalke@lionsquad-test.at");
      await page.getByTestId("register-submit").click();
      await page.getByTestId("register-username").blur();
      await page.evaluate(() => document.fonts.ready);
      await expect(register).toHaveScreenshot(`formular-registrieren-${width}.png`);

      await page.goto("/contact");
      const contact = page.locator("form:has([data-testid=contact-submit])");
      await expect(page.getByRole("option", { name: "Allgemeine Anfrage" })).toBeAttached();
      await page.getByTestId("contact-name").fill("Kiwi Komet");
      await page.getByTestId("contact-message").fill("a");
      await page.getByTestId("contact-submit").click();
      await page.getByTestId("contact-email-input").blur();
      await page.evaluate(() => document.fonts.ready);
      await expect(contact).toHaveScreenshot(`formular-kontakt-${width}.png`);
    });
  }
});

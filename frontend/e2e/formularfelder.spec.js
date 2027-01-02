const { test, expect } = require("@playwright/test");
const { mockApi } = require("./bildvergleich/formularfelder-daten");

// Formular-Felder (#1326): Registrieren und Kontakt bei 390, 768, 1440 und 2560 px - Felder 44 px hoch auf surface-2,
// Beschriftung 14 px normal geschrieben, „freiwillig“ statt „Pflichtfeld“, Fehler in Orange mit Symbol und Satz (am Feld
// über aria-describedby), grünes Häkchen nach dem Verlassen, Häkchen-Felder 20 px im Vereinsstil, Formular höchstens
// 560 px breit. axe (WCAG 2.1 A/AA) ohne schwere Funde und ohne Kontrast-Fund im Formular - auch mit den Fehlern.
// Dazu 200 % (Browser-Zoom am PC, doppelte Schrift am Handy) ohne Querlauf und ohne abgeschnittene Beschriftung.
// Bilder hängen am Test (und in SHOT_DIR, wenn gesetzt); den Bildvergleich mit main macht
// e2e/bildvergleich/formularfelder.spec.js. API: e2e/bildvergleich/formularfelder-daten.js.

const SHOTS = process.env.SHOT_DIR || "";
const WIDTHS = [390, 768, 1440, 2560];
const WARN = "rgb(255, 159, 67)";
const OK = "rgb(31, 208, 142)";
const SURFACE_2 = "rgb(24, 24, 28)";

/** axe im Formular: schwere Funde (WCAG 2.1 A/AA) und jeder Kontrast-Fund. */
async function axeInForm(page, selector) {
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  return page.evaluate(async (scope) => {
    const result = await window.axe.run({ include: [[scope]] }, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } });
    return result.violations
      .filter((violation) => violation.id === "color-contrast" || ["serious", "critical"].includes(violation.impact))
      .flatMap((violation) => violation.nodes.map((node) => `${violation.id}: ${node.target.join(" ")} – ${node.any.map((check) => check.message).join(" ")}`));
  }, selector);
}

/** Maße und Farben der Felder im Formular. */
async function fieldFacts(page, selector) {
  return page.locator(selector).evaluate((form) => {
    const fields = [...form.querySelectorAll(".input")].filter((node) => node.offsetParent);
    const labels = [...form.querySelectorAll(".tls-field-label")].filter((node) => node.offsetParent);
    const checks = [...form.querySelectorAll(".tls-check")].filter((node) => node.offsetParent);
    return {
      heights: fields.map((node) => Math.round(node.getBoundingClientRect().height)),
      backgrounds: [...new Set(fields.map((node) => getComputedStyle(node).backgroundColor))],
      labelSizes: [...new Set(labels.map((node) => getComputedStyle(node).fontSize))],
      labelCase: [...new Set(labels.map((node) => getComputedStyle(node).textTransform))],
      checks: checks.map((node) => `${Math.round(node.getBoundingClientRect().width)}×${Math.round(node.getBoundingClientRect().height)}`),
      checkRows: checks.map((node) => Math.round(node.closest(".tls-check-row").getBoundingClientRect().height)),
      text: form.textContent,
    };
  });
}

/** Der Fehler eines Felds: verbunden, Orange, mit Symbol. */
async function errorOf(page, testId) {
  return page.getByTestId(testId).evaluate((field) => {
    const ids = (field.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
    const error = ids.map((id) => document.getElementById(id)).find((node) => node?.classList.contains("tls-field-error"));
    return {
      invalid: field.getAttribute("aria-invalid"),
      border: getComputedStyle(field).borderTopColor,
      text: error?.textContent || "",
      color: error ? getComputedStyle(error).color : "",
      role: error?.getAttribute("role") || "",
      icon: Boolean(error?.querySelector("svg")),
    };
  });
}

async function noOverflow(page) {
  return page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
}

/** Abgeschnittene Beschriftungen, Fehler und Felder, deren Schrift nicht hineinpasst. */
async function clipped(page, selector) {
  return page.locator(selector).evaluate((form) => {
    const out = [];
    for (const node of form.querySelectorAll(".tls-field-label, .tls-field-error, .tls-field-hint, .tls-check-row")) {
      if (!node.offsetParent) continue;
      if (node.scrollWidth > node.clientWidth + 1) out.push(`zu breit: ${node.textContent.trim().slice(0, 40)}`);
      const box = node.getBoundingClientRect();
      const formBox = form.getBoundingClientRect();
      if (box.right > formBox.right + 1) out.push(`über den Rand: ${node.textContent.trim().slice(0, 40)}`);
    }
    for (const field of form.querySelectorAll("input.input, select.input")) {
      if (!field.offsetParent) continue;
      const style = getComputedStyle(field);
      const inner = field.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
      if (inner + 1 < parseFloat(style.fontSize)) out.push(`Schrift passt nicht ins Feld: ${field.id}`);
    }
    return out;
  });
}

test.describe("Formular-Felder (#1326)", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");

  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockApi(page);
  });

  for (const width of WIDTHS) {
    test(`Registrieren bei ${width} px: Felder, freiwillig, Fehler, Häkchen, axe`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 });
      await page.goto("/register");
      const form = "form:has([data-testid=register-submit])";
      await expect(page.getByTestId("register-username")).toBeVisible();

      const facts = await fieldFacts(page, form);
      expect(facts.heights.every((height) => height >= 44), facts.heights.join(", ")).toBe(true);
      expect(facts.heights.every((height) => height <= 46), facts.heights.join(", ")).toBe(true);
      expect(facts.backgrounds).toEqual([SURFACE_2]);
      expect(facts.labelSizes).toEqual(["14px"]);
      expect(facts.labelCase).toEqual(["none"]);
      expect(facts.checks).toEqual(["20×20", "20×20", "20×20"]);
      expect(facts.checkRows.every((height) => height >= 44), facts.checkRows.join(", ")).toBe(true);
      expect(facts.text).not.toContain("Pflichtfeld");
      expect(facts.text).not.toContain("*");
      // Discord, Geburtsdatum, Geschlecht und Newsletter sind freiwillig.
      await expect(page.locator(`${form} .tls-field-optional`)).toHaveCount(4);
      const box = await page.locator(form).boundingBox();
      expect(box.width).toBeLessThanOrEqual(560);

      // Fokus: 1 px Cyan und leichter Schein.
      await page.getByTestId("register-email").focus();
      // Der Rand geht mit kurzem Übergang auf Cyan - auf den Endwert warten.
      const focusStyle = () => page.getByTestId("register-email").evaluate((node) => `${getComputedStyle(node).borderTopColor} | ${getComputedStyle(node).boxShadow}`);
      await expect.poll(focusStyle).toMatch(/^rgb\(35, 170, 225\) \| rgba\(35, 170, 225, 0\.18\)/);

      // Richtig ausgefüllt: grünes Häkchen erst nach dem Verlassen.
      await page.getByTestId("register-email").fill("neonfalke@lionsquad-test.at");
      await expect(page.getByTestId("register-email-ok")).toHaveCount(0);
      await page.getByTestId("register-password").focus();
      await expect(page.getByTestId("register-email-ok")).toBeVisible();
      expect(await page.getByTestId("register-email-ok").evaluate((node) => getComputedStyle(node).color)).toBe(OK);

      // Fehler: leer abschicken.
      await page.getByTestId("register-submit").click();
      // Der Rand geht mit kurzem Übergang auf Orange - auf den Endwert warten.
      await expect.poll(() => errorOf(page, "register-username")).toEqual({ invalid: "true", border: WARN, text: "Bitte gib einen Benutzernamen ein.", color: WARN, role: "alert", icon: true });
      const accept = await errorOf(page, "register-accept");
      expect(accept.text).toBe("Bitte akzeptiere die Datenschutzbestimmungen.");
      expect(accept.color).toBe(WARN);
      await expect(page.getByTestId("register-username")).toBeFocused();

      expect(await noOverflow(page)).toBeLessThanOrEqual(0);
      expect(await axeInForm(page, form)).toEqual([]);
      const shot = await page.locator(form).screenshot();
      await testInfo.attach(`registrieren-${width}.png`, { body: shot, contentType: "image/png" });
      if (SHOTS) await page.locator(form).screenshot({ path: `${SHOTS}/formular-registrieren-${width}.png` });
    });

    test(`Kontakt bei ${width} px: Satz statt Sterne, „Noch 4 Zeichen“, Häkchen, axe`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 });
      await page.goto("/contact");
      const form = "[data-testid=contact-form-box]";
      await expect(page.getByRole("option", { name: "Allgemeine Anfrage" })).toBeAttached();
      await expect(page.getByTestId("contact-all-needed")).toHaveText("Alle Felder sind nötig.");

      const facts = await fieldFacts(page, form);
      // Textfeld (Nachricht) höher, alle übrigen 44 px.
      expect(facts.heights.every((height) => height >= 44), facts.heights.join(", ")).toBe(true);
      expect(facts.backgrounds).toEqual([SURFACE_2]);
      expect(facts.labelSizes).toEqual(["14px"]);
      expect(facts.labelCase).toEqual(["none"]);
      expect(facts.checks).toEqual(["20×20"]);
      expect(facts.text).not.toContain("*");
      expect(facts.text).not.toContain("Pflichtfeld");
      const box = await page.locator(form).boundingBox();
      expect(box.width).toBeLessThanOrEqual(560);

      await page.getByTestId("contact-name").fill("Kiwi Komet");
      await page.getByTestId("contact-message").fill("a");
      await page.getByTestId("contact-submit").click();
      await expect(page.getByTestId("contact-name-ok")).toBeVisible();
      await expect.poll(() => errorOf(page, "contact-message")).toEqual({ invalid: "true", border: WARN, text: "Noch 4 Zeichen - mindestens 5.", color: WARN, role: "alert", icon: true });
      expect((await errorOf(page, "contact-email-input")).text).toBe("Bitte gib deine E-Mail-Adresse ein.");
      await expect(page.getByTestId("contact-email-input")).toBeFocused();

      expect(await noOverflow(page)).toBeLessThanOrEqual(0);
      expect(await axeInForm(page, form)).toEqual([]);
      const shot = await page.locator(form).screenshot();
      await testInfo.attach(`kontakt-${width}.png`, { body: shot, contentType: "image/png" });
      if (SHOTS) await page.locator(form).screenshot({ path: `${SHOTS}/formular-kontakt-${width}.png` });
    });
  }

  test("Anmelden: Felder 44 px, kein „Pflichtfeld“, axe ohne Fund", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/login");
    const form = "form:has(input[type=password])";
    await expect(page.locator(form)).toBeVisible();
    const facts = await fieldFacts(page, form);
    expect(facts.heights.length).toBeGreaterThanOrEqual(2);
    expect(facts.heights.every((height) => height >= 44), facts.heights.join(", ")).toBe(true);
    expect(facts.text).not.toContain("Pflichtfeld");
    expect(await axeInForm(page, form)).toEqual([]);
  });

  test("Tastatur-Fokus am Häkchen-Feld: Ecken-Klammern statt Ring", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto("/register");
    await page.getByTestId("register-newsletter").focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    const corners = await page.getByTestId("register-newsletter").evaluate((node) => ({
      visible: node.matches(":focus-visible"),
      after: getComputedStyle(node, "::after").backgroundImage,
    }));
    expect(corners.visible).toBe(true);
    expect(corners.after).toContain("linear-gradient");
    await page.keyboard.press("Space");
    await expect(page.getByTestId("register-newsletter")).toBeChecked();
    await expect.poll(() => page.getByTestId("register-newsletter").evaluate((node) => getComputedStyle(node).backgroundColor)).toBe("rgb(35, 170, 225)");
  });

  for (const entry of [{ name: "Registrieren", path: "/register", form: "form:has([data-testid=register-submit])" }, { name: "Kontakt", path: "/contact", form: "[data-testid=contact-form-box]" }]) {
    test(`${entry.name}: 200 % ohne Querlauf und ohne Abschneiden`, async ({ page }) => {
      // PC: Browser-Zoom 200 % - aus 1440 px werden 720 px Breite.
      await page.setViewportSize({ width: 720, height: 450 });
      await page.goto(entry.path);
      await expect(page.locator(entry.form)).toBeVisible();
      await page.locator(`${entry.form} button[type=submit]`).click();
      expect(await noOverflow(page), "PC mit 200 %").toBeLessThanOrEqual(0);
      expect(await clipped(page, entry.form), "PC mit 200 %").toEqual([]);
      // Handy: doppelte Schriftgröße bei 390 px.
      await page.setViewportSize({ width: 390, height: 844 });
      await page.addStyleTag({ content: "html { font-size: 200% !important; }" });
      await page.waitForTimeout(100);
      expect(await noOverflow(page), "Handy mit doppelter Schrift").toBeLessThanOrEqual(0);
      expect(await clipped(page, entry.form), "Handy mit doppelter Schrift").toEqual([]);
      if (SHOTS) await page.locator(entry.form).screenshot({ path: `${SHOTS}/formular-200-${entry.name.toLowerCase()}.png` });
    });
  }
});

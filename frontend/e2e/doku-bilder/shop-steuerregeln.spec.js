const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer, handyLayoutFehler } = require("./dokuBild");

// Doku-Bild (#1701, #1732) zum Abschnitt „Steuerregeln“ der Shop-Einstellungen (docs/handbuch/shop.md, Kapitel 2):
// Warnung bei 95 % der Umsatzgrenze, die drei Felder und „Steuerregeln speichern“ mit Grund. Die API ist nachgestellt;
// Profil, Pflichttext und Grenze sind Platzhalter, keine Antwort der Buchhaltung. Nur erfundene Namen und Beträge.

const FINANCE = { id: "u-shop", username: "fiona", display_name: "Fiona Finanzen", role: "player", areas: ["finance"],
  mfa_enabled: true, auth_mfa_verified: true };
const REVENUE = { year: 2026, total_cents: 950000, limit_cents: 1000000, percent: 95, reached: false,
  warning: "Schon 95 % der Umsatzgrenze der Buchhaltung erreicht." };
const VIEW = {
  config: { stage: "members", stage_label: "Vereinsmitglieder", effective_stage: "members", orders_to_printful: false,
    public_markup_cents: 0, member_markup_cents: 0, fallback_shipping_cents: 690, min_price_cents: 100, price_tolerance_cents: 50,
    cart_max_quantity: 10, cart_expiry_days: 30, payment_reminder_days: [10, 17], shipping_countries: ["AT"],
    shipping_tax_profile: null, invoice_tax_note: "", revenue_limit_cents: 1000000, tax_rates_confirmed: false,
    tax_cleared: null, printful_key: { state: "ok", saved_at: "2026-10-27T09:00:00+00:00", saved_by: "Fiona Finanzen", detail: null },
    printful_last_test: null, updated_at: null },
  stages: [
    { key: "off", label: "Aus", hint: "Niemand sieht den Shop.", locked: false, lock_reason: null },
    { key: "admins", label: "Nur Admins (Test)", hint: "Nur Finanzen und Superadmin.", locked: false, lock_reason: null },
    { key: "members", label: "Vereinsmitglieder", hint: "Aktive Mitglieder.", locked: false, lock_reason: null },
    { key: "public", label: "Öffentlich", hint: "Alle.", locked: true, lock_reason: "Erst wenn die Steuer geklärt ist (#1701)." },
  ],
  tax_profiles: [{ key: "none", label: "Ohne Umsatzsteuer (Verein, Kleinunternehmer)" }, { key: "standard", label: "Normalsatz" },
    { key: "reduced", label: "Ermäßigter Satz" }],
  revenue: REVENUE,
  rights: { can_set_public: false, can_set_tax: false, can_edit_access: false },
  limits: { public_markup_cents: 10000, fallback_shipping_cents: 10000, min_price_cents: 10000, price_tolerance_cents: 10000,
    cart_max_quantity: 50, cart_expiry_days: 365, payment_reminders: 3, payment_reminder_day: 60, invoice_tax_note: 300,
    revenue_limit_cents: 100000000 },
};

async function einstellungen(page, patched, viewport) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const json = await grundServer(page, FINANCE);
  await page.route("**/api/admin/shop/config", (route) => {
    if (route.request().method() === "PATCH") {
      const body = route.request().postDataJSON();
      patched.push(body);
      const { reason: _reason, ...changes } = body;
      return json({ ...VIEW, config: { ...VIEW.config, ...changes }, changed: Object.keys(changes) })(route);
    }
    return json(VIEW)(route);
  });
  await page.setViewportSize(viewport);
  await page.goto("/admin/shop");
}

test.describe("Doku-Bilder Shop: Steuerregeln", () => {
  test.beforeEach(async ({ page: _page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  });

  test("Steuerregeln mit Umsatzwarnung, speichern mit Grund", async ({ page }) => {
    const patched = [];
    await einstellungen(page, patched, { width: 1280, height: 900 });
    await expect(page.getByTestId("shop-revenue-warning")).toContainText("95 %");
    await expect(page.getByTestId("shop-revenue-warning")).toContainText("9500,00 € von 10000,00 €");
    const rules = page.getByTestId("shop-tax-rules");
    await expect(rules).toContainText("noch nicht bestätigt");
    await expect(page.getByTestId("shop-revenue-limit")).toHaveValue("10000,00");
    await expect(page.getByTestId("shop-tax-rules-save-form")).toHaveCount(0);

    await page.getByTestId("shop-tax-profile").selectOption("none");
    await page.getByTestId("shop-tax-note").fill("Hier steht der Hinweis laut Antwort der Buchhaltung.");
    await page.getByTestId("shop-tax-rules-save-reason").fill("Antwort der Buchhaltung vom Kassier");
    await dokuBild(rules, "docs/handbuch/bilder/shop-steuerregeln.png");

    await page.getByTestId("shop-tax-rules-save-submit").click();
    await expect.poll(() => patched.length).toBe(1);
    expect(patched[0]).toEqual({ shipping_tax_profile: "none", invoice_tax_note: "Hier steht der Hinweis laut Antwort der Buchhaltung.",
      revenue_limit_cents: 1000000, reason: "Antwort der Buchhaltung vom Kassier" });
    // Nach dem Speichern zeigt der Abschnitt den neuen Stand, der Knopf verschwindet.
    await expect(page.getByTestId("shop-tax-profile")).toHaveValue("none");
    await expect(page.getByTestId("shop-tax-rules-save-form")).toHaveCount(0);
  });

  test("Grenze ohne gültigen Betrag: der Knopf sagt, was fehlt", async ({ page }) => {
    const patched = [];
    await einstellungen(page, patched, { width: 1280, height: 900 });
    await page.getByTestId("shop-revenue-limit").fill("viel");
    // Der Knopf ist nur als gesperrt markiert (aria-disabled) und bleibt bedienbar - abgeschickt wird mit Enter.
    await page.getByTestId("shop-tax-rules-save-reason").fill("Test");
    await expect(page.getByTestId("shop-tax-rules-save-submit")).toHaveAttribute("aria-disabled", "true");
    await page.getByTestId("shop-tax-rules-save-reason").press("Enter");
    await expect(page.getByTestId("shop-tax-rules-save-hint")).toContainText("Umsatzgrenze als Betrag in Euro");
    expect(patched).toEqual([]);
  });

  test("am Handy bricht nichts um und ragt nichts hinaus", async ({ page }) => {
    await einstellungen(page, [], { width: 390, height: 844 });
    const rules = page.getByTestId("shop-tax-rules");
    await rules.waitFor({ state: "visible" });
    expect(await handyLayoutFehler(rules)).toEqual([]);
    expect(await handyLayoutFehler(page.getByTestId("shop-revenue-warning"))).toEqual([]);
  });
});

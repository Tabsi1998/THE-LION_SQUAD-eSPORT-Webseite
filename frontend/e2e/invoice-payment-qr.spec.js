const path = require("path");
const { test, expect } = require("@playwright/test");

// Zahlungs-QR-Code bei Rechnungen (#1244): offene Rechnung in „Mein Bereich → Rechnungen“ mit Bankdaten zum Kopieren und
// EPC-QR-Code. Handy (390 px): zuerst „Kopieren“, der Code klappt auf. PC (1440 px): der Code steht neben der Rechnung.
// Dazu die Verwaltung: Schalter und Grund bei den Rechnungsangaben. API über page.route, erfundene Namen, Beispiel-IBAN.

const SHOTS = process.env.SHOT_DIR || "";
const member = { id: "user-1", username: "nachtfalke", display_name: "Nachtfalke", role: "player", is_club_member: true, email: "falke@example.test", created_at: "2025-01-10T10:00:00Z" };
const TREASURER = { id: "u-kassa", username: "kai", display_name: "Kai Kassa", role: "player", areas: ["finance"], mfa_enabled: true, auth_mfa_verified: true };
const TRANSFER = { name: "THE LION SQUAD Test", iban: "AT611904300234573201", bic: "TESTAT21XXX", amount: 36, currency: "EUR", reference: "FA2611-0031" };
const INVOICES = {
  connected: true, available: true, currency: "EUR", member: true, payment_qr: true, as_of: "2026-11-30T08:00:00Z", sources: { club: 2 },
  summary: { count: 2, open_count: 1, open_total: 36, overdue_count: 0 },
  invoices: [
    { key: "d-31", ref: "FA2611-0031", type: "standard", type_label: "Rechnung", status: "open", status_label: "offen", date: "2026-11-01", due_date: "2026-12-01", total: 36, remaining: 36, currency: "EUR", overdue: false, is_fee: true, can_pay: true, source: "club", source_label: "Mitgliedsbeitrag", transfer: TRANSFER },
    { key: "d-30", ref: "FA2511-0030", type: "standard", type_label: "Rechnung", status: "paid", status_label: "bezahlt", date: "2025-11-01", total: 36, remaining: 0, currency: "EUR", is_fee: true, can_pay: false, source: "club", source_label: "Mitgliedsbeitrag" },
  ],
};

const json = (body) => ({ contentType: "application/json", body: JSON.stringify(body) });

async function mockServer(page, invoices = INVOICES) {
  await page.route("**/api/**", (route) => route.fulfill(json([])));
  await page.route("**/api/auth/me", (route) => route.fulfill(json(member)));
  await page.route("**/api/users/me", (route) => route.fulfill(json(member)));
  await page.route("**/api/settings/public", (route) => route.fulfill(json({})));
  await page.route("**/api/account/invoices", (route) => route.fulfill(json(invoices)));
  await page.route("**/api/prizes/me/open-count", (route) => route.fulfill(json({ count: 0 })));
  await page.route("**/api/penalties/me", (route) => route.fulfill(json({ count: 0, items: [] })));
  await page.addInitScript(() => {
    try {
      window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, analytics: false, saved_at: Date.now(), expires_at: Date.now() + 864e5 }));
    } catch {
      // ohne Speicher bleibt der Hinweis
    }
  });
}

const overflow = (page) => page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);

test.describe("Handy (390 px)", () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test.beforeEach(({ isMobile }) => { test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt"); });

  test("zuerst „Kopieren“, der QR-Code klappt zum Scannen mit einem zweiten Gerät auf", async ({ page, context }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    await mockServer(page);
    await page.goto("/einstellungen/rechnungen");
    const copyIban = page.getByRole("button", { name: "IBAN kopieren" });
    await expect(copyIban).toBeVisible();
    await expect(page.getByTestId("invoice-qr-d-31")).toBeHidden();
    const toggle = page.getByTestId("invoice-qr-toggle-d-31");
    const lines = await page.getByTestId("invoice-transfer-d-31").boundingBox();
    expect((await toggle.boundingBox()).y).toBeGreaterThan(lines.y + lines.height - 1);

    await copyIban.click();
    await expect(copyIban).toHaveText("Kopiert");
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("AT611904300234573201");

    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
    const qr = page.getByRole("img", { name: /Zahlungs-QR-Code/ });
    await expect(qr).toBeVisible();
    const box = await qr.boundingBox();
    expect(box.width).toBeGreaterThanOrEqual(150);
    expect(await overflow(page)).toBeLessThanOrEqual(2);
    if (SHOTS) {
      await page.getByTestId("invoice-transfer-d-31").evaluate((node) => node.scrollIntoView({ block: "start" }));
      await page.waitForTimeout(300);
      await page.screenshot({ path: path.join(SHOTS, "390-rechnung-qr-offen.png") });
    }
  });

  test("ohne Einstellung oder Konto: nur „Bezahlen“", async ({ page }) => {
    await mockServer(page, { ...INVOICES, payment_qr: false, invoices: INVOICES.invoices.map(({ transfer, ...row }) => row) });
    await page.goto("/einstellungen/rechnungen");
    await expect(page.getByTestId("invoice-pay-d-31")).toBeVisible();
    await expect(page.getByTestId("invoice-transfer-d-31")).toHaveCount(0);
    await expect(page.getByTestId("invoice-qr-toggle-d-31")).toHaveCount(0);
  });
});

// Tablet hochkant und quer: der Code neben der Rechnung, die IBAN in einer Zeile, die Knöpfe nicht gequetscht. Auch über
// die alte Adresse des Profil-Reiters (`/profile?tab=invoices` leitet nach Mein Bereich → Rechnungen).
for (const [label, width, height, start] of [["Tablet hochkant", 768, 1024, "/einstellungen/rechnungen"], ["Tablet quer", 1024, 768, "/profile?tab=invoices"]]) {
  test.describe(`${label} (${width} px)`, () => {
    test.use({ viewport: { width, height } });
    test.beforeEach(({ isMobile }) => { test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt"); });

    test("QR-Code neben der Rechnung, IBAN in einer Zeile, Knöpfe mit Platz", async ({ page }) => {
      await mockServer(page);
      await page.goto(start);
      await expect(page).toHaveURL(/\/einstellungen\/rechnungen/);
      const qr = page.getByRole("img", { name: /Zahlungs-QR-Code/ });
      await expect(qr).toBeVisible();
      await expect(page.getByTestId("invoice-qr-toggle-d-31")).toBeHidden();
      const lines = await page.getByTestId("invoice-transfer-d-31").boundingBox();
      expect((await qr.boundingBox()).x).toBeGreaterThan(lines.x + lines.width - 1);
      // Eine Zeile: so hoch wie eine Textzeile, nicht zwei.
      const iban = page.getByTestId("invoice-transfer-d-31-iban");
      const [height, lineHeight] = await iban.evaluate((node) => [node.getBoundingClientRect().height, parseFloat(getComputedStyle(node).lineHeight)]);
      expect(height).toBeLessThan(lineHeight * 1.5);
      for (const key of ["name", "iban", "bic", "amount", "reference"]) {
        expect((await page.getByTestId(`invoice-copy-d-31-${key}`).boundingBox()).width).toBeGreaterThanOrEqual(100);
      }
      const value = await iban.boundingBox();
      const button = await page.getByTestId("invoice-copy-d-31-iban").boundingBox();
      expect(button.x).toBeGreaterThanOrEqual(value.x + value.width);
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      if (SHOTS) {
        await page.getByTestId("invoice-d-31").evaluate((node) => { node.scrollIntoView({ block: "start" }); window.scrollBy(0, -90); });
        await page.waitForTimeout(300);
        await page.screenshot({ path: path.join(SHOTS, `${width}-rechnung-qr.png`) });
      }
    });
  });
}

test.describe("PC (1440 px)", () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test.beforeEach(({ isMobile }) => { test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt"); });

  test("der QR-Code steht neben der Rechnung, ohne Aufklappen", async ({ page }) => {
    await mockServer(page);
    await page.goto("/einstellungen/rechnungen");
    const qr = page.getByRole("img", { name: /Zahlungs-QR-Code/ });
    await expect(qr).toBeVisible();
    await expect(page.getByTestId("invoice-qr-toggle-d-31")).toBeHidden();
    const lines = await page.getByTestId("invoice-transfer-d-31").boundingBox();
    const code = await qr.boundingBox();
    expect(code.x).toBeGreaterThan(lines.x + lines.width - 1);
    expect(code.y).toBeLessThan(lines.y + lines.height);
    await expect(qr).toHaveAttribute("aria-label", /IBAN: AT61 1904 3002 3457 3201.*Betrag: 36,00 €.*Verwendungszweck: FA2611-0031/);
    expect(await overflow(page)).toBeLessThanOrEqual(2);
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, "1440-rechnung-qr.png"), fullPage: true });
  });
});

// ---------------------------------------------------------------- Verwaltung: Rechnungsangaben

const OPTIONS = {
  available: true,
  terms: [{ id: 2, code: "30D", label: "30 Tage" }],
  modes: [{ id: 4, code: "VIR", label: "Banküberweisung" }],
  accounts: null, accounts_reason: "forbidden",
  suggested: {},
  payment_qr: { enabled: true, ready: false, reason: "forbidden", reason_text: "Dem Website-Benutzer fehlt in Dolibarr das Recht „Bankkonten einsehen“ (Modul Banken/Kassen) – ohne kann die Website Kontoinhaber und IBAN nicht lesen. Recht vergeben, dann diese Seite neu laden.", account: null },
};
const DETAILS = {
  connected: true, write_enabled: true, write_capable: true, invoice_auto_validate: false, tax_rates: { none: 0 }, tax_confirmed: null,
  terms: { payment_term_id: 2, payment_mode_id: 4, bank_account_id: 1, complete: true, payment_qr: true, pdf_lang: "de_AT", pdf_langs: [{ code: "de_AT", label: "Deutsch (Österreich)" }] },
};

async function mockAdmin(page, state) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: 4102444800000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const reply = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (request.method() === "PUT" && url.pathname === "/api/admin/finance/invoice-details") {
      state.saved = request.postDataJSON();
      state.qr = state.saved.invoice_payment_qr;
      return reply({ ok: true, changed: ["invoice_payment_qr"], ...DETAILS, terms: { ...DETAILS.terms, payment_qr: state.qr } });
    }
    if (request.method() !== "GET") return reply({ ok: true });
    if (url.pathname === "/api/auth/me") return reply(TREASURER);
    if (url.pathname === "/api/settings/public") return reply({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (url.pathname === "/api/admin/finance/overview") {
      return reply({ by_status: {}, labels: {}, payment_labels: {}, cases: [], cases_open: 0, open: [], invoiced: [], pdfs: { unconfirmed: 0 },
        dolibarr: { connected: true, write_capable: true, terms_complete: true, credit_note_draft_on_cancel: false } });
    }
    if (url.pathname === "/api/admin/finance/invoice-details") return reply({ ...DETAILS, terms: { ...DETAILS.terms, payment_qr: state.qr } });
    if (url.pathname === "/api/admin/finance/invoice-options") {
      return reply(state.qr ? OPTIONS : { ...OPTIONS, payment_qr: { enabled: false, ready: false, reason: "off", reason_text: "Ausgeschaltet – bei offenen Rechnungen gibt es nur „Bezahlen“.", account: null } });
    }
    const list = /notifications|games$|nav$|site-banners|sponsors|partners/.test(url.pathname);
    return reply(list ? [] : {});
  });
}

for (const [label, width, height] of [["handy", 390, 844], ["pc", 1440, 900]]) {
  test.describe(`Verwaltung ${label} (${width} px)`, () => {
    test.use({ viewport: { width, height } });
    test.beforeEach(({ isMobile }) => { test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt"); });

    test("Schalter beim Bankkonto, ohne Kontorecht steht der Grund da; Ausschalten speichert sofort", async ({ page }) => {
      const state = { qr: true, saved: null };
      await mockAdmin(page, state);
      await page.goto("/admin/finance?tab=rechnungsangaben");
      await expect(page.getByTestId("invoice-details")).toBeVisible();
      const block = page.getByTestId("invoice-terms-payment-qr");
      await expect(block).toBeVisible();
      // Einsortiert beim Bankkonto - vor der Sprache der PDFs, nicht unten angehängt.
      const account = await page.getByTestId("invoice-terms-bank_account_id").boundingBox();
      const lang = await page.getByTestId("invoice-terms-pdf-lang").boundingBox();
      const own = await block.boundingBox();
      expect(own.y).toBeGreaterThan(account.y);
      expect(own.y).toBeLessThan(lang.y);
      await expect(page.getByTestId("invoice-terms-payment-qr-state")).toContainText("Bankkonten einsehen");
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      if (SHOTS) {
        await block.scrollIntoViewIfNeeded();
        await page.screenshot({ path: path.join(SHOTS, `${width}-verwaltung-qr-grund.png`), fullPage: true });
      }
      await page.getByTestId("invoice-terms-payment-qr-toggle").click();
      await expect.poll(() => state.saved).toEqual({ invoice_payment_qr: false });
      await expect(page.getByTestId("invoice-terms-payment-qr-state")).toContainText("Ausgeschaltet");
      await expect(page.getByTestId("invoice-terms-payment-qr-toggle")).not.toBeChecked();
    });
  });
}

const { test, expect } = require("@playwright/test");

// Bestellübersicht (#1723): Finanzen öffnet über den Schnellfilter eine angehaltene Bestellung und gibt sie mit Grund
// wieder in die Freigabe - mit der gelesenen Version. Bei 390 und 1440 px ohne seitliches Scrollen. Server und Konto
// sind Attrappen, erfundene Daten.

const WIDTHS = [["handy-390", 390, 844], ["desktop-1440", 1440, 900]];
const FINANCE = { id: "u-shop", username: "fiona", display_name: "Fiona Finanzen", role: "player", areas: ["finance"], mfa_enabled: true, auth_mfa_verified: true };
const LABELS = { failed: "Fehler", awaiting_release: "wartet auf Freigabe", awaiting_payment: "wartet auf Zahlung", cancelled: "storniert" };
const ROW = { id: "o1", number: "LSW-AAAA000001", status: "failed", status_label: "Fehler", status_version: 2, created_at: "2026-12-01T10:00:00Z", buyer_kind: "member", source: "buyer", total_cents: 2590, currency: "EUR", invoice_ref: "RE-1", attention: { reason: "Angehalten", held: true } };
const LIST = {
  orders: [ROW], limit: 200, quick: { release: 0, failed: 0, review: 0, held: 1 },
  quick_labels: { release: "wartet auf Freigabe", failed: "Fehler", review: "Prüffall", held: "angehalten" },
  status_labels: LABELS, source_labels: { buyer: "Käufer", club: "Verein", prize: "Gewinn" },
  buyer_kind_labels: { member: "Mitglied", public: "öffentlich" }, products: [{ id: "p1", title: "Shirt" }],
};

function detail(status) {
  const released = status === "awaiting_release";
  return {
    order: { id: "o1", status, status_version: released ? 3 : 2, frozen: { items_cents: 2000, markup_cents: 0, shipping_cents: 590, total_cents: 2590 },
      billing_address: { name: "Testperson Eins", street: "Probegasse 1", zip: "1010", city: "Wien", country: "AT" },
      shipping_address: { recipient: "Testperson Zwei", street: "Musterweg 2", zip: "8010", city: "Graz", country: "AT" },
      attention: released ? null : { reason: "Printful hat den Auftrag angehalten." }, invoice_ref: "RE-1", printful_external_id: "x1" },
    number: "LSW-AAAA000001", payment_label: "bezahlt", dolibarr_url: null, status_labels: LABELS, precheck: null,
    items: [{ id: "i1", position: 1, quantity: 1, product_title: "Shirt", variant_display: "Schwarz / M", sku: "S-M", unit_price_cents: 2000, markup_cents: 0, line_total_cents: 2000, gamertag: "Leo", print_files: [] }],
    actions: released ? [{ target: "cancelled", label: "Stornieren" }]
      : [{ target: "awaiting_release", label: "Erneut versuchen (zurück in die Freigabe)" }, { target: "awaiting_payment", label: "Zurück zur Zahlung" }, { target: "cancelled", label: "Stornieren" }],
    events: [{ id: "e1", kind: "order.placed", at: "2026-12-01T10:00:00Z", data: {} },
      ...(released ? [{ id: "e2", kind: "order.status", at: "2026-12-02T10:00:00Z", data: { from: "failed", to: "awaiting_release", reason: "Printful hat freigegeben" } }] : [])],
  };
}

async function mockApi(page, posted) {
  let status = "failed";
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: 4102444800000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const json = (body, code = 200) => route.fulfill({ status: code, contentType: "application/json", body: JSON.stringify(body) });
    if (url.pathname === "/api/admin/shop/orders/o1/action" && request.method() === "POST") {
      posted.push(request.postDataJSON());
      status = "awaiting_release";
      return json({ order: { ...ROW, status }, actions: [] });
    }
    if (url.pathname === "/api/admin/shop/orders/o1") return json(detail(status));
    if (url.pathname === "/api/admin/shop/orders") return json(LIST);
    if (url.pathname === "/api/auth/me") return json(FINANCE);
    if (url.pathname === "/api/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    const list = /notifications|games$|nav$|site-banners|sponsors|partners/.test(url.pathname);
    return json(list ? [] : {});
  });
}

for (const [label, width, height] of WIDTHS) {
  test.describe(`${label} (${width} px)`, () => {
    test.beforeEach(async ({ isMobile }) => {
      test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt");
    });

    test("angehaltene Bestellung mit Grund wieder in die Freigabe (#1723)", async ({ page }) => {
      const posted = [];
      await page.setViewportSize({ width, height });
      await mockApi(page, posted);
      await page.goto("/admin/shop/orders?quick=held");
      await expect(page.getByTestId("shop-orders-quick-held")).toHaveAttribute("aria-pressed", "true");
      await expect(page.getByTestId("shop-order-attention-o1")).toContainText("angehalten");
      await expect(page.getByTestId("shop-orders")).not.toContainText("Testperson");
      const overflow = async () => page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
      expect(await overflow(), "Liste: kein seitliches Scrollen").toBeLessThanOrEqual(1);

      await page.getByTestId("shop-order-open-o1").click();
      await expect(page.getByTestId("shop-order-status")).toHaveText("Fehler");
      await expect(page.getByTestId("shop-order-addresses")).toContainText("Testperson Eins");
      // Ohne Grund nicht (der Knopf ist dann aria-disabled - Enter im leeren Feld sagt, was fehlt).
      await page.getByTestId("shop-order-action-awaiting_release-reason").press("Enter");
      await expect(page.getByTestId("shop-order-action-awaiting_release-hint")).toBeVisible();
      expect(posted).toHaveLength(0);
      await page.getByTestId("shop-order-action-awaiting_release-reason").fill("Printful hat freigegeben");
      await page.getByTestId("shop-order-action-awaiting_release-submit").click();
      await expect(page.getByTestId("shop-order-status")).toHaveText("wartet auf Freigabe");
      expect(posted).toEqual([{ target: "awaiting_release", reason: "Printful hat freigegeben", expected_version: 2 }]);
      await expect(page.getByTestId("shop-order-attention")).toHaveCount(0);
      await expect(page.getByTestId("shop-order-events")).toContainText("Printful hat freigegeben");
      expect(await overflow(), "Einzelansicht: kein seitliches Scrollen").toBeLessThanOrEqual(1);
    });
  });
}

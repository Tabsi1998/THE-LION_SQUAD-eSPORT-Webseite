const { test, expect } = require("@playwright/test");

// Shop-Seiten (#1712): Liste und Produktseite je Rolle - Gast, Spieler ohne Mitgliedschaft, Mitglied und Admin. Der
// nachgestellte Server liefert wie der echte nur, was die Person sehen darf: Mitgliederprodukte bekommen Gäste gar nicht
// (404), nicht bloß versteckt. Mitglieder sehen den Mitgliederpreis, Gäste melden sich zum Bestellen an. Namen erfunden.

const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const NOTES = {
  delivery: "Gedruckt wird erst auf Bestellung, geliefert nur innerhalb Österreichs.",
  personalization: "Mit Gamertag wird der Artikel nur für dich gedruckt.",
  withdrawal: "Personalisierte Artikel sind vom Widerruf ausgenommen.",
  account: "Bestellen geht nur mit Konto - bitte anmelden oder registrieren.",
};
const USERS = {
  guest: null,
  player: { id: "u-2", username: "spieler", display_name: "Test Spieler", role: "player", is_club_member: false },
  member: { id: "u-1", username: "testloewe", display_name: "Test Löwe", role: "player", is_club_member: true },
  admin: { id: "u-3", username: "vorstand", display_name: "Test Vorstand", role: "club_admin", is_club_member: true },
};

function variants(kind, base) {
  const price = kind === "member" ? base : base + 500;
  return [
    { id: "v-1", label: "S, Schwarz", size: "S", size_label: "S", color: "Black", color_label: "Schwarz", color_code: "#000000", orderable: true, price_cents: price, price_note: "zzgl. Versand, genauer Betrag an der Kasse" },
    { id: "v-2", label: "M, Schwarz", size: "M", size_label: "M", color: "Black", color_label: "Schwarz", color_code: "#000000", orderable: true, price_cents: price, price_note: "zzgl. Versand, genauer Betrag an der Kasse" },
    { id: "v-3", label: "M, Weiß", size: "M", size_label: "M", color: "White", color_label: "Weiß", color_code: "#ffffff", orderable: false, price_cents: null, price_note: "zzgl. Versand, genauer Betrag an der Kasse" },
  ];
}

const PRODUCTS = [
  { slug: "loewen-shirt", title: "Löwen-Shirt", description: "Schwarzes Shirt mit Löwe.", members_only: false, personalization: { gamertag: false, number: false }, base: 2490 },
  { slug: "trikot-gamertag", title: "Trikot mit Gamertag", description: "Nur für Mitglieder, mit deinem Gamertag.", members_only: true, personalization: { gamertag: true, number: false }, base: 3490 },
];

function server(role) {
  const user = USERS[role];
  const kind = role === "member" || role === "admin" ? "member" : "public";
  const visible = PRODUCTS.filter((row) => kind === "member" || !row.members_only);
  const common = { buyer_kind: kind, signed_in: Boolean(user), price_label: kind === "member" ? "Mitgliederpreis" : null };
  return {
    user,
    list: { ...common, products: visible.map(({ base, description, ...row }) => ({
      ...row, teaser: description, price_from_cents: kind === "member" ? base : base + 500, orderable: true,
      colors: [{ label: "Schwarz", code: "#000000" }, { label: "Weiß", code: "#ffffff" }], sizes: ["S", "M"] })) },
    page: (slug) => {
      const row = visible.find((entry) => entry.slug === slug);
      if (!row) return null;
      const { base, ...product } = row;
      return { ...common, product: { ...product, price_from_cents: kind === "member" ? base : base + 500, orderable: true },
        variants: variants(kind, base), notes: NOTES, max_quantity: 20 };
    },
  };
}

async function mockServer(page, role, state = { puts: [] }) {
  const mock = server(role);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false,
      tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return mock.user ? json(mock.user) : json({ detail: "Nicht angemeldet" }, 401);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/shop/products") return state.closed ? json({ detail: "Diese Seite gibt es nicht." }, 404) : json(mock.list);
    if (path.startsWith("/shop/products/")) {
      const answer = mock.page(decodeURIComponent(path.slice("/shop/products/".length)));
      return answer ? json(answer) : json({ detail: "Diese Seite gibt es nicht." }, 404);
    }
    if (path === "/shop/cart" && request.method() === "GET") {
      return json({ items: [{ position: 1, variant_id: "v-9", quantity: 1, gamertag: null, price: { price_cents: 990 } }] });
    }
    if (path === "/shop/cart" && request.method() === "PUT") {
      state.puts.push(request.postDataJSON());
      return json({ items: [] });
    }
    if (request.method() !== "GET") return json({ ok: true });
    return json(/notifications|sponsors|partners|events|site-banners/.test(path) ? [] : {});
  });
  return state;
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

for (const [label, width, height] of WIDTHS) {
  test(`Shop (${label}): Gast sieht nur öffentliche Produkte und meldet sich zum Bestellen an`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockServer(page, "guest");
    await page.goto("/shop");
    await expect(page.getByTestId("shop-product-loewen-shirt")).toBeVisible();
    await expect(page.getByTestId("shop-product-trikot-gamertag")).toHaveCount(0);
    await expect(page.getByTestId("shop-price-loewen-shirt")).toContainText("29,90 €");
    await expect(page.getByTestId("shop-price-loewen-shirt")).not.toContainText("Mitgliederpreis");
    await noSideScroll(page);

    await page.getByTestId("shop-product-loewen-shirt").click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Löwen-Shirt");
    await expect(page.getByTestId("shop-product-price")).toHaveText("29,90 €");
    await expect(page.getByTestId("shop-notes")).toContainText("Widerruf");
    await expect(page.getByTestId("shop-notes")).toContainText("nur mit Konto");
    await expect(page.getByTestId("shop-add-to-cart")).toHaveCount(0);
    await expect(page.getByTestId("shop-login")).toHaveAttribute("href", "/login?next=/shop/loewen-shirt");
    await noSideScroll(page);
  });
}

test("Shop: ein Mitgliederprodukt ist für Gäste und Spieler nicht abrufbar", async ({ page }) => {
  for (const role of ["guest", "player"]) {
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await mockServer(page, role);
    await page.goto("/shop/trikot-gamertag");
    await expect(page.getByText("Dieses Produkt gibt es nicht")).toBeVisible();
    await expect(page.getByText("Nur für Mitglieder, mit deinem Gamertag.")).toHaveCount(0);
  }
});

for (const role of ["member", "admin"]) {
  test(`Shop: ${role === "member" ? "Mitglied" : "Admin mit Mitgliedschaft"} sieht Mitgliederprodukte mit Mitgliederpreis und legt in den Warenkorb`, async ({ page }) => {
    const state = await mockServer(page, role);
    await page.goto("/shop");
    await expect(page.getByTestId("shop-product-trikot-gamertag")).toBeVisible();
    await expect(page.getByTestId("shop-price-trikot-gamertag")).toContainText("34,90 €");
    await expect(page.getByTestId("shop-price-trikot-gamertag")).toContainText("Mitgliederpreis");

    await page.goto("/shop/trikot-gamertag");
    await expect(page.getByTestId("shop-member-price")).toHaveText("Mitgliederpreis");
    // Farbe und Größe mit der Tastatur: Weiß gibt es nicht, also bleibt Schwarz wählbar; Pfeil nach rechts wechselt die Größe.
    await expect(page.getByTestId("shop-farbe-White").locator("input")).toBeDisabled();
    await page.getByTestId("shop-groesse-S").locator("input").focus();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("shop-groesse-M").locator("input")).toBeChecked();
    await page.getByTestId("shop-quantity").fill("2");
    await page.getByTestId("shop-gamertag").fill("Testlöwe");
    await page.getByTestId("shop-add-to-cart").click();
    await expect(page.getByTestId("shop-added")).toContainText("Zur Kasse");
    // Der bisherige Warenkorb bleibt, die neue Position kommt dazu - nie ein Preis.
    expect(state.puts).toEqual([{ items: [
      { variant_id: "v-9", quantity: 1, gamertag: null },
      { variant_id: "v-2", quantity: 2, gamertag: "Testlöwe" },
    ] }]);
  });
}

test("Shop: ohne Shop-Zugang sagt die Seite, dass es den Shop gerade nicht gibt", async ({ page }) => {
  const state = { puts: [], closed: true };
  await mockServer(page, "player", state);
  await page.goto("/shop");
  await expect(page.getByText("Den Shop gibt es gerade nicht")).toBeVisible();
});

const { test, expect } = require("@playwright/test");

// Shop-Seiten, Rest von #1712: Menüeintrag nur bei sichtbarem Shop, Größentabelle in cm, der Gamertag aus dem
// Vereinsprofil als änderbarer Vorschlag und die Vorschau des Druckbilds, die vor „In den Warenkorb“ bestätigt wird.
// Der nachgestellte Server entscheidet wie der echte: den Shop-Eintrag im Menü gibt er nur, wenn die Person den Shop
// sehen darf. Namen erfunden.

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");
const USERS = {
  guest: null,
  player: { id: "u-2", username: "spieler", display_name: "Test Spieler", role: "player", is_club_member: false },
  member: { id: "u-1", username: "testloewe", display_name: "Test Löwe", role: "player", is_club_member: true },
  admin: { id: "u-3", username: "vorstand", display_name: "Test Vorstand", role: "club_admin", is_club_member: true },
};
const NAV = [
  { key: "home", to: "/", label: "Start", order: 0 },
  { key: "news", to: "/news", label: "News", order: 1 },
  { key: "shop", to: "/shop", label: "Shop", order: 7 },
  { key: "faq", to: "/faq", label: "FAQ", order: 8 },
];
const CHART = { measures: ["Brustweite", "Länge"], note: "Liegend gemessen, ± 2 cm.", rows: [
  { size: "S", values: [46, 69] }, { size: "M", values: [51, 71.5] }, { size: "L", values: [56, null] }] };
const VARIANTS = ["S", "M", "L"].map((size, index) => ({
  id: `v-${index + 1}`, label: `${size}, Schwarz`, size, size_label: size, color: "Black", color_label: "Schwarz", color_code: "#000000",
  orderable: true, price_cents: 3490, price_note: "zzgl. Versand, genauer Betrag an der Kasse",
})).concat([{ id: "v-9", label: "M, Weiß", size: "M", size_label: "M", color: "White", color_label: "Weiß", color_code: "#ffffff",
  orderable: true, price_cents: 3490, price_note: "zzgl. Versand, genauer Betrag an der Kasse" }]);

function productPage(role) {
  const member = role === "member" || role === "admin";
  return {
    buyer_kind: member ? "member" : "public", signed_in: Boolean(USERS[role]), price_label: member ? "Mitgliederpreis" : null,
    product: { slug: "trikot", title: "Trikot mit Gamertag", description: "Schwarzes Trikot.", members_only: false,
      personalization: { gamertag: true, number: false }, price_from_cents: 3490, orderable: true },
    variants: VARIANTS, notes: { delivery: "Lieferung in Österreich.", personalization: "Nur für dich gedruckt.",
      withdrawal: "Kein Widerruf bei Personalisierung.", account: "Bestellen geht nur mit Konto." },
    max_quantity: 20, size_chart: CHART,
    gamertag_default: member ? "Testloewe" : null,
    preview_areas: member ? [{ key: "front", label: "Vorderseite", gamertag: true, number: false }] : [],
  };
}

async function mockServer(page, role, { shopVisible = true } = {}) {
  const state = { previews: [], puts: [] };
  const user = USERS[role];
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false,
      tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return user ? json(user) : json({ detail: "Nicht angemeldet" }, 401);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/nav") return json({ items: shopVisible ? NAV : NAV.filter((item) => item.key !== "shop") });
    if (path === "/leagues") return json({ leagues: [] });
    if (path === "/shop/products/trikot/preview") {
      const body = request.postDataJSON();
      state.previews.push(body);
      if ((body.gamertag || "").includes("🦁")) return json({ detail: "Emojis und Symbole gehen im Druck nicht." }, 400);
      return route.fulfill({ status: 200, contentType: "image/png", body: PNG });
    }
    if (path === "/shop/products/trikot") return shopVisible ? json(productPage(role)) : json({ detail: "Diese Seite gibt es nicht." }, 404);
    if (path === "/shop/cart" && request.method() === "GET") return json({ items: [] });
    if (path === "/shop/cart" && request.method() === "PUT") {
      state.puts.push(request.postDataJSON());
      return json({ items: [] });
    }
    if (request.method() !== "GET") return json({ ok: true });
    return json(/notifications|sponsors|partners|events|site-banners/.test(path) ? [] : {});
  });
  return state;
}

for (const [role, shopVisible] of [["guest", false], ["player", false], ["member", true], ["admin", true]]) {
  test(`Menü (${role}): der Shop steht nur drin, wenn der Server ihn für die Person zeigt`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page, role, { shopVisible });
    await page.goto("/");
    await expect(page.getByTestId("nav-news")).toBeVisible();
    await expect(page.getByTestId("nav-shop")).toHaveCount(shopVisible ? 1 : 0);
    if (shopVisible) await expect(page.getByTestId("nav-shop")).toHaveAttribute("href", "/shop");
  });
}

test("Menü am Handy: Shop-Eintrag bei sichtbarem Shop, sonst nicht", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, "member");
  await page.goto("/");
  await page.getByTestId("nav-mobile-toggle").click();
  await expect(page.getByTestId("mobile-nav-shop")).toBeVisible();
  await expect(page.getByTestId("mobile-nav-shop")).toHaveAttribute("href", "/shop");
});

test("Größentabelle: mit der Tastatur aufklappbar, Maße in cm, die gewählte Größe markiert", async ({ page }) => {
  await mockServer(page, "guest", { shopVisible: true });
  await page.goto("/shop/trikot");
  const chart = page.getByTestId("shop-size-chart");
  await expect(chart).toBeVisible();
  await expect(chart.getByRole("table")).toBeHidden();
  await chart.locator("summary").focus();
  await page.keyboard.press("Enter");
  const table = chart.getByRole("table");
  await expect(table).toBeVisible();
  await expect(table.getByRole("columnheader")).toHaveText(["Größe", "Brustweite", "Länge"]);
  await expect(page.getByTestId("shop-size-row-M")).toContainText("71,5");
  await expect(page.getByTestId("shop-size-row-L")).toContainText("–");
  await expect(page.getByTestId("shop-size-row-S")).toHaveAttribute("aria-current", "true");
  await page.getByTestId("shop-size-M").click();
  await expect(page.getByTestId("shop-size-row-M")).toHaveAttribute("aria-current", "true");
  await expect(chart).toContainText("Liegend gemessen");
  await expect(page.getByTestId("shop-print-preview")).toHaveCount(0);
});

test("Mitglied: Gamertag aus dem Vereinsprofil, Vorschau vom Server, Bestätigung vor dem Warenkorb", async ({ page }) => {
  const state = await mockServer(page, "member");
  await page.goto("/shop/trikot");
  const field = page.getByTestId("shop-gamertag");
  await expect(field).toHaveValue("Testloewe");
  await expect(page.getByTestId("shop-preview-image-front")).toBeVisible();
  await expect.poll(() => state.previews.at(-1)).toEqual({ placement: "front", color: "Black", gamertag: "Testloewe" });

  const add = page.getByTestId("shop-add-to-cart");
  await expect(add).toBeDisabled();
  await page.getByTestId("shop-confirm-print").locator("input").check();
  await expect(add).toBeEnabled();

  // Ein anderer Name ist ein anderes Druckbild: die Bestätigung gilt nicht mehr.
  await field.fill("Rudel Zwei");
  await expect(add).toBeDisabled();
  await expect.poll(() => state.previews.at(-1)?.gamertag).toBe("Rudel Zwei");
  await page.getByTestId("shop-confirm-print").locator("input").check();
  await page.getByTestId("shop-color-White").click();
  await expect(add).toBeDisabled();
  await expect.poll(() => state.previews.at(-1)?.color).toBe("White");
  await page.getByTestId("shop-confirm-print").locator("input").check();
  await add.click();
  await expect(page.getByTestId("shop-added")).toBeVisible();
  expect(state.puts.at(-1)).toEqual({ items: [{ variant_id: "v-9", quantity: 1, gamertag: "Rudel Zwei" }] });
});

test("Mitglied: ein Name, der nicht druckbar ist, zeigt den Grund und lässt nicht bestellen", async ({ page }) => {
  await mockServer(page, "member");
  await page.goto("/shop/trikot");
  await page.getByTestId("shop-gamertag").fill("Löwe 🦁");
  await expect(page.getByTestId("shop-preview-error-front")).toContainText("Emojis");
  await expect(page.getByTestId("shop-confirm-print").locator("input")).toBeDisabled();
  await expect(page.getByTestId("shop-add-to-cart")).toBeDisabled();
  // Ohne Gamertag gibt es nichts zu bestätigen.
  await page.getByTestId("shop-gamertag").fill("");
  await expect(page.getByTestId("shop-confirm-print")).toHaveCount(0);
  await expect(page.getByTestId("shop-add-to-cart")).toBeEnabled();
});

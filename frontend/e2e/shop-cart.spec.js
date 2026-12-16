const { test, expect } = require("@playwright/test");

// Warenkorb oben rechts (#3100): Symbol mit Zähler im Kopf, Seitenleiste mit Menge, Größe und Entfernen, Produktbilder in
// der Übersicht. Der nachgestellte Server rechnet wie der echte: Preis je Stück vom Server, der Browser schickt nur
// Variante, Menge und Gamertag. Namen und Bilder erfunden.

const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const MEMBER = { id: "u-1", username: "testloewe", display_name: "Test Löwe", role: "player", is_club_member: true };
const PIXEL = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkqGeoBwADhQGAWjR9awAAAABJRU5ErkJggg==", "base64");
const SIZES = { "v-m": "M", "v-l": "L", "v-xl": "XL" };
const IMAGE = { src: "/api/shop/products/vereinsshirt/images/i-1/960.webp", srcset: "/api/shop/products/vereinsshirt/images/i-1/960.webp 960w", alt: "Vereinsshirt vorne", width: 960, height: 960 };

function line(row, index) {
  return {
    ...row, position: index + 1, orderable: true, price: { price_cents: 2490 }, line_total_cents: 2490 * row.quantity,
    product_title: "Vereinsmitgliedershirt", product_slug: "vereinsshirt", variant_label: `Black / ${SIZES[row.variant_id]}`,
    variant_display: `Schwarz / ${SIZES[row.variant_id]}`, color: "Black", size: SIZES[row.variant_id], image: IMAGE,
    size_choices: Object.entries(SIZES).map(([id, label]) => ({ variant_id: id, size: label, label, orderable: id !== "v-xl" })),
  };
}

function cart(items) {
  const rows = items.map(line);
  return { buyer_kind: "member", items: rows, item_count: rows.reduce((sum, row) => sum + row.quantity, 0),
    items_total_cents: rows.reduce((sum, row) => sum + row.line_total_cents, 0), all_orderable: true,
    note: "Preise inkl. Steuer, zzgl. Versand.", notices: [], limits: { max_quantity: 20 } };
}

async function mockServer(page, state) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false,
      tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return json(MEMBER);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path.includes("/images/")) return route.fulfill({ status: 200, contentType: "image/png", body: PIXEL });
    if (path === "/shop/products") {
      return json({ buyer_kind: "member", signed_in: true, price_label: "Mitgliederpreis", products: [
        { slug: "vereinsshirt", title: "Vereinsmitgliedershirt", teaser: "Das Shirt für Mitglieder.", members_only: true,
          personalization: { gamertag: true, number: false }, price_from_cents: 2490, orderable: true,
          colors: [{ label: "Schwarz", code: "#000000" }], sizes: ["M", "L"], image: IMAGE },
        { slug: "kappe", title: "Kappe", teaser: "Ohne Bild.", members_only: false, personalization: { gamertag: false, number: false },
          price_from_cents: 1990, orderable: true, colors: [], sizes: [], image: null },
      ] });
    }
    if (path === "/shop/cart" && request.method() === "GET") return json(cart(state.items));
    if (path === "/shop/cart" && request.method() === "PUT") {
      state.puts.push(request.postDataJSON());
      state.items = request.postDataJSON().items;
      return json(cart(state.items));
    }
    if (request.method() !== "GET") return json({ ok: true });
    return json(/notifications|sponsors|partners|events|site-banners/.test(path) ? [] : {});
  });
}

for (const [label, width, height] of WIDTHS) {
  test(`Warenkorb (${label}): Zähler oben rechts, Menge, Größe und entfernen in der Seitenleiste`, async ({ page }, info) => {
    await page.setViewportSize({ width, height });
    const state = { items: [{ variant_id: "v-m", quantity: 2, gamertag: "Testlöwe" }], puts: [] };
    await mockServer(page, state);
    await page.goto("/shop");

    // Übersicht mit Titelbild (#3067); ohne Bild keins.
    await expect(page.getByTestId("shop-cover-vereinsshirt")).toBeVisible();
    await expect(page.getByTestId("shop-cover-kappe")).toHaveCount(0);
    await expect(page.getByTestId("shop-cart-count")).toHaveText("2");
    await page.screenshot({ path: info.outputPath(`shop-${label}.png`), fullPage: true });

    await page.getByTestId("shop-cart-button").click();
    const sheet = page.getByRole("dialog", { name: "Warenkorb" });
    await expect(sheet).toBeVisible();
    await expect(page.getByTestId("shop-cart-variant-1")).toHaveText("Schwarz / M");
    await expect(page.getByTestId("shop-cart-total")).toHaveText("49,80 €");
    await page.screenshot({ path: info.outputPath(`cart-${label}.png`) });

    await page.getByTestId("shop-cart-plus-1").click();
    await expect(page.getByTestId("shop-cart-quantity-1")).toHaveText("3");
    await expect(page.getByTestId("shop-cart-count")).toHaveText("3");
    await expect(page.getByTestId("shop-cart-total")).toHaveText("74,70 €");

    await page.getByTestId("shop-cart-size-1").selectOption("v-l");
    await expect(page.getByTestId("shop-cart-variant-1")).toHaveText("Schwarz / L");
    await expect(page.getByTestId("shop-cart-size-1").locator("option[value=v-xl]")).toBeDisabled();

    await page.getByTestId("shop-cart-remove-1").click();
    await expect(page.getByTestId("shop-cart-empty")).toBeVisible();
    expect(state.puts).toEqual([
      { items: [{ variant_id: "v-m", quantity: 3, gamertag: "Testlöwe" }] },
      { items: [{ variant_id: "v-l", quantity: 3, gamertag: "Testlöwe" }] },
      { items: [] },
    ]);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
}

test("Warenkorb: außerhalb des Shops steht das Symbol nur mit Inhalt da", async ({ page }) => {
  const state = { items: [], puts: [] };
  await mockServer(page, state);
  await page.goto("/news");
  await expect(page.getByTestId("site-header")).toBeVisible();
  await expect(page.getByTestId("shop-cart-button")).toHaveCount(0);
});

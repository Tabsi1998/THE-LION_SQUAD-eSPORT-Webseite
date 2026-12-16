const { test, expect } = require("@playwright/test");

// Shop nach dem Entwurf (#3100, docs/entwicklung/shop-design-3100.md): Raster mit Bild 4:5 auf Studio-Grund,
// Abzeichen, Filter-Chips aus den echten Produkten, Sortieren, zweites Bild mit der Maus, Galerie mit Farbwechsel und
// Zoom. Produkte, Namen und Bilder erfunden.

const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const PIXEL = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkqGeoBwADhQGAWjR9awAAAABJRU5ErkJggg==", "base64");

function image(id, color, view) {
  const src = `/api/shop/products/vereinsshirt/images/${id}/960.webp`;
  return { id, color, color_label: color === "Black" ? "Schwarz" : "Weiß", view, view_label: view === "front" ? "Vorderseite" : "Rückseite",
    alt: "", src, srcset: `${src} 960w`, width: 960, height: 1200 };
}
const IMAGES = [image("b-front", "Black", "front"), image("b-back", "Black", "back"), image("w-front", "White", "front"), image("w-back", "White", "back")];
const PRODUCTS = [
  { slug: "vereinsshirt", title: "Vereinsmitgliedershirt", members_only: true, personalization: { gamertag: true, number: false },
    price_from_cents: 2490, category: { key: "shirts", label: "Shirts" }, image: IMAGES[0], hover_image: IMAGES[1] },
  { slug: "hoodie", title: "Squad Hoodie", members_only: false, personalization: { gamertag: false, number: false },
    price_from_cents: 5490, category: { key: "hoodies", label: "Hoodies" }, image: null, hover_image: null },
  { slug: "kappe", title: "Kappe", members_only: false, personalization: { gamertag: false, number: false },
    price_from_cents: 1990, category: { key: "accessoires", label: "Accessoires" }, image: null, hover_image: null },
];
const VARIANTS = ["Black", "White"].flatMap((color) => ["M", "L"].map((size) => ({
  id: `${color}-${size}`, label: `${size}, ${color}`, size, size_label: size, color, color_label: color === "Black" ? "Schwarz" : "Weiß",
  color_code: color === "Black" ? "#000000" : "#ffffff", orderable: true, price_cents: 2490, price_note: "zzgl. Versand" })));

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false,
      tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return json({ detail: "Nicht angemeldet" }, 401);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path.includes("/images/")) return route.fulfill({ status: 200, contentType: "image/png", body: PIXEL });
    const common = { buyer_kind: "member", signed_in: false, price_label: "Mitgliederpreis" };
    if (path === "/shop/products") {
      return json({ ...common, products: PRODUCTS.map((row) => ({ ...row, teaser: "", orderable: true,
        colors: [{ label: "Schwarz", code: "#000000" }, { label: "Weiß", code: "#ffffff" }], sizes: ["M", "L"] })) });
    }
    if (path === "/shop/products/vereinsshirt") {
      return json({ ...common, product: { ...PRODUCTS[0], description: "Das Shirt für Mitglieder.", orderable: true },
        variants: VARIANTS, images: IMAGES, notes: { delivery: "Lieferung.", withdrawal: "Widerruf.", account: "Konto." }, max_quantity: 20 });
    }
    if (request.method() !== "GET") return json({ ok: true });
    return json(/notifications|sponsors|partners|events|site-banners/.test(path) ? [] : {});
  });
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

for (const [label, width, height] of WIDTHS) {
  test(`Shop-Übersicht (${label}): Raster, Abzeichen, Filter und Sortieren`, async ({ page }, info) => {
    await page.setViewportSize({ width, height });
    await mockServer(page);
    await page.goto("/shop");
    const cards = page.getByTestId("shop-products").locator("> li");
    await expect(cards).toHaveCount(3);
    await expect(page.getByTestId("shop-badge-members")).toHaveText("Nur Mitglieder");
    await expect(page.getByTestId("shop-badge-gamertag")).toHaveText("Mit Gamertag");
    // Bild 4:5
    const box = await page.getByTestId("shop-image-vereinsshirt").boundingBox();
    expect(Math.abs(box.height / box.width - 1.25)).toBeLessThan(0.02);
    // Spalten: Handy 2, PC 4 (zwei Karten in der ersten Zeile nebeneinander)
    const first = await cards.nth(0).boundingBox();
    const second = await cards.nth(1).boundingBox();
    expect(Math.round(first.y)).toBe(Math.round(second.y));
    await page.screenshot({ path: info.outputPath(`overview-${label}.png`) });

    // Filterzeile (#3133): am Handy Sortieren unter den Chips, damit die Chips die ganze Breite haben; am PC rechts daneben.
    const filters = await page.getByTestId("shop-filters").boundingBox();
    const sort = await page.getByTestId("shop-sort").boundingBox();
    if (width < 640) {
      expect(sort.y).toBeGreaterThanOrEqual(filters.y + filters.height - 1);
      expect(filters.width).toBeGreaterThan(width * 0.85);
      for (const key of ["all", "shirts", "hoodies", "accessoires"]) await expect(page.getByTestId(`shop-filter-${key}`)).toBeInViewport();
    } else {
      expect(Math.abs((sort.y + sort.height / 2) - (filters.y + filters.height / 2))).toBeLessThan(8);
    }

    await page.getByTestId("shop-filter-hoodies").click();
    await expect(cards).toHaveCount(1);
    await expect(page.getByTestId("shop-filter-hoodies")).toHaveAttribute("aria-pressed", "true");
    await page.getByTestId("shop-filter-all").click();
    await page.getByTestId("shop-sort").selectOption("price-asc");
    await expect(cards.nth(0)).toContainText("Kappe");
    await noSideScroll(page);
  });

  test(`Produktseite (${label}): Galerie 4:5 auf Studio-Grund, Farbwechsel tauscht die Bilder`, async ({ page }, info) => {
    await page.setViewportSize({ width, height });
    await mockServer(page);
    await page.goto("/shop/vereinsshirt");
    const main = page.getByTestId("shop-gallery-image");
    await expect(main).toHaveAttribute("src", /b-front/);
    const box = await page.getByTestId("shop-gallery-main").boundingBox();
    expect(Math.abs(box.height / box.width - 1.25)).toBeLessThan(0.02);
    await page.getByTestId("shop-gallery-thumb-back").click();
    await expect(main).toHaveAttribute("src", /b-back/);
    await page.screenshot({ path: info.outputPath(`product-${label}.png`) });
    await page.getByTestId("shop-color-White").click();
    await expect(main).toHaveAttribute("src", /w-back/);
    if (width >= 1024) {
      // Am PC stehen die Vorschaubilder links neben dem großen Bild.
      const thumbs = await page.getByTestId("shop-gallery-thumbs").boundingBox();
      expect(thumbs.x + thumbs.width).toBeLessThanOrEqual(box.x + 1);
    }
    await noSideScroll(page);
  });
}

test("Übersicht am PC: mit der Maus das zweite Bild", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockServer(page);
  await page.goto("/shop");
  const hover = page.getByTestId("shop-hover-image-vereinsshirt");
  await expect(hover).toHaveCSS("opacity", "0");
  await page.getByTestId("shop-product-vereinsshirt").hover();
  await expect(hover).toHaveCSS("opacity", "1");
  // Unten auf dem Bild „Schnellansicht“ wie im Entwurf (#3133).
  await expect(page.getByTestId("shop-quick-vereinsshirt")).toHaveText("Schnellansicht");
  await expect(page.getByTestId("shop-quick-vereinsshirt")).toHaveCSS("opacity", "1");
});

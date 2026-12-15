const { test, expect } = require("@playwright/test");

// Galerie im Shop (#1712, Rest): Titelbild in der Liste, auf der Produktseite die freigegebenen Fotos und Mockups -
// die Farbwahl wechselt die Bilder (die Ansicht bleibt), Vorder- und Rückseite, Großansicht mit Lupe, alles mit der
// Tastatur. Der nachgestellte Server entscheidet wie der echte: ein Gast bekommt Mitgliederprodukte und deren Bilder
// gar nicht. Namen und Bilder erfunden.

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");
const USERS = { guest: null, member: { id: "u-1", username: "testloewe", display_name: "Test Löwe", role: "player", is_club_member: true } };
const COLORS = { Black: "Schwarz", White: "Weiß" };
const VIEWS = { front: "Vorne", back: "Hinten" };

function image(slug, color, view, cover = false) {
  const id = `${color.toLowerCase()}-${view}`;
  const url = (width) => `/api/shop/products/${slug}/images/${id}/${width}.webp`;
  return { id, source: "mockup", color, color_label: COLORS[color], view, view_label: VIEWS[view], cover, width: 1000, height: 1000,
    alt: `Trikot in ${COLORS[color]}, Ansicht ${VIEWS[view].toLowerCase()}`, src: url(960), srcset: `${url(480)} 480w, ${url(960)} 960w` };
}
const IMAGES = [image("trikot", "Black", "front", true), image("trikot", "Black", "back"), image("trikot", "White", "front"), image("trikot", "White", "back")];
const VARIANTS = Object.entries(COLORS).map(([color, label], index) => ({ id: `v-${index}`, label: `M, ${label}`, size: "M", size_label: "M",
  color, color_label: label, color_code: color === "Black" ? "#000000" : "#ffffff", orderable: true, price_cents: 3490 }));
const PUBLIC = { slug: "trikot", title: "Trikot", teaser: "Schwarz oder weiß.", members_only: false, colors: [],
  personalization: { gamertag: false }, price_from_cents: 3490, image: IMAGES[0] };
const MEMBERS = { slug: "mitglieder-shirt", title: "Mitglieder-Shirt", members_only: true, colors: [], personalization: {},
  price_from_cents: 2490, image: { ...image("mitglieder-shirt", "Black", "front", true), alt: "Mitglieder-Shirt" } };

async function mockServer(page, role) {
  const seen = [];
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
    if (path.includes("/images/")) {
      seen.push(path);
      // Wie der Server: Bilder eines Mitgliederprodukts bekommt ein Gast nicht.
      if (path.startsWith("/shop/products/mitglieder-shirt/") && !user) return json({ detail: "Nicht gefunden." }, 404);
      return route.fulfill({ status: 200, contentType: "image/png", body: PNG });
    }
    if (path === "/auth/me") return user ? json(user) : json({ detail: "Nicht angemeldet" }, 401);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/nav") return json({ items: [{ key: "shop", to: "/shop", label: "Shop", order: 7 }] });
    if (path === "/leagues") return json({ leagues: [] });
    if (path === "/shop/products") {
      return json({ signed_in: Boolean(user), buyer_kind: user ? "member" : "public", price_label: user ? "Mitgliederpreis" : null,
        products: user ? [PUBLIC, MEMBERS] : [PUBLIC] });
    }
    if (path === "/shop/products/trikot") {
      return json({ buyer_kind: user ? "member" : "public", signed_in: Boolean(user), price_label: null, product: PUBLIC, variants: VARIANTS,
        images: IMAGES, notes: { delivery: "Lieferung in Österreich.", withdrawal: "14 Tage.", account: "Nur mit Konto." }, max_quantity: 20,
        size_chart: null, preview_areas: [] });
    }
    if (request.method() !== "GET") return json({ ok: true });
    return json(/notifications|sponsors|partners|events|site-banners/.test(path) ? [] : {});
  });
  return seen;
}

const mainImage = (page) => page.getByTestId("shop-gallery-image");

test("Liste: Titelbild je Produkt mit Alt-Text und Breitenangabe; ein Gast lädt kein Bild eines Mitgliederprodukts", async ({ page }) => {
  const seen = await mockServer(page, "guest");
  await page.goto("/shop");
  const cover = page.getByTestId("shop-cover-trikot");
  await expect(cover).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht vorne");
  await expect(cover).toHaveAttribute("sizes", /22rem/);
  await expect(page.getByTestId("shop-product-mitglieder-shirt")).toHaveCount(0);
  expect(seen.some((path) => path.includes("mitglieder-shirt"))).toBe(false);
});

test("Liste: ein Mitglied sieht auch das Titelbild des Mitgliederprodukts", async ({ page }) => {
  await mockServer(page, "member");
  await page.goto("/shop");
  await expect(page.getByTestId("shop-cover-mitglieder-shirt")).toHaveAttribute("alt", "Mitglieder-Shirt");
});

test("Produktseite: Farbwahl wechselt die Bilder, die Ansicht bleibt; Vorder- und Rückseite", async ({ page }) => {
  await mockServer(page, "guest");
  await page.goto("/shop/trikot");
  await expect(mainImage(page)).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht vorne");
  await expect(page.getByTestId("shop-gallery-thumbs").getByRole("button")).toHaveCount(2);

  await page.getByTestId("shop-gallery-thumb-back").click();
  await expect(mainImage(page)).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht hinten");
  await expect(page.getByTestId("shop-gallery-thumb-back")).toHaveAttribute("aria-pressed", "true");

  await page.getByTestId("shop-color-White").click();
  await expect(mainImage(page)).toHaveAttribute("alt", "Trikot in Weiß, Ansicht hinten");
  await expect(mainImage(page)).toHaveAttribute("src", /white-back\/960\.webp/);
  await page.getByTestId("shop-gallery-thumb-front").click();
  await expect(mainImage(page)).toHaveAttribute("alt", "Trikot in Weiß, Ansicht vorne");
});

test("Tastatur: Pfeile blättern in den Ansichten, Enter öffnet die Großansicht, Lupe, Escape schließt", async ({ page }) => {
  await mockServer(page, "guest");
  await page.goto("/shop/trikot");
  await page.getByTestId("shop-gallery-thumb-front").focus();
  await page.keyboard.press("ArrowRight");
  await expect(mainImage(page)).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht hinten");
  await expect(page.getByTestId("shop-gallery-thumb-back")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(mainImage(page)).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht vorne");

  await page.getByTestId("shop-gallery-main").focus();
  await page.keyboard.press("Enter");
  const zoom = page.getByTestId("shop-gallery-zoom");
  await expect(zoom).toBeVisible();
  await expect(zoom).toHaveAttribute("aria-modal", "true");
  await expect(page.getByTestId("shop-gallery-zoom-image")).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht vorne");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("shop-gallery-zoom-image")).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht hinten");
  await page.getByTestId("shop-gallery-zoom-toggle").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("shop-gallery-zoom-toggle")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("shop-gallery-zoom-image")).toHaveClass(/is-zoomed/);
  await page.keyboard.press("Escape");
  await expect(zoom).toHaveCount(0);
  // Die Großansicht hat beim Blättern die Ansicht mitgenommen.
  await expect(mainImage(page)).toHaveAttribute("alt", "Trikot in Schwarz, Ansicht hinten");
});

test("mit „Bewegung reduzieren“ steht die Lupe ohne Übergang", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await mockServer(page, "guest");
  await page.goto("/shop/trikot");
  await page.getByTestId("shop-gallery-main").click();
  const duration = await page.getByTestId("shop-gallery-zoom-image").evaluate((node) => getComputedStyle(node).transitionDuration);
  expect(Number.parseFloat(duration)).toBeLessThan(0.01);
});

const { test, expect } = require("@playwright/test");

// Kasse des Shops (#1714): Anschrift, abweichender Empfänger, Vorschau des Gamertags bestätigen, Bedingungen akzeptieren,
// bestellen - danach die Zusammenfassung mit Überweisung und Zahlungsziel. Doppelklick und Reload erzeugen keine zweite
// Bestellung (derselbe Schlüssel); nach einem Reload führt die Kasse zur schon angelegten Bestellung. Der Gesamtbetrag
// samt Versand steht von selbst direkt über „Zahlungspflichtig bestellen“ (§ 8 FAGG). Ohne Shop-Zugang: „Den Shop gibt es
// gerade nicht.“ Positionen mit Gamertag zeigen das Mockup mit dem eigenen Namen (#1710); ohne fertiges Mockup wird nicht
// bestellt. Server nachgestellt, Namen erfunden.

const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const MEMBER = { id: "u-1", username: "testloewe", display_name: "Test Löwe", role: "player", is_club_member: true };
const CART = {
  buyer_kind: "member", buyer_kind_changed: false, item_count: 2, items_total_cents: 4980, all_orderable: true,
  note: "zzgl. Versand, genauer Betrag an der Kasse", notices: [], expired: false, limits: { max_quantity: 20, expiry_days: 30 },
  items: [{ position: 1, variant_id: "v-1", quantity: 2, gamertag: "Testlöwe", orderable: true, problem: null, product_id: "p-1",
    product_title: "Löwen-Shirt", variant_label: "M, Schwarz", line_total_cents: 4980, price: { price_cents: 2490 } }],
};
const OVERVIEW = {
  cart: CART, preview_positions: [1], mockup_positions: [1], number_positions: [], number_consent: { version: "2026-10-28", text: "Einwilligung" },
  terms: { version: "entwurf-1702", draft: true, title: "Verkaufsbedingungen des Vereinsshops", url: null, text: "Platzhalter für die Bedingungen." },
  countries: ["AT"], payment: { method: "transfer", due_days: 14, note: "Der Versand beginnt erst, wenn deine Zahlung eingegangen ist." },
};

function mockups(state) {
  const done = state === "done";
  const images = done ? [{ view: "front", view_label: "Vorne", width: 1000, height: 1000, alt: "Löwen-Shirt mit deinem Gamertag, Ansicht Vorne",
    src: "/api/shop/checkout/mockups/m-1/front/960.webp", srcset: "/api/shop/checkout/mockups/m-1/front/480.webp 480w" }] : [];
  const detail = done ? null : "Für „Löwen-Shirt“ ließ sich keine Vorschau mit deinem Gamertag erzeugen - ohne Vorschau bestellt der Shop nicht.";
  return { items: [{ position: 1, product_title: "Löwen-Shirt", variant_label: "M, Schwarz", state, detail, images }], ready: done, pending: false };
}

function summary(body) {
  return {
    id: "o-1", status: "placed", status_label: "bestellt", created_at: "2026-12-09T10:00:00+00:00",
    items: [{ position: 1, product_title: "Löwen-Shirt", variant_label: "M, Schwarz", variant_display: "Schwarz / M", quantity: 2, line_total_cents: 4980, gamertag: "Testlöwe" }],
    amounts: { items_cents: 4980, markup_cents: 0, shipping_cents: 590, fees_cents: 0, total_cents: 5570, currency: "EUR" },
    billing_address: body.billing_address, shipping_address: body.shipping_address,
    payment: { method: "transfer", amount_cents: 5570, currency: "EUR", reference: "LSW-0A1B2C3D4E", due_date: "2026-12-23", due_days: 14,
      bank: { name: "Testverein", iban: "AT611904300234573201", bic: "BKAUATWW" },
      transfer: { name: "Testverein", iban: "AT611904300234573201", bic: "BKAUATWW", amount: 55.7, currency: "EUR", reference: "LSW-0A1B2C3D4E" },
      bank_note: null, note: "Der Versand beginnt erst, wenn deine Zahlung eingegangen ist." },
    terms: { version: "entwurf-1702", draft: true },
  };
}

async function mockServer(page, state) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false,
      tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return json(MEMBER);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/shop/checkout") {
      if (state.closed) return json({ detail: "Diese Seite gibt es nicht." }, 404);
      // Wie der Server: mit dem Schlüssel eines schon bestellten Versuchs kommt die Bestellung mit.
      const key = url.searchParams.get("key");
      state.lookups.push(key);
      return json({ ...OVERVIEW, placed_order_id: key && state.keys.has(key) && state.last ? state.last.id : null });
    }
    if (path === "/shop/checkout/mockups") {
      state.mockupCalls = (state.mockupCalls || 0) + 1;
      return json(mockups(state.mockup || "done"));
    }
    if (path.startsWith("/shop/checkout/mockups/")) return route.fulfill({ status: 404, body: "" });
    if (path === "/shop/checkout/quote") {
      state.quotes.push(request.postDataJSON());
      return json({ source: "printful_estimate", items_cents: 4980, shipping_cents: 590, fees_cents: 0, markup_cents: 0, total_cents: 5570, lines: [],
        shipping_source: "estimate", delivery: { shipping: "STANDARD", min_days: 3, max_days: 5, min_date: "2026-12-15", max_date: "2026-12-19" } });
    }
    if (path === "/shop/checkout/orders") {
      const body = request.postDataJSON();
      state.orders.push(body);
      // Wie der Server: derselbe Schlüssel liefert dieselbe Bestellung.
      await new Promise((resolve) => setTimeout(resolve, 300));
      const created = !state.keys.has(body.idempotency_key);
      state.keys.add(body.idempotency_key);
      state.last = summary(body);
      // Die Bestellung ist angelegt, aber die Antwort geht verloren (Reload, Verbindung weg).
      if (state.dropReply) return route.abort();
      return json({ order: state.last, created });
    }
    if (path === "/shop/orders/mine/o-1") return json(state.last);
    if (request.method() !== "GET") return json({ ok: true });
    return json(/notifications|sponsors|partners|events|site-banners/.test(path) ? [] : {});
  });
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

for (const [label, width, height] of WIDTHS) {
  test(`Kasse (${label}): Anschrift, Vorschau, Bedingungen, eine Bestellung, Überweisung`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const state = { quotes: [], orders: [], lookups: [], keys: new Set(), last: null };
    await mockServer(page, state);
    await page.goto("/shop/kasse");

    await expect(page.getByTestId("checkout-cart")).toContainText("Löwen-Shirt");
    await expect(page.getByTestId("checkout-terms-draft")).toBeVisible();
    // Ohne Angaben: kein Aufruf, die Pflichtfelder sind genannt.
    await page.getByTestId("checkout-submit").click();
    await expect(page.getByTestId("checkout-error")).toContainText("Anschrift");
    expect(state.orders).toHaveLength(0);

    await page.getByTestId("checkout-billing-name").fill("Testperson Eins");
    await page.getByTestId("checkout-billing-street").fill("Probegasse 1");
    await page.getByTestId("checkout-billing-zip").fill("1010");
    await page.getByTestId("checkout-billing-city").fill("Wien");
    await page.getByTestId("checkout-separate").check();
    await page.getByTestId("checkout-shipping-recipient").fill("Testperson Zwei");
    await page.getByTestId("checkout-shipping-street").fill("Musterweg 2/3");
    await page.getByTestId("checkout-shipping-zip").fill("80100");
    await page.getByTestId("checkout-submit").click();
    await expect(page.getByText("Die PLZ hat in Österreich vier Ziffern.")).toBeVisible();
    await page.getByTestId("checkout-shipping-zip").fill("8010");
    await page.getByTestId("checkout-shipping-city").fill("Graz");

    // Ohne Knopf: sobald die Lieferanschrift stimmt, steht der Gesamtbetrag mit Versand da - direkt vor dem Bestellknopf.
    await expect(page.getByTestId("checkout-quote-total")).toHaveText("55,70 €");
    await expect(page.getByTestId("checkout-shipping-total")).toHaveText("5,90 €");
    // Die Lieferzeit von Printful (#1715) steht unter dem Betrag.
    await expect(page.getByTestId("checkout-delivery")).toContainText(/voraussichtlich \S+ 15\. – \S+ 19\. Dezember/);
    expect(state.quotes.at(-1).shipping_address).toMatchObject({ recipient: "Testperson Zwei", zip: "8010", country: "AT" });
    const order = await page.evaluate(() => {
      const total = document.querySelector("[data-testid=checkout-total]");
      const button = document.querySelector("[data-testid=checkout-submit]");
      const between = [...document.querySelectorAll("[data-testid=checkout-total] ~ *")].filter((el) => el.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING);
      return { before: Boolean(total.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING), between: between.map((el) => el.dataset.testid || el.tagName) };
    });
    expect(order.before).toBe(true);
    expect(order.between.filter((name) => name !== "checkout-error")).toEqual([]);

    await expect(page.getByTestId("checkout-preview")).toContainText("Testlöwe");
    await expect(page.getByTestId("checkout-mockup-1")).toHaveAttribute("data-state", "done");
    await expect(page.getByAltText("Löwen-Shirt mit deinem Gamertag, Ansicht Vorne")).toHaveAttribute("width", "160");
    await page.getByTestId("checkout-submit").click();
    await expect(page.getByTestId("checkout-error")).toContainText("gedruckten Text");
    await page.getByTestId("checkout-preview-ok").check();
    await page.getByTestId("checkout-submit").click();
    await expect(page.getByTestId("checkout-error")).toContainText("Bedingungen");
    await page.getByTestId("checkout-terms").check();
    await noSideScroll(page);

    // Doppelklick: höchstens eine Anfrage, solange die erste läuft.
    await page.getByTestId("checkout-submit").dblclick();
    await expect(page.getByTestId("shop-order")).toBeVisible();
    expect(state.orders).toHaveLength(1);
    const body = state.orders[0];
    expect(body).toMatchObject({ terms_version: "entwurf-1702", preview_confirmed: true, expected_total_cents: 5570,
      billing_address: { name: "Testperson Eins", city: "Wien", country: "AT" }, shipping_address: { recipient: "Testperson Zwei", city: "Graz" } });
    expect(JSON.stringify(body)).not.toMatch(/price|variant_id|buyer_kind/);

    await expect(page.getByTestId("order-amount")).toHaveText("55,70 €");
    await expect(page.getByTestId("order-reference")).toHaveText("LSW-0A1B2C3D4E");
    await expect(page.getByTestId("order-due")).toContainText("23. Dezember");
    await expect(page.getByTestId("order-shipping-note")).toContainText("Zahlung");
    await expect(page.getByTestId("invoice-transfer-o-1")).toContainText("Verwendungszweck");
    await noSideScroll(page);

    // Reload der Zusammenfassung: vom Server, keine neue Bestellung.
    await page.reload();
    await expect(page.getByTestId("order-total")).toHaveText("55,70 €");
    expect(state.orders).toHaveLength(1);
  });
}

test("Kasse: Reload nach dem Absenden führt zur Bestellung - keine zweite", async ({ page }) => {
  const state = { quotes: [], orders: [], lookups: [], keys: new Set(), last: null, dropReply: true };
  await mockServer(page, state);
  await page.goto("/shop/kasse");
  await page.getByTestId("checkout-billing-name").fill("Testperson Eins");
  await page.getByTestId("checkout-billing-street").fill("Probegasse 1");
  await page.getByTestId("checkout-billing-zip").fill("1010");
  await page.getByTestId("checkout-billing-city").fill("Wien");
  await page.getByTestId("checkout-preview-ok").check();
  await page.getByTestId("checkout-terms").check();
  await expect(page.getByTestId("checkout-quote-total")).toHaveText("55,70 €");
  await page.getByTestId("checkout-submit").click();
  // Die Bestellung kam an, die Antwort nicht - die Seite zeigt einen Fehler, der Schlüssel bleibt.
  await expect(page.getByTestId("checkout-error")).toBeVisible();
  expect(state.orders).toHaveLength(1);
  const key = state.orders[0].idempotency_key;
  expect(await page.evaluate(() => window.sessionStorage.getItem("tls.shop.checkout.key"))).toBe(key);
  // Reload: die Kasse fragt mit dem Schlüssel nach und führt zur Bestellung, ohne erneut zu bestellen.
  state.dropReply = false;
  await page.reload();
  await expect(page).toHaveURL(/\/shop\/bestellung\/o-1$/);
  await expect(page.getByTestId("order-total")).toHaveText("55,70 €");
  expect(state.lookups).toContain(key);
  expect(state.orders).toHaveLength(1);
  expect(await page.evaluate(() => window.sessionStorage.getItem("tls.shop.checkout.key"))).toBeNull();
});

test("Kasse ohne Shop-Zugang: der Shop verrät nichts", async ({ page }) => {
  const state = { quotes: [], orders: [], lookups: [], keys: new Set(), last: null, closed: true };
  await mockServer(page, state);
  await page.goto("/shop/kasse");
  await expect(page.getByTestId("checkout-missing")).toHaveText("Den Shop gibt es gerade nicht.");
  await expect(page.getByTestId("checkout-submit")).toHaveCount(0);
});

test("Kasse: ohne Vorschau mit Gamertag wird nicht bestellt", async ({ page }) => {
  const state = { quotes: [], orders: [], lookups: [], keys: new Set(), last: null, mockup: "failed" };
  await mockServer(page, state);
  await page.goto("/shop/kasse");
  await expect(page.getByTestId("checkout-mockup-1")).toHaveAttribute("data-state", "failed");
  await expect(page.getByTestId("checkout-mockup-1")).toContainText("ließ sich keine Vorschau");
  await page.getByTestId("checkout-billing-name").fill("Testperson Eins");
  await page.getByTestId("checkout-billing-street").fill("Probegasse 1");
  await page.getByTestId("checkout-billing-zip").fill("1010");
  await page.getByTestId("checkout-billing-city").fill("Wien");
  await expect(page.getByTestId("checkout-quote-total")).toHaveText("55,70 €");
  await page.getByTestId("checkout-preview-ok").check();
  await page.getByTestId("checkout-terms").check();
  await page.getByTestId("checkout-submit").click();
  await expect(page.getByTestId("checkout-error")).toContainText("Vorschau mit deinem Gamertag");
  expect(state.orders).toHaveLength(0);
  // Noch einmal anfordern: jetzt klappt es, und bestellen geht.
  state.mockup = "done";
  await page.getByTestId("checkout-mockups-again").click();
  await expect(page.getByTestId("checkout-mockup-1")).toHaveAttribute("data-state", "done");
  await page.getByTestId("checkout-submit").click();
  await expect(page.getByTestId("shop-order")).toBeVisible();
  expect(state.orders).toHaveLength(1);
});

// Eine linke Kante (#1309): Kasse und Bestellung beginnen an der Kante des Logos, nicht mittig eingerückt.
for (const width of [768, 1440, 2560]) {
  test(`Kasse und Bestellung an der Kante des Logos (${width})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 });
    const state = { quotes: [], orders: [], lookups: [], keys: new Set(), last: summary({}) };
    await mockServer(page, state);
    for (const [path, id] of [["/shop/kasse", "checkout-cart"], ["/shop/bestellung/o-1", "order-total"]]) {
      await page.goto(path);
      await expect(page.getByTestId(id)).toBeVisible();
      const brand = page.getByTestId("site-header-brand");
      await expect(brand).toBeVisible();
      const logo = (await brand.boundingBox()).x;
      const title = (await page.locator("#main-content h1").first().boundingBox()).x;
      expect(Math.abs(title - logo), `${path}: Logo bei ${logo} px, Titel bei ${title} px`).toBeLessThanOrEqual(1);
    }
  });
}

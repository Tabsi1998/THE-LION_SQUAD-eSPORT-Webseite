import { cartCount, cartItems, currentCart, publishCart, shopAccessFromNav, subscribeCart, withQuantity, withVariant, withoutLine } from "./shopCart";

const CART = {
  items: [
    { position: 1, variant_id: "v-m", quantity: 2, gamertag: "Testlöwe", price: { price_cents: 2490 }, line_total_cents: 4980 },
    { position: 2, variant_id: "v-l", quantity: 1, gamertag: null, orderable: false },
    { position: 3, variant_id: "v-l", quantity: 3, gamertag: "Testlöwe" },
  ],
};

test("der Zähler zählt Stück, nicht Positionen", () => {
  expect(cartCount(CART)).toBe(6);
  expect(cartCount(null)).toBe(0);
});

test("an den Server gehen nur Variante, Menge und Gamertag - nie ein Preis", () => {
  expect(cartItems(CART)).toEqual([
    { variant_id: "v-m", quantity: 2, gamertag: "Testlöwe" },
    { variant_id: "v-l", quantity: 1, gamertag: null },
    { variant_id: "v-l", quantity: 3, gamertag: "Testlöwe" },
  ]);
});

test("Menge ändern bleibt zwischen 1 und der Höchstmenge", () => {
  expect(withQuantity(CART, 1, 5)[0].quantity).toBe(5);
  expect(withQuantity(CART, 1, 0)[0].quantity).toBe(1);
  expect(withQuantity(CART, 1, 99, 20)[0].quantity).toBe(20);
  expect(withQuantity(CART, 2, 4).map((row) => row.quantity)).toEqual([2, 4, 3]);
});

test("entfernen nimmt genau die Position heraus", () => {
  expect(withoutLine(CART, 2).map((row) => row.variant_id)).toEqual(["v-m", "v-l"]);
  expect(withoutLine({ items: [CART.items[0]] }, 1)).toEqual([]);
});

test("andere Größe tauscht die Variante; dieselbe Variante mit demselben Gamertag zählt zusammen", () => {
  expect(withVariant(CART, 2, "v-s")[1]).toEqual({ variant_id: "v-s", quantity: 1, gamertag: null });
  expect(withVariant(CART, 1, "v-l")).toEqual([
    { variant_id: "v-l", quantity: 1, gamertag: null },
    { variant_id: "v-l", quantity: 5, gamertag: "Testlöwe" },
  ]);
  expect(withVariant(CART, 1, "v-l", 4)[1].quantity).toBe(4);
  expect(withVariant(CART, 1, "v-m")).toEqual(cartItems(CART));
});

test("ein neuer Stand erreicht alle, die zuhören", () => {
  const seen = [];
  const stop = subscribeCart((cart, { open }) => seen.push([cartCount(cart), open]));
  publishCart(CART, { open: true });
  stop();
  publishCart(null);
  expect(seen).toEqual([[6, true]]);
  expect(currentCart()).toBeNull();
});

test("Shop-Zugang aus dem Menü: nur ein ausdrückliches „nein“ sperrt (#3134)", () => {
  expect(shopAccessFromNav({ items: [], shop: false })).toBe(false);
  expect(shopAccessFromNav({ items: [], shop: true })).toBe(true);
  expect(shopAccessFromNav({ items: [] })).toBe(true);
  expect(shopAccessFromNav([])).toBe(true);
});

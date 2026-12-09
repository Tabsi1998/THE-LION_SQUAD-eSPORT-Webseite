import { cartWithLine, chooseColor, colorsOf, initialChoice, pickVariant, sizesOf } from "./shopStorefront";

const V = [
  { id: "v-1", color: "Black", color_label: "Schwarz", color_code: "#000000", size: "S", size_label: "S", orderable: false },
  { id: "v-2", color: "Black", color_label: "Schwarz", color_code: "#000000", size: "M", size_label: "M", orderable: true },
  { id: "v-3", color: "White", color_label: "Weiß", color_code: "#ffffff", size: "S", size_label: "S", orderable: true },
  { id: "v-4", color: "Navy", color_label: "Marine", color_code: "#1c2a44", size: "M", size_label: "M", orderable: false },
];

test("Farben je einmal, mit Code und ob es sie zu kaufen gibt", () => {
  expect(colorsOf(V)).toEqual([
    { color: "Black", label: "Schwarz", code: "#000000", orderable: true },
    { color: "White", label: "Weiß", code: "#ffffff", orderable: true },
    { color: "Navy", label: "Marine", code: "#1c2a44", orderable: false },
  ]);
  expect(colorsOf([])).toEqual([]);
});

test("Größen je Farbe, ohne Farbe alle", () => {
  expect(sizesOf(V, "Black")).toEqual([{ size: "S", label: "S", orderable: false }, { size: "M", label: "M", orderable: true }]);
  expect(sizesOf(V, null).map((row) => [row.size, row.orderable])).toEqual([["S", true], ["M", true]]);
});

test("Variante zu Farbe und Größe; Produkte ohne Farbe oder Größe", () => {
  expect(pickVariant(V, { color: "White", size: "S" }).id).toBe("v-3");
  expect(pickVariant(V, { color: "White", size: "M" })).toBeNull();
  expect(pickVariant([{ id: "nur", orderable: true }], {}).id).toBe("nur");
});

test("Anfangs die erste bestellbare Variante", () => {
  expect(initialChoice(V)).toEqual({ color: "Black", size: "M" });
  expect(initialChoice([])).toEqual({ color: null, size: null });
});

test("Farbwechsel behält die Größe, wenn es sie gibt", () => {
  expect(chooseColor(V, { color: "Black", size: "S" }, "White")).toEqual({ color: "White", size: "S" });
  expect(chooseColor(V, { color: "White", size: "S" }, "Black")).toEqual({ color: "Black", size: "M" });
  expect(chooseColor(V, { color: "Black", size: "M" }, "Navy")).toEqual({ color: "Navy", size: "M" });
});

test("Warenkorb: dieselbe Variante mit demselben Gamertag zählt zusammen, nie über die Grenze, nie ein Preis", () => {
  const items = [{ variant_id: "v-2", quantity: 2, gamertag: "Testlöwe", price: { price_cents: 2490 }, position: 1 }];
  expect(cartWithLine(items, { variant_id: "v-2", quantity: 1, gamertag: " Testlöwe " })).toEqual([
    { variant_id: "v-2", quantity: 3, gamertag: "Testlöwe" },
  ]);
  expect(cartWithLine(items, { variant_id: "v-2", quantity: 1, gamertag: "" })).toEqual([
    { variant_id: "v-2", quantity: 2, gamertag: "Testlöwe" },
    { variant_id: "v-2", quantity: 1, gamertag: null },
  ]);
  expect(cartWithLine(items, { variant_id: "v-2", quantity: 9, gamertag: "Testlöwe" }, 5)[0].quantity).toBe(5);
  expect(cartWithLine(null, { variant_id: "v-3", quantity: 1 })).toEqual([{ variant_id: "v-3", quantity: 1, gamertag: null }]);
});

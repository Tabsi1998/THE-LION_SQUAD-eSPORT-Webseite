import { badgesOf, blobErrorText, filterChips, filterProducts, hasLongWord, sortProducts, cartWithLine, chooseColor, cmText, colorsOf, initialChoice, needsPrintConfirmation, pickVariant, previewCacheKey, printConfirmationKey, sizeChartView, sizesOf } from "./shopStorefront";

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

test("Maße in cm mit deutschem Komma, leer als Strich", () => {
  expect([cmText(51), cmText(71.04), cmText(71.5), cmText(null), cmText("x")]).toEqual(["51", "71", "71,5", "–", "–"]);
});

test("Größentabelle: Zeilen je Größe, die gewählte Größe markiert, ohne Maße keine Tabelle", () => {
  const chart = { measures: ["Brustweite", "Länge"], note: "Liegend gemessen.", rows: [
    { size: "M", values: [51, 71] }, { size: "L", values: [56, null] }] };
  expect(sizeChartView(chart, { size: "L", label: "L" })).toEqual({ measures: ["Brustweite", "Länge"], note: "Liegend gemessen.", rows: [
    { size: "M", cells: ["51", "71"], selected: false }, { size: "L", cells: ["56", "–"], selected: true }] });
  expect(sizeChartView(chart, { size: "2XL", label: "XXL" }).rows.some((row) => row.selected)).toBe(false);
  expect(sizeChartView(chart, { size: "m" }).rows[0].selected).toBe(true);
  expect(sizeChartView(null)).toBeNull();
  expect(sizeChartView({ measures: [], rows: [{ size: "M", values: [] }] })).toBeNull();
  expect(sizeChartView({ measures: ["Brust"], rows: [] })).toBeNull();
});

test("Bestätigen nur mit eigenem Gamertag auf einer Fläche mit Gamertag", () => {
  const areas = [{ key: "front", gamertag: true, number: false }];
  expect(needsPrintConfirmation(areas, "Loewe Eins")).toBe(true);
  expect(needsPrintConfirmation(areas, "   ")).toBe(false);
  expect(needsPrintConfirmation([{ key: "back", gamertag: false, number: true }], "Loewe Eins")).toBe(false);
  expect(needsPrintConfirmation([], "Loewe Eins")).toBe(false);
});

test("Die Bestätigung gilt nur für genau dieses Druckbild", () => {
  const areas = [{ key: "front" }];
  const key = printConfirmationKey(areas, "Black", "Loewe Eins");
  expect(printConfirmationKey(areas, "Black", " Loewe Eins ")).toBe(key);
  expect(printConfirmationKey(areas, "White", "Loewe Eins")).not.toBe(key);
  expect(printConfirmationKey(areas, "Black", "Loewe Zwei")).not.toBe(key);
});

test("Fehler einer Bild-Antwort: der Satz des Servers, sonst ein fester", async () => {
  const blob = (text) => ({ text: async () => text });
  expect(await blobErrorText({ response: { status: 400, data: blob('{"detail":"Der Name ist zu breit."}') } }, "x")).toBe("Der Name ist zu breit.");
  expect(await blobErrorText({ response: { status: 502, data: blob("<html>") } }, "Gerade keine Vorschau.")).toBe("Gerade keine Vorschau.");
  expect(await blobErrorText({ response: { status: 429, data: blob("") } }, "x")).toContain("kurz warten");
  expect(await blobErrorText(new Error("Netz"), "Gerade keine Vorschau.")).toBe("Gerade keine Vorschau.");
});

test("lange Wörter im Titel erkennt der Shop (#3100)", () => {
  expect(hasLongWord("Vereinsmitgliedershirt")).toBe(true);
  expect(hasLongWord("Löwen-Shirt Schwarz")).toBe(false);
  expect(hasLongWord("")).toBe(false);
});

const LIST = [
  { slug: "a", title: "Vereinsshirt", members_only: true, category: { key: "shirts", label: "Shirts" }, price_from_cents: 2490 },
  { slug: "b", title: "Hoodie", members_only: false, category: { key: "hoodies", label: "Hoodies" }, price_from_cents: 4990 },
  { slug: "c", title: "Kappe", members_only: false, category: { key: "accessoires", label: "Accessoires" }, price_from_cents: null },
  { slug: "d", title: "Basic Shirt", members_only: false, category: { key: "shirts", label: "Shirts" }, price_from_cents: 1990 },
];

test("Filter-Chips nur aus echten Produkten (#3100)", () => {
  expect(filterChips(LIST).map((chip) => chip.label)).toEqual(["Alle", "Shirts", "Hoodies", "Accessoires", "Nur Mitglieder"]);
  expect(filterChips([LIST[1]])).toEqual([]);
  expect(filterChips([LIST[1], { ...LIST[1], slug: "x" }])).toEqual([]);
  expect(filterProducts(LIST, "shirts").map((row) => row.slug)).toEqual(["a", "d"]);
  expect(filterProducts(LIST, "members").map((row) => row.slug)).toEqual(["a"]);
  expect(filterProducts(LIST, "all")).toHaveLength(4);
});

test("Sortieren: Beliebt lässt die Reihenfolge, ohne Preis ganz hinten", () => {
  expect(sortProducts(LIST, "popular").map((row) => row.slug)).toEqual(["a", "b", "c", "d"]);
  expect(sortProducts(LIST, "price-asc").map((row) => row.slug)).toEqual(["d", "a", "b", "c"]);
  expect(sortProducts(LIST, "price-desc").map((row) => row.slug)).toEqual(["b", "a", "d", "c"]);
  expect(sortProducts(LIST, "name").map((row) => row.slug)).toEqual(["d", "b", "c", "a"]);
});

test("höchstens zwei Abzeichen", () => {
  expect(badgesOf({ members_only: true, personalization: { gamertag: true, number: true } }).map((b) => b.label)).toEqual(["Nur Mitglieder", "Name + Nummer"]);
  expect(badgesOf({ personalization: { gamertag: true } }).map((b) => b.label)).toEqual(["Mit Gamertag"]);
  expect(badgesOf({})).toEqual([]);
});

test("Vorschau-Speicher: Schlüssel mit Stempel für Konto und Produktstand (#3133)", () => {
  const base = { slug: "trikot", area: "front", color: "Black", gamertag: " Testloewe ", stamp: "aaaa" };
  expect(previewCacheKey(base)).toBe(previewCacheKey({ ...base, gamertag: "Testloewe" }));
  expect(previewCacheKey(base)).not.toBe(previewCacheKey({ ...base, stamp: "bbbb" }));
  expect(previewCacheKey(base)).not.toBe(previewCacheKey({ ...base, color: "White" }));
  expect(previewCacheKey(base)).not.toBe(previewCacheKey({ ...base, area: "back" }));
  // Ohne Stempel (älterer Server) bleibt der Schlüssel gültig, aber nie gleich einem mit Stempel.
  expect(previewCacheKey({ ...base, stamp: undefined })).not.toBe(previewCacheKey(base));
});

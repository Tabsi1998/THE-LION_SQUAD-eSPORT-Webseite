import { fireEvent, render, screen } from "@testing-library/react";

// Größentabelle im Produkt-Admin (#1712): Maße in cm je angebotener Größe, Komma oder Punkt, leere Felder „nicht
// angegeben“, ganz leer entfernt die Tabelle. Den Rest prüft der Server. Erfundene Daten.

const apiMock = { patch: vi.fn(async () => ({ data: {} })) };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { default: SizeChartForm, chartOf, draftOf, parseCm } = await import("./ShopSizeChartForm");

function Reasoned({ id, label, disabled, onSubmit }) {
  return <button type="button" data-testid={`${id}-submit`} aria-disabled={disabled ? "true" : undefined} onClick={() => !disabled && onSubmit("Maße")}>{label}</button>;
}

test("cm aus dem Feld: Komma oder Punkt, leer heißt null, Unsinn NaN", () => {
  expect([parseCm("51"), parseCm("71,5"), parseCm(" 71.5 "), parseCm(""), parseCm(null)]).toEqual([51, 71.5, 71.5, null, null]);
  expect(parseCm("ca. 50")).toBeNaN();
  expect(parseCm("-3")).toBeNaN();
});

test("Entwurf: ohne Tabelle je angebotener Größe eine Zeile, mit Tabelle ihre Werte", () => {
  expect(draftOf(null, ["M", "L"])).toEqual({ measures: ["Brustweite", "Länge"], note: "", rows: [
    { size: "M", values: ["", ""] }, { size: "L", values: ["", ""] }] });
  expect(draftOf({ measures: ["Brust"], note: "liegend", rows: [{ size: "M", values: [71.5] }, { size: "L", values: [null] }] }, ["M"]))
    .toEqual({ measures: ["Brust"], note: "liegend", rows: [{ size: "M", values: ["71,5"] }, { size: "L", values: [""] }] });
});

test("Was der Server bekommt - ganz leer heißt „Tabelle entfernen“", () => {
  const draft = { measures: [" Brust "], note: " ", rows: [{ size: "M", values: ["51,5"] }, { size: "L", values: [""] }] };
  expect(chartOf(draft)).toEqual({ measures: ["Brust"], note: null, rows: [{ size: "M", values: [51.5] }, { size: "L", values: [null] }] });
  expect(chartOf({ ...draft, rows: [{ size: "M", values: [""] }] })).toBeNull();
});

test("Speichern schickt nur die Tabelle mit Grund; falsche Werte halten den Knopf an", async () => {
  const run = vi.fn(async (_key, request) => { await request(); return true; });
  const view = { product: { id: "p-1", size_chart: null, offer: { sizes: ["M", "L"] } } };
  await render(<SizeChartForm view={view} busy="" run={run} ReasonedButton={Reasoned} />);
  fireEvent.change(screen.getByTestId("shop-size-cell-M-0"), { target: { value: "ca. 50" } });
  expect(screen.getByRole("alert")).toHaveTextContent("nur Zahlen in cm");
  expect(screen.getByTestId("shop-size-chart-submit")).toHaveAttribute("aria-disabled", "true");
  fireEvent.change(screen.getByTestId("shop-size-cell-M-0"), { target: { value: "51" } });
  fireEvent.change(screen.getByTestId("shop-size-cell-M-1"), { target: { value: "71,5" } });
  fireEvent.click(screen.getByTestId("shop-size-chart-submit"));
  expect(apiMock.patch).toHaveBeenCalledWith("/admin/shop/products/p-1", { reason: "Maße", size_chart: {
    measures: ["Brustweite", "Länge"], note: null, rows: [{ size: "M", values: [51, 71.5] }, { size: "L", values: [null, null] }] } });
});

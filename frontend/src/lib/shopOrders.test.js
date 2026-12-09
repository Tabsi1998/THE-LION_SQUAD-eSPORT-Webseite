import { exportFilename, filtersFromSearch, firstQuick, openTasks, orderParams, periodBackwards } from "./shopOrders";

// Bestellübersicht (#1723): Filter, Dateiname und Aufgaben der Startseite.

test("nur gesetzte Filter gehen an den Server", () => {
  expect(orderParams({ quick: "release", status: "", from: " ", product: "p1", fremd: "x" })).toEqual({ quick: "release", product: "p1" });
  expect(orderParams()).toEqual({});
});

test("Filter aus der Adresse, unbekannte fallen weg", () => {
  const filters = filtersFromSearch("?quick=held&fremd=1");
  expect(filters.quick).toBe("held");
  expect(filters.status).toBe("");
  expect("fremd" in filters).toBe(false);
});

test("Zeitraum rückwärts und Dateiname", () => {
  expect(periodBackwards({ from: "2026-05-02", to: "2026-05-01" })).toBe(true);
  expect(periodBackwards({ from: "2026-05-01" })).toBe(false);
  expect(exportFilename("2026-12-09")).toBe("shop-bestellungen-2026-12-09.csv");
  expect(exportFilename("2026-12-09", { from: "2026-01-01", to: "2026-01-31" })).toBe("shop-bestellungen-2026-01-01-bis-2026-01-31.csv");
});

test("Aufgaben zählen, die dringendste zuerst", () => {
  expect(openTasks(null)).toBe(0);
  expect(openTasks({ release: 2, failed: 1, review: 0, held: 1 })).toBe(4);
  expect(firstQuick({ release: 2, failed: 0, review: 1, held: 0 })).toBe("review");
  expect(firstQuick({ release: 0 })).toBe("");
});

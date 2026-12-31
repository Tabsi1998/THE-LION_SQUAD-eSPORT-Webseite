import { deltaText, formatEuro, formatHours, trendPath, trendPoints } from "./boardDashboard";

// Vorstands-Dashboard (#1694): Beträge, Stunden, Vorjahr und Kurvenpunkte.

test("Euro wie im PDF, mit echtem Minus und auf Wunsch mit Plus", () => {
  expect(formatEuro(125025)).toBe("1.250,25 €");
  expect(formatEuro(-5)).toBe("−0,05 €");
  expect(formatEuro(95000, { sign: true })).toBe("+950,00 €");
  expect(formatEuro(0, { sign: true })).toBe("0,00 €");
  expect(formatEuro(null)).toBe("–");
});

test("Stunden ganz oder mit einer Stelle", () => {
  expect(formatHours(4)).toBe("4");
  expect(formatHours(2.5)).toBe("2,5");
  expect(formatHours(1234)).toBe("1.234");
  expect(formatHours(2.96)).toBe("3");
  expect(formatHours(1234.5)).toBe("1.234,5");
});

test("Vorjahr: nur eine echte Änderung", () => {
  const trend = [{ total: 5, hours: 1 }, { total: 8, hours: 1 }];
  expect(deltaText(trend, "total")).toBe("+3 zum Vorjahr");
  expect(deltaText(trend, "hours")).toBe("");
  expect(deltaText([{ total: 9 }, { total: 4 }], "total")).toBe("−5 zum Vorjahr");
  expect(deltaText([{ total: 1 }], "total")).toBe("");
});

test("Kurve: ab null, gleichmäßig über die Jahre, ein Jahr mittig", () => {
  const points = trendPoints([0, 5, 10], { width: 100, height: 50, pad: 5 });
  expect(points.map((p) => p.x)).toEqual([5, 50, 95]);
  expect(points.map((p) => p.y)).toEqual([45, 25, 5]);
  expect(trendPath(points)).toBe("M5.0 45.0 L50.0 25.0 L95.0 5.0");
  expect(trendPoints([3], { width: 100 })[0].x).toBe(50);
  expect(trendPoints([0, 0], { height: 50, pad: 5 }).map((p) => p.y)).toEqual([45, 45]);
  expect(trendPoints([])).toEqual([]);
});

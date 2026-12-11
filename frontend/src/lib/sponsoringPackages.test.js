import { PACKAGE_TIERS, packageBenefits } from "./sponsoringPackages";

// Sponsoring-Pakete 2026 (#2930): Platin dabei, jede Stufe beinhaltet die Leistungen der Stufen darunter, alles passt in die
// Grenzen der Verwaltung (Leistung 120, Bereich 40 Zeichen, höchstens 40 Leistungen - backend/routes/sponsoring_routes.py).

test("vier Stufen mit Platin, jede Stufe hat alle Leistungen der Stufe darunter", () => {
  expect(PACKAGE_TIERS).toEqual(["platinum", "gold", "silver", "bronze"]);
  const rows = packageBenefits();
  const of = (tier) => rows.filter((row) => row.tiers.includes(tier)).map((row) => row.label);
  expect(of("bronze")).toHaveLength(5);
  expect(of("silver")).toHaveLength(10);
  expect(of("gold")).toHaveLength(19);
  expect(of("platinum")).toHaveLength(27);
  for (const [lower, higher] of [["bronze", "silver"], ["silver", "gold"], ["gold", "platinum"]]) {
    expect(of(higher)).toEqual(expect.arrayContaining(of(lower)));
  }
  expect(of("platinum")).toContain("Prominenteste Logo-Platzierung");
  expect(of("gold")).not.toContain("Prominenteste Logo-Platzierung");
});

test("passt in die Grenzen der Verwaltung, ohne Doppel, und jede Kopie ist frisch", () => {
  const rows = packageBenefits();
  expect(rows.length).toBeLessThanOrEqual(40);
  expect(new Set(rows.map((row) => row.label)).size).toBe(rows.length);
  for (const row of rows) {
    expect(row.label.length).toBeLessThanOrEqual(120);
    expect(row.group.length).toBeGreaterThan(0);
    expect(row.group.length).toBeLessThanOrEqual(40);
    expect(row.tiers.every((tier) => PACKAGE_TIERS.includes(tier))).toBe(true);
  }
  rows[0].tiers.push("main");
  expect(packageBenefits()[0].tiers).not.toContain("main");
});

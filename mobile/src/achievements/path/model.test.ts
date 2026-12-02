import { fullDay, pathHistory, pathState, showsAllDone, stepFraction, stepStart, tierTone } from "./model";

// Der Pfad (#2742) rechnet wie im Web (#2739): Füllung der Linie ab der letzten erreichten Stufe, die nächste offene,
// die vorgewählte Stufe, „Alle N Stufen geschafft“ nur bei wirklich allen und der Tag mit Jahr.

const tiers = [
  { code: "a", name: "A", earned: true, earned_at: "2026-09-20T10:00:00Z", target: 10, current: 10, material: "wood" },
  { code: "b", name: "B", earned: true, earned_at: "2026-10-31T10:00:00Z", target: 25, current: 25, material: "iron" },
  { code: "c", name: "C", earned: false, target: 75, current: 50, material: "bronze" },
  { code: "d", name: "D", earned: false, target: 150, current: 50, material: "silver" },
];

test("Stand des Pfads: letzte erreichte, nächste offene, Füllung und Vorauswahl", () => {
  const state = pathState(tiers);
  expect(state.last).toBe(1);
  expect(state.nextIndex).toBe(2);
  expect(state.next?.code).toBe("c");
  // Von 25 bis 75 sind 25 geschafft: halb.
  expect(state.frac).toBeCloseTo(0.5);
  expect(state.fill).toBeCloseTo((1 + 0.5) / 3);
  expect(state.selected).toBe(1);
  expect(pathState([{ code: "x", name: "X", earned: false, target: 5, current: 1 }])).toMatchObject({ last: -1, fill: 0, selected: 0 });
});

test("der Balken zählt ab der Schwelle der letzten Stufe - Stufen mit eigenem Zähler ab null", () => {
  expect(stepStart(tiers[1], tiers[2])).toBe(25);
  expect(stepStart(null, tiers[2])).toBe(0);
  expect(stepStart({ code: "p", name: "P", target: 10 }, { code: "q", name: "Q", target: 30, current: 4 })).toBe(0);
  expect(stepFraction(tiers[1], { ...tiers[2], manual_only: true })).toBe(0);
});

test("„Alle Stufen geschafft“ nur, wenn alle da sind; Verlauf mit dem Neuesten oben; Farben je Material", () => {
  const all = tiers.map((tier) => ({ ...tier, earned: true, earned_at: tier.earned_at || "2026-11-01T10:00:00Z" }));
  expect(showsAllDone({ tiers: all }, all)).toBe(true);
  expect(showsAllDone({ tiers: all, hidden: true }, all)).toBe(false);
  expect(showsAllDone({ tiers: all.slice(0, 2), all_tiers: all }, all.slice(0, 2))).toBe(false);
  expect(pathHistory(tiers).map((tier) => tier.code)).toEqual(["b", "a"]);
  expect(tierTone({ code: "p", name: "P", material: "platinum" })).toBe("#23AAE1");
  expect(tierTone({ code: "w", name: "W", level: 3 })).toBe("#E3B23C");
});

test("der Tag mit Jahr wie im Web: „Sa 31. Oktober 2026“, Jänner österreichisch", () => {
  expect(fullDay("2026-10-31T10:00:00Z")).toBe("Sa 31. Oktober 2026");
  expect(fullDay("2027-01-04T10:00:00Z")).toBe("Mo 4. Jänner 2027");
  expect(fullDay(null)).toBe("");
});

import { clickRate, daysBefore, formatCount, formatPercent, formatPosition, presetRange, sourceState } from "@/lib/clubStats";

test("Zeiträume enden heute und zählen Kalendertage, auch über die Zeitumstellung", () => {
  expect(presetRange("7", "2026-12-15")).toEqual({ von: "2026-12-09", bis: "2026-12-15" });
  expect(presetRange("30", "2026-12-15")).toEqual({ von: "2026-11-16", bis: "2026-12-15" });
  expect(presetRange("year", "2026-12-15")).toEqual({ von: "2026-01-01", bis: "2026-12-15" });
  expect(presetRange("unbekannt", "2026-12-15")).toEqual({ von: "2026-11-16", bis: "2026-12-15" });
  expect(daysBefore("2026-03-30", 1)).toBe("2026-03-29");
  expect(daysBefore("2026-10-26", 1)).toBe("2026-10-25");
});

test("Zahlen, Prozent und Position deutsch geschrieben, fehlende Werte als Strich", () => {
  // de-AT trennt Tausender mit einem schmalen Leerzeichen, wie überall auf der Website.
  expect(formatCount(12345).replace(/\s/g, " ")).toBe("12 345");
  expect(formatCount(null)).toBe("–");
  expect(formatPercent(0.99512, 2)).toBe("99,51 %");
  expect(formatPercent(null)).toBe("–");
  expect(formatPosition(10)).toBe("10,0");
  expect(clickRate(4, 0)).toBeNull();
  expect(clickRate(1, 4)).toBe(0.25);
});

test("eine Quelle ohne Stand gilt als nicht eingerichtet", () => {
  expect(sourceState(undefined)).toEqual({ label: "Nicht eingerichtet", tone: "quiet" });
  expect(sourceState({ state: "error" }).label).toBe("Fehler");
  expect(sourceState({ state: "ok" }).label).toBe("Verbunden");
});

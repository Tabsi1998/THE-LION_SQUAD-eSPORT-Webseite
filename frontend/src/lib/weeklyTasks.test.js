import { RING_LENGTH, progressLabel, ringSegments, summaryLine, weekRange } from "./weeklyTasks";

test("ein Bogen je Schritt, erreichte Bögen gefüllt, nie mehr als das Ziel", () => {
  const segments = ringSegments(2, 3);
  expect(segments).toHaveLength(3);
  expect(segments.map((s) => s.filled)).toEqual([true, true, false]);
  expect(ringSegments(9, 3).every((s) => s.filled)).toBe(true);
  expect(ringSegments(-1, 3).some((s) => s.filled)).toBe(false);
});

test("ein Ziel von eins ist ein ganzer Ring ohne Lücke, oben beginnend", () => {
  const [only] = ringSegments(1, 1);
  expect(only.rotate).toBe(-90);
  expect(only.dash).toBe(`${RING_LENGTH.toFixed(2)} 0.00`);
  expect(only.filled).toBe(true);
});

test("Texte: Fortschritt, Woche und Zusammenfassung", () => {
  expect(progressLabel({ progress: 1, target: 3 })).toBe("1 von 3");
  expect(progressLabel({ progress: 7, target: 3 })).toBe("3 von 3");
  expect(weekRange("2026-12-21", "2026-12-27")).toBe("21.–27.12.");
  expect(weekRange("2026-12-28", "2027-01-03")).toBe("28.12.–3.1.");
  expect(summaryLine({ tasks: [] })).toBe("Diese Woche gibt es keine Aufgaben.");
  expect(summaryLine({ tasks: [{ done: false }, { done: true }, { done: false }] })).toBe("1 von 3 geschafft.");
  expect(summaryLine({ tasks: [{ done: true }, { done: true }] })).toBe("Alle Aufgaben dieser Woche geschafft.");
});

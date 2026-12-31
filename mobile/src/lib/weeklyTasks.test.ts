import { RING_LENGTH, justAwardedXp, progressLabel, ringSegments, summaryLine, taskXp, weekRange } from "./weeklyTasks";

// Wochen-Aufgaben (#1669): dieselbe Rechnung wie im Web (frontend/src/lib/weeklyTasks.js).

test("ein Bogen je Schritt, erreichte Bögen gefüllt, nie mehr als das Ziel", () => {
  expect(ringSegments(2, 3).map((s) => s.filled)).toEqual([true, true, false]);
  expect(ringSegments(9, 3).every((s) => s.filled)).toBe(true);
  expect(ringSegments(-1, 3).some((s) => s.filled)).toBe(false);
  const [only] = ringSegments(1, 1);
  expect(only.rotate).toBe(-90);
  expect(only.dash).toBe(`${RING_LENGTH.toFixed(2)} 0.00`);
});

test("Texte: Fortschritt, Woche und Zusammenfassung ohne Druck", () => {
  expect(progressLabel({ progress: 7, target: 3 })).toBe("3 von 3");
  expect(weekRange("2026-12-21", "2026-12-27", { now: new Date("2026-12-23T12:00:00Z") })).toBe("Mo 21. – So 27. Dezember");
  const task = { id: "a", title: "A", target: 1, progress: 0, done: false, bonus: 25, awarded: false };
  expect(summaryLine({ week: "w", starts: "", ends: "", tasks: [task, { ...task, id: "b" }] })).toBe("2 Aufgaben für Extra-XP – ganz ohne Eile.");
  expect(summaryLine({ week: "w", starts: "", ends: "", tasks: [{ ...task, done: true }] })).toBe("Alle Aufgaben dieser Woche geschafft.");
});

test("erledigt zählen die gutgeschriebenen XP mit Vereinsbonus, gefeiert wird nur das Frische", () => {
  expect(taskXp({ awarded: true, bonus: 25, awarded_xp: 30 })).toBe(30);
  expect(taskXp({ awarded: false, bonus: 25, awarded_xp: 0 })).toBe(25);
  const base = { id: "a", title: "A", target: 1, progress: 1, done: true, bonus: 25, awarded: true, awarded_xp: 30 };
  expect(justAwardedXp({ week: "w", starts: "", ends: "", tasks: [base, { ...base, id: "b", just_awarded: true }] })).toBe(30);
});

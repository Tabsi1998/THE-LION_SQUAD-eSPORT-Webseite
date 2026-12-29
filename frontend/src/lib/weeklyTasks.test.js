import { RING_LENGTH, justAwardedXp, progressLabel, rankCount, ringSegments, summaryLine, taskXp, weekRange } from "./weeklyTasks";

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
  const now = new Date("2026-12-23T12:00:00Z");
  expect(weekRange("2026-12-21", "2026-12-27", { now })).toBe("Mo 21. – So 27. Dezember");
  expect(weekRange("2026-12-28", "2027-01-03", { now })).toBe("Mo 28. Dezember 2026 – So 3. Jänner 2027");
  expect(weekRange("", "2026-12-27", { now })).toBe("");
  expect(summaryLine({ tasks: [] })).toBe("Diese Woche gibt es keine Aufgaben.");
  expect(summaryLine({ tasks: [{ done: false }, { done: true }, { done: false }] })).toBe("1 von 3 geschafft.");
  expect(summaryLine({ tasks: [{ done: true }, { done: true }] })).toBe("Alle Aufgaben dieser Woche geschafft.");
});

test("nur frisch gutgeschriebene Aufgaben zählen als Abschluss", () => {
  expect(justAwardedXp({ tasks: [{ just_awarded: true, awarded_xp: 80 }, { awarded: true, awarded_xp: 120 }] })).toBe(80);
  expect(justAwardedXp({ tasks: [{ awarded: true, awarded_xp: 120 }] })).toBe(0);
  expect(justAwardedXp(null)).toBe(0);
});

test("der Rang zählt von der alten zur neuen XP-Zahl, nie rückwärts", () => {
  expect(rankCount(400, 480, 1)).toEqual({ from: 400, key: "1" });
  expect(rankCount(950, 30, 2)).toBeNull();
  expect(rankCount(undefined, 30, 3)).toBeNull();
});

test("erledigt zählt die gutgeschriebenen XP (mit Vereinsbonus), offen der versprochene Betrag", () => {
  expect(taskXp({ awarded: true, bonus: 25, awarded_xp: 30 })).toBe(30);
  expect(taskXp({ awarded: false, bonus: 25, awarded_xp: 0 })).toBe(25);
  expect(taskXp({ awarded: true, bonus: 25 })).toBe(25);
});

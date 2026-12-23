import { AUDIENCE_KINDS, chosenOf, hasLivePoll, pollChip, pollDeadlineText, pollHiddenText, pollReminderText, pollRuleText, reminderChoices, reminderLabel, toggleChoice } from "./eventPolls";

// Abstimmung im Event (#2612): Wörter und Regeln der Karte auf der Event-Seite - Frist in Wiener Zeit, Schild je Stand.

const NOW = new Date("2026-12-20T10:00:00Z");
const OPEN = { status: "open", max_choices: 1, results_visibility: "live", closes_at: "2026-12-23T17:00:00+00:00", rights: [] };

test("Schild: offen, schon abgestimmt, beendet", () => {
  expect(pollChip(OPEN)).toEqual({ kind: "soon", label: "Offen" });
  expect(pollChip({ ...OPEN, rights: [{ state: "used" }] })).toEqual({ kind: "joined", label: "Abgestimmt" });
  expect(pollChip({ ...OPEN, status: "closed", rights: [{ state: "used" }] })).toEqual({ kind: "done", label: "Beendet" });
});

test("Frist in Wiener Zeit, ohne Frist offen bis zum Beenden", () => {
  expect(pollDeadlineText(OPEN, NOW)).toBe("Abstimmen bis Mi 23. Dezember · 18:00");
  expect(pollDeadlineText({ ...OPEN, closes_at: "2026-12-20T17:30:00Z" }, NOW)).toBe("Abstimmen bis heute 18:30");
  expect(pollDeadlineText({ ...OPEN, closes_at: null }, NOW)).toBe("Offen, bis die Verwaltung sie beendet");
  expect(pollDeadlineText({ ...OPEN, status: "closed" }, NOW)).toBe("Beendet seit Mi 23. Dezember · 18:00");
  expect(pollDeadlineText({ ...OPEN, status: "closed", closes_at: null, closed_at: "2026-12-19T09:00:00Z" }, NOW)).toBe("Beendet seit Sa 19. Dezember · 10:00");
});

test("Regel: eine oder mehrere Antworten, Ergebnis sofort oder nach der Frist", () => {
  expect(pollRuleText(OPEN)).toBe("Eine Antwort · Ergebnis sofort sichtbar");
  expect(pollRuleText({ ...OPEN, max_choices: 2, results_visibility: "after_close" })).toBe("Bis zu 2 Antworten · Ergebnis nach der Frist");
  expect(pollRuleText({ ...OPEN, max_choices: 3, results_visibility: "after_close", closes_at: null })).toBe("Bis zu 3 Antworten · Ergebnis nach dem Ende");
});

test("verdecktes Ergebnis sagt, wann es kommt", () => {
  expect(pollHiddenText(OPEN, NOW)).toBe("Das Ergebnis erscheint nach der Frist (Mi 23. Dezember · 18:00).");
  expect(pollHiddenText({ ...OPEN, closes_at: null }, NOW)).toBe("Das Ergebnis erscheint, sobald die Abstimmung beendet ist.");
});

test("Auswahl: eine Antwort ersetzt, mehrere schalten bis zur Grenze", () => {
  expect(toggleChoice(["a"], "b", 1)).toEqual(["b"]);
  expect(toggleChoice(["a"], "a", 1)).toEqual([]);
  expect(toggleChoice(["a"], "b", 2)).toEqual(["a", "b"]);
  expect(toggleChoice(["a", "b"], "c", 2)).toEqual(["a", "b"]);
  expect(toggleChoice(["a", "b"], "a", 2)).toEqual(["b"]);
  expect(chosenOf({ rights: [{ choices: ["b"] }] })).toEqual(["b"]);
  expect(chosenOf({ rights: [] })).toEqual([]);
});

test("Begleitpersonen (#2615): die Regel nennt sie nur, wenn sie mit abstimmen", () => {
  expect(pollRuleText({ max_choices: 1, results_visibility: "live", voters: "with_companions" }))
    .toBe("Eine Antwort · Ergebnis sofort sichtbar · Auch Begleitpersonen stimmen ab");
  expect(pollRuleText({ max_choices: 1, results_visibility: "live", voters: "registered" })).toBe("Eine Antwort · Ergebnis sofort sichtbar");
});

test("Erinnerung (#2618): Vorlauf in Worten und die Auswahl der Maske", () => {
  expect(reminderLabel(0)).toBe("Keine Erinnerung");
  expect(reminderLabel(1)).toBe("1 Stunde vorher");
  expect(reminderLabel(6)).toBe("6 Stunden vorher");
  expect(reminderLabel(24)).toBe("1 Tag vorher");
  expect(reminderLabel(48)).toBe("2 Tage vorher");
  expect(reminderChoices(24)).toEqual([0, 1, 3, 6, 12, 24, 48]);
  // Eine gespeicherte andere Zahl (etwa über die Schnittstelle) bleibt wählbar.
  expect(reminderChoices(72)).toEqual([0, 1, 3, 6, 12, 24, 48, 72]);
});

test("Erinnerung in der Verwaltung: wann, schon hinaus, abgeschaltet oder entfällt", () => {
  const base = { ...OPEN, reminder_hours: 24, reminder_at: "2026-12-22T17:00:00+00:00", reminded_at: null };
  expect(pollReminderText(base, NOW)).toBe("Erinnerung Di 22. Dezember · 18:00 an alle ohne Stimme");
  expect(pollReminderText({ ...base, reminded_at: "2026-12-22T17:02:00Z" }, NOW)).toBe("Erinnert am Di 22. Dezember · 18:02");
  expect(pollReminderText({ ...base, reminder_hours: 0, reminder_at: null }, NOW)).toBe("Keine Erinnerung vor der Frist");
  expect(pollReminderText({ ...base, reminder_at: null }, NOW)).toBe("Keine Erinnerung – die Abstimmung ist kürzer als der Vorlauf");
  expect(pollReminderText({ ...base, closes_at: null, reminder_at: null }, NOW)).toBe("");
  expect(pollReminderText({ ...base, status: "closed" }, NOW)).toBe("");
});
test("Live-Abstimmung (#1670): wartet auf die Leitung, eine Stimme je Person, Stand am TV - und lädt nach, solange sie läuft", () => {
  const live = { id: "l1", audience: "crowd_favourite", status: "waiting", rights: [] };
  expect(pollChip(live)).toEqual({ kind: "waiting", label: "Gleich offen" });
  expect(pollDeadlineText(live)).toBe("Die Leitung öffnet sie gleich – dann hier abstimmen");
  expect(pollRuleText(live)).toBe("Live-Abstimmung · Eine Stimme je Person · Stand live am TV");
  expect(hasLivePoll([live])).toBe(true);
  expect(hasLivePoll([{ ...live, status: "open" }])).toBe(true);
  expect(hasLivePoll([{ ...live, status: "closed" }, { id: "n", status: "open" }])).toBe(false);
  expect(hasLivePoll(null)).toBe(false);
  expect(AUDIENCE_KINDS.map((kind) => kind.label)).toEqual(["Spiel des Abends", "Publikumsliebling", "Beste Aktion"]);
});

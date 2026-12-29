import {
  chosenOf, hasLivePoll, normalizePollList, pollChip, pollDeadlineText, pollHiddenText, pollNeedsSignIn, pollRuleText, pollsIntro, sharePercent, toggleChoice,
  type EventPoll,
} from "./eventPolls";

// Abstimmungen am Event (#2612): dieselben Wörter wie im Web (frontend/src/lib/eventPolls.test.js).

const NOW = new Date("2026-12-01T10:00:00Z");
const base: EventPoll = { id: "p1", question: "Welche Pizza?", options: [{ code: "a", label: "Margherita" }], rights: [], status: "open" };

test("Schild: offen, abgestimmt, beendet", () => {
  expect(pollChip(base)).toEqual({ kind: "soon", label: "Offen" });
  expect(pollChip({ ...base, rights: [{ right_id: "user:u1", state: "used", choices: ["a"] }] })).toEqual({ kind: "joined", label: "Abgestimmt" });
  expect(pollChip({ ...base, status: "closed" })).toEqual({ kind: "done", label: "Beendet" });
});

test("Frist: bis …, seit …, ohne Frist bis zum Beenden - in Wiener Zeit", () => {
  expect(pollDeadlineText({ ...base, closes_at: "2026-12-05T17:00:00Z" }, NOW)).toBe("Abstimmen bis Sa 5. Dezember · 18:00");
  expect(pollDeadlineText(base, NOW)).toBe("Offen, bis die Verwaltung sie beendet");
  expect(pollDeadlineText({ ...base, status: "closed", closed_at: "2026-11-28T09:00:00Z" }, NOW)).toBe("Beendet seit Sa 28. November · 10:00");
  expect(pollDeadlineText({ ...base, status: "closed" }, NOW)).toBe("Beendet");
});

test("Regeln: eine oder mehrere Antworten, Ergebnis sofort oder später, Begleitpersonen", () => {
  expect(pollRuleText(base)).toBe("Eine Antwort · Ergebnis sofort sichtbar");
  expect(pollRuleText({ ...base, max_choices: 3, results_visibility: "after_close", closes_at: "2026-12-05T17:00:00Z" })).toBe("Bis zu 3 Antworten · Ergebnis nach der Frist");
  expect(pollRuleText({ ...base, results_visibility: "after_close" })).toBe("Eine Antwort · Ergebnis nach dem Ende");
  expect(pollRuleText({ ...base, voters: "with_companions" })).toBe("Eine Antwort · Ergebnis sofort sichtbar · Auch Begleitpersonen stimmen ab");
});

test("Ergebnis verborgen: nach der Frist oder nach dem Beenden", () => {
  expect(pollHiddenText({ ...base, closes_at: "2026-12-05T17:00:00Z" }, NOW)).toBe("Das Ergebnis erscheint nach der Frist (Sa 5. Dezember · 18:00).");
  expect(pollHiddenText(base, NOW)).toBe("Das Ergebnis erscheint, sobald die Abstimmung beendet ist.");
});

test("Wählen: eine Antwort ersetzt, mehrere bis zur Grenze, nochmal tippen wählt ab", () => {
  expect(toggleChoice([], "a", 1)).toEqual(["a"]);
  expect(toggleChoice(["a"], "b", 1)).toEqual(["b"]);
  expect(toggleChoice(["a"], "a", 1)).toEqual([]);
  expect(toggleChoice(["a"], "b", 2)).toEqual(["a", "b"]);
  expect(toggleChoice(["a", "b"], "c", 2)).toEqual(["a", "b"]);
});

test("sichere Form: ohne Kennung fällt die Abstimmung weg, Antworten ohne Code auch", () => {
  const list = normalizePollList([null, { question: "ohne id" }, { id: "p2", question: 5, options: [{ code: "" }, { code: "x", label: "X" }], rights: [{}, { right_id: "user:u1" }] }]);
  expect(list).toHaveLength(1);
  expect(list[0]).toMatchObject({ id: "p2", question: "", options: [{ code: "x", label: "X" }], rights: [{ right_id: "user:u1" }] });
  expect(normalizePollList("kaputt")).toEqual([]);
});

test("eigene Stimme, Anteile und der Satz darüber", () => {
  expect(chosenOf({ ...base, rights: [{ right_id: "user:u1", choices: ["a"] }] })).toEqual(["a"]);
  expect(chosenOf(base)).toEqual([]);
  expect(sharePercent(1, 3)).toBe(33);
  expect(sharePercent(2, 0)).toBe(0);
  expect(pollsIntro([base])).toBe("Abstimmen können alle, die angemeldet sind. Deine Stimme siehst nur du – angezeigt werden nur die Zahlen.");
  expect(pollsIntro([{ ...base, voters: "with_companions" }])).toContain("auch ihre Begleitpersonen mit eigenem Konto");
});

test("Weg zur Anmeldung: ohne Konto, oder als Begleitung ohne Konto - nicht auf der Warteliste", () => {
  expect(pollNeedsSignIn({ ...base, reason: "login" }, false)).toBe(true);
  expect(pollNeedsSignIn({ ...base, reason: "companion_needs_account" }, false)).toBe(true);
  expect(pollNeedsSignIn({ ...base, reason: "companion_needs_account" }, true)).toBe(false);
  expect(pollNeedsSignIn({ ...base, reason: "waitlist" }, true)).toBe(false);
});

test("Live-Abstimmung (#1670): wartet auf die Leitung, eine Stimme je Person - dieselben Wörter wie im Web", () => {
  const live = { id: "l1", question: "Publikumsliebling", options: [], rights: [], audience: "crowd_favourite", status: "waiting" };
  expect(pollChip(live)).toEqual({ kind: "waiting", label: "Gleich offen" });
  expect(pollDeadlineText(live)).toBe("Die Leitung öffnet sie gleich – dann hier abstimmen");
  expect(pollRuleText(live)).toBe("Live-Abstimmung · Eine Stimme je Person · Stand live am TV");
  expect(pollRuleText({ ...live, audience: null, max_choices: 1 })).toBe("Eine Antwort · Ergebnis sofort sichtbar");
});

test("Live-Abstimmung (#1670): nachladen, solange sie wartet oder läuft - nicht danach und nicht bei normalen", () => {
  expect(hasLivePoll([{ ...base, audience: "game_of_night", status: "waiting" }])).toBe(true);
  expect(hasLivePoll([{ ...base, audience: "game_of_night", status: "open" }])).toBe(true);
  expect(hasLivePoll([{ ...base, audience: "game_of_night", status: "closed" }])).toBe(false);
  expect(hasLivePoll([base, null])).toBe(false);
  expect(hasLivePoll(undefined)).toBe(false);
});

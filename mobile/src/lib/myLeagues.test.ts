import { nextMatchLine, normalizeMyLeagues, openTaskCount, rankShift, taskDetail, taskLabel } from "./myLeagues";

// Meine Ligen (#1643): Texte der Aufgaben, „Mein nächstes Spiel“ und die Richtung eines Platzwechsels.

test("ältere oder kaputte Antworten werden eine leere Übersicht", () => {
  expect(normalizeMyLeagues(null)).toEqual({ leagues: [], next_match: null });
  expect(normalizeMyLeagues({ leagues: "x" })).toEqual({ leagues: [], next_match: null });
  const data = normalizeMyLeagues({ leagues: [{ registration_id: "r1" }, null, { squad_name: "ohne Kennung" }] });
  expect(data.leagues).toEqual([{ registration_id: "r1", tasks: [] }]);
});

test("Aufgaben in Worten wie auf der Startseite", () => {
  expect(taskLabel({ kind: "veto" })).toBe("Map-Veto: ihr seid am Zug");
  expect(taskLabel({ kind: "checkin" })).toBe("Ready-Check: jetzt einchecken");
  expect(taskLabel({ kind: "schedule" })).toBe("Terminvorschlag beantworten");
  expect(taskLabel({ kind: "report" })).toBe("Ergebnis melden");
  expect(taskLabel({ kind: "lineup", series: true })).toBe("Teilnehmerliste nachtragen");
  expect(taskLabel({ kind: "neu" })).toBe("Offene Aufgabe");
});

// Die Uhr steht fest, im selben Jahr wie die Termine - sonst käme ab Neujahr das Jahr dazu.
beforeEach(() => jest.useFakeTimers({ now: new Date("2026-11-20T10:00:00Z") }));
afterEach(() => jest.useRealTimers());

test("Gegner und Wiener Zeit an der Aufgabe, in der einen Schreibweise der App", () => {
  // 19:00 UTC im November ist 20:00 in Wien.
  expect(taskDetail({ kind: "schedule", opponent: "Probe B", at: "2026-11-25T19:00:00Z" })).toBe("gegen Probe B · Vorschlag Mi 25. November · 20:00");
  expect(taskDetail({ kind: "checkin", at: "2026-11-21T19:00:00Z" })).toBe("bis morgen 20:00");
  expect(taskDetail({ kind: "report" })).toBe("");
});

test("offene Aufgaben über alle Ligen und die Zeile „Mein nächstes Spiel“", () => {
  expect(openTaskCount([{ registration_id: "a", tasks: [{ kind: "veto" }, { kind: "report" }] }, { registration_id: "b" }])).toBe(2);
  expect(nextMatchLine({ squad_name: "Kader 1b", opponent: "Probe B", scheduled_at: "2026-11-25T19:00:00Z" }))
    .toBe("Kader 1b · gegen Probe B · Mi 25. November · 20:00");
  expect(nextMatchLine(null)).toBe("");
});

test("Platzwechsel: besser nach oben, schlechter nach unten", () => {
  expect(rankShift(4, 2)).toBe(-1);
  expect(rankShift(2, 4)).toBe(1);
  expect(rankShift(2, 2)).toBe(0);
  expect(rankShift(null, 2)).toBe(0);
});

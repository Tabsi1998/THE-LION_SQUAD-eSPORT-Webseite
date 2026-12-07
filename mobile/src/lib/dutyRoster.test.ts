import fs from "fs";
import path from "path";
import { rosterLine, rosterRows, rosterTarget } from "./dutyRoster";
import { areaColor, dayLabel, durationText, eventRange, myDays, phoneHref, rangeText, standText } from "./dutyRoster";

// „Mein Dienst“ (#2635 Stufe 3): dieselbe Rechnung und dieselben Wörter wie im Web (EventDutyPage, lib/dutyRoster.js) - Wiener Zeit.

const DAY = "2026-12-12";

test("Pausen gehören zum Dienst, in dem sie liegen; eine Pause ohne Dienst steht für sich", () => {
  const days = myDays([
    { id: "s-1", kind: "duty", area_id: "a-1", event_day: DAY, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", minutes: 240 },
    { id: "p-1", kind: "break", area_id: "a-1", event_day: DAY, start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T13:30:00Z", minutes: 30 },
    { id: "p-2", kind: "break", area_id: "a-1", event_day: DAY, start_at: "2026-12-12T17:00:00Z", end_at: "2026-12-12T17:30:00Z", minutes: 30 },
    { id: "s-2", kind: "duty", area_id: "a-2", event_day: "2026-12-13", start_at: "2026-12-13T09:00:00Z", end_at: "2026-12-13T12:00:00Z", minutes: 180 },
  ]);
  expect(days.map((day) => day.date)).toEqual([DAY, "2026-12-13"]);
  expect(days[0].blocks.map((block) => [block.id, block.breaks.map((pause) => pause.id)])).toEqual([["s-1", ["p-1"]], ["p-2", []]]);
  expect(myDays(null)).toEqual([]);
});

test("Zeiten in Wien: „12:00–16:00“, über Mitternacht mit dem Tag am Ende, Dauer in Worten", () => {
  expect(rangeText("2026-12-12T11:00:00Z", "2026-12-12T15:00:00Z")).toBe("12:00–16:00");
  expect(rangeText("2026-12-12T21:00:00Z", "2026-12-13T01:00:00Z")).toBe("22:00–02:00 (So)");
  // Bis Mitternacht: kein Tag dahinter.
  expect(rangeText("2026-12-12T19:00:00Z", "2026-12-12T23:00:00Z")).toBe("20:00–00:00");
  // Sommerzeit: zwei Stunden vor UTC.
  expect(rangeText("2026-07-04T08:00:00Z", "2026-07-04T12:30:00Z")).toBe("10:00–14:30");
  expect(durationText(240)).toBe("4 Std.");
  expect(durationText(270)).toBe("4 Std. 30 Min.");
  expect(durationText(30)).toBe("30 Min.");
});

// Review: Dauer wie im Web (formatDuration) - ohne Dauer „0 Sek.“, ab einem Tag mit Tagen. Die gemeinsamen Fälle aus
// docs/duration-cases.json, soweit sie ganze Minuten sind (der Dienstplan rechnet in Minuten).
test("Dauer nach den gemeinsamen Fällen von Web und App", () => {
  const { cases } = JSON.parse(fs.readFileSync(path.resolve(__dirname, "../../../docs/duration-cases.json"), "utf8")) as {
    cases: Array<{ ms: number; round?: string; expected: string; note: string }>;
  };
  const whole = cases.filter((item) => !item.round && item.ms >= 0 && item.ms % 60000 === 0);
  expect(whole.length).toBeGreaterThanOrEqual(8);
  for (const item of whole) expect([item.note, durationText(item.ms / 60000)]).toEqual([item.note, item.expected]);
  expect(durationText(0)).toBe("0 Sek.");
  expect(durationText(null)).toBe("0 Sek.");
  expect(durationText(1500)).toBe("1 Tag 1 Std.");
  expect(durationText(2880)).toBe("2 Tage");
});

test("Tag, Stand und Zeitraum ohne „heute“ - wie im Web", () => {
  // Feste Uhr im Jahr des Plans: Ein Datum aus einem anderen Jahr bekäme die Jahreszahl dazu (Zeitreise-Probe, #2672).
  jest.useFakeTimers({ now: new Date("2026-12-01T10:00:00Z") });
  try {
    daysWithoutToday();
  } finally {
    jest.useRealTimers();
  }
});

function daysWithoutToday() {
  expect(dayLabel(DAY)).toBe("Sa 12. Dezember");
  expect(dayLabel("")).toBe("");
  expect(standText("2026-11-27T18:00:00Z")).toBe("Stand vom Fr 27. November · 19:00");
  expect(standText(null)).toBe("");
  // Nur die Event-Tage - Aufbau und Abbau zählen nicht zum Zeitraum oben.
  expect(eventRange([
    { date: "2026-12-11", kind: "setup", title: "Aufbau", start_at: "2026-12-11T14:00:00Z", end_at: "2026-12-11T20:00:00Z" },
    { date: DAY, kind: "event", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z" },
    { date: "2026-12-13", kind: "event", start_at: "2026-12-13T09:00:00Z", end_at: "2026-12-13T18:00:00Z" },
  ])).toBe("Sa 12. – So 13. Dezember");
  expect(eventRange([])).toBe("");
}

test("Übersicht „Mein Dienst“: Zeilen aus /users/me/duty, Satz wie im Web, Ziel mit Slug oder Kennung", () => {
  const now = new Date("2026-12-12T08:00:00Z");
  const rows = rosterRows({ rosters: [
    { id: "e-1", title: "Winterfest", slug: "winterfest", starts_at: "2026-12-12T11:00:00Z", blocks: 2, parent: "Messe" },
    { id: "e-2", title: "", slug: null, starts_at: null, blocks: 1 },
    { title: "ohne Kennung" },
    null,
  ] });
  expect(rows.map((row) => [row.id, row.title])).toEqual([["e-1", "Winterfest"], ["e-2", "Event"]]);
  expect(rosterLine(rows[0], now)).toBe("Nächster Dienst heute 12:00 · 2 Dienste · gehört zu Messe");
  expect(rosterLine(rows[1], now)).toBe("Ohne Uhrzeit · 1 Dienst");
  expect(rosterTarget(rows[0])).toBe("winterfest");
  expect(rosterTarget(rows[1])).toBe("e-2");
  // Älterer Server ohne `rosters` oder eine kaputte Antwort: keine Zeilen.
  expect(rosterRows({ assignments: [] })).toEqual([]);
  expect(rosterRows(null)).toEqual([]);
});

test("Bereichsfarbe gespeichert oder nach Reihenfolge; Telefon nur mit Ziffern und Plus", () => {
  expect(areaColor({ color: "#123456" }, 3)).toBe("#123456");
  expect(areaColor({ color: null }, 0)).toBe("#4FD1C5");
  expect(areaColor(null, 9)).toBe("#B794F4");
  expect(phoneHref("+43 660 / 123-4567")).toBe("tel:+436601234567");
});

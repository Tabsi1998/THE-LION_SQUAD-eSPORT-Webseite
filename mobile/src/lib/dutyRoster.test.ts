import fs from "fs";
import path from "path";
import { rosterLine, rosterRows, rosterTarget } from "./dutyRoster";
import { areaColor, dayLabel, durationText, eventRange, myDays, phoneHref, rangeText, standText } from "./dutyRoster";
import { requestFor, requestKindsFor, requestable, requestPaths, requestPayload, swapOptions } from "./dutyRoster";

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

// ---------------------------------------------------------------- Änderungswünsche (#2635 Stufe 3)

describe("Änderungswünsche", () => {
  const block = { id: "s-1", kind: "duty", event_day: "2026-12-12", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z" };
  const form = { kind: "time" as const, event_day: "2026-12-12", start: "12:00", end: "16:00", area_id: "", swap_shift_id: "", reason: "" };

  test("zu einer Pause nur andere Zeit und Sonstiges", () => {
    expect(requestKindsFor({ kind: "break" }).map((row) => row.key)).toEqual(["time", "other"]);
    expect(requestKindsFor({ kind: "duty" }).map((row) => row.key)).toEqual(["time", "area", "swap", "cannot", "other"]);
  });

  test("nur vor dem Ende und nie bei einer Absage", () => {
    const now = Date.parse("2026-12-12T14:00:00Z");
    expect(requestable(block, { now })).toBe(true);
    expect(requestable(block, { now, cancelled: true })).toBe(false);
    expect(requestable(block, { now: Date.parse("2026-12-12T15:00:00Z") })).toBe(false);
    expect(requestable({ end_at: "kaputt" }, { now })).toBe(false);
  });

  test("der offene Wunsch zählt vor dem zuletzt entschiedenen", () => {
    const rows = [
      { id: "r-2", shift_id: "s-1", kind: "time", status: "rejected" },
      { id: "r-3", shift_id: "s-1", kind: "time", status: "open", open: true },
    ];
    expect(requestFor("s-1", rows)?.id).toBe("r-3");
    expect(requestFor("s-1", rows.slice(0, 1))?.id).toBe("r-2");
    expect(requestFor("s-9", rows)).toBeNull();
  });

  test("Tausch: nur fremde, noch nicht vorbei, keine Pausen - nach Beginn", () => {
    const plan = [{ date: "2026-12-12", areas: [{ area_id: "a-1", blocks: [
      { id: "x", kind: "duty", start_at: "2026-12-12T15:00:00Z", end_at: "2026-12-12T17:00:00Z", name: "Ben" },
      { id: "mine", kind: "duty", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", name: "Anna", me: true },
      { id: "pause", kind: "break", start_at: "2026-12-12T12:00:00Z", end_at: "2026-12-12T12:30:00Z", name: "Ben" },
      { id: "old", kind: "duty", start_at: "2026-12-12T08:00:00Z", end_at: "2026-12-12T09:00:00Z", name: "Cleo" },
      { id: "y", kind: "duty", start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T16:00:00Z", name: "Dora" },
    ] }] }];
    expect(swapOptions(plan, { now: Date.parse("2026-12-12T10:00:00Z") }).map((row) => row.id)).toEqual(["y", "x"]);
  });

  test("was an den Server geht - und was vorher fehlt", () => {
    expect(requestPayload(block, form).payload).toEqual({ shift_id: "s-1", kind: "time", reason: null, event_day: "2026-12-12", start: "12:00", end: "16:00" });
    expect(requestPayload(block, { ...form, end: "12:00" }).problem).toBe("Beginn und Ende sind gleich.");
    expect(requestPayload(block, { ...form, end: "24:00" }).problem).toBe("Das Ende fehlt oder ist keine Uhrzeit (HH:MM).");
    expect(requestPayload(block, { ...form, kind: "area" }).problem).toBe("Bitte einen Bereich wählen.");
    expect(requestPayload(block, { ...form, kind: "area", area_id: "a-2" }).payload).toEqual({ shift_id: "s-1", kind: "area", reason: null, area_id: "a-2" });
    expect(requestPayload(block, { ...form, kind: "other", reason: "   " }).problem).toBe("Bitte schreib kurz dazu, worum es geht.");
    expect(requestPayload({ ...block, kind: "break" }, { ...form, kind: "swap" }).problem).toBe("Bitte wählen, was du dir wünschst.");
  });

  test("die Wege am Server", () => {
    expect(requestPaths.withdraw("r 1")).toBe("wuensche/r%201/zurueckziehen");
    expect(requestPaths.answer("r-1")).toBe("wuensche/r-1/antwort");
  });
});

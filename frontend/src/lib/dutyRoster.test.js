import { runAtTestClock } from "@/testClock";
import { axisFor, baseDate, blockLabel, clickWindow, dayOptions, dayWindowText, isExtraDay, coverageSentence, coverageText, crossesMidnight, dayLabel, durationText, hintCounts, lanesFor, nextDay, rangeText, resolveShift, rosterState } from "./dutyRoster";

// Dienstplan (#2635): dieselbe Zeitregel wie der Server (backend/tests/test_duty_time_unit.py) - Ende vor Beginn heißt nach
// Mitternacht, Nachtdienst gehört in die Nacht des Tages, die Dauer kommt aus den Zeitpunkten, auch über die Zeitumstellung.
runAtTestClock();

const JUNE = { date: "2026-06-13", start: "10:00", end: "23:00", start_at: "2026-06-13T08:00:00Z", end_at: "2026-06-13T21:00:00Z" };
const NIGHT = { date: "2026-06-13", start: "20:00", end: "02:00", start_at: "2026-06-13T18:00:00Z", end_at: "2026-06-14T00:00:00Z" };

describe("Zeiten", () => {
  it("rechnet Tag und Uhrzeit in Wiener Zeit - Ende vor Beginn ist der nächste Tag", () => {
    expect(resolveShift(JUNE, "12:00", "16:00")).toMatchObject({ start_at: "2026-06-13T10:00:00.000Z", end_at: "2026-06-13T14:00:00.000Z", minutes: 240, crosses: false });
    expect(resolveShift(JUNE, "22:00", "02:00")).toMatchObject({ end_at: "2026-06-14T00:00:00.000Z", minutes: 240, crosses: true, endDate: "2026-06-14" });
  });

  it("legt den Nachtdienst in die Nacht des Tages, den Aufbau am Morgen auf den Tag selbst", () => {
    expect(crossesMidnight(NIGHT)).toBe(true);
    expect(baseDate(NIGHT, "01:00")).toBe("2026-06-14");
    expect(baseDate(NIGHT, "02:00")).toBe("2026-06-14");
    expect(baseDate(NIGHT, "08:00")).toBe("2026-06-13");
    expect(resolveShift(NIGHT, "01:00", "03:00")).toMatchObject({ start_at: "2026-06-13T23:00:00.000Z", minutes: 120 });
    // Ein Tag bis genau 24:00 geht nicht über Mitternacht.
    expect(crossesMidnight({ ...NIGHT, end: "00:00", end_at: "2026-06-13T22:00:00Z" })).toBe(false);
  });

  it("die doppelte Stunde im Oktober: 22:00–06:00 dauert 9 Stunden", () => {
    const day = { date: "2026-10-24", start: "18:00", end: "23:00" };
    expect(resolveShift(day, "22:00", "06:00")).toMatchObject({ start_at: "2026-10-24T20:00:00.000Z", end_at: "2026-10-25T05:00:00.000Z", minutes: 540 });
    expect(resolveShift({ date: "2026-10-25", start: "00:00", end: "08:00" }, "02:30", "04:00").minutes).toBe(150);
  });

  it("die fehlende Stunde im März: 22:00–06:00 dauert 7 Stunden, 02:30 rückt vor", () => {
    expect(resolveShift({ date: "2026-03-28", start: "18:00", end: "23:00" }, "22:00", "06:00").minutes).toBe(420);
    const gap = { date: "2026-03-29", start: "00:00", end: "08:00" };
    expect(resolveShift(gap, "02:30", "04:00")).toMatchObject({ start_at: "2026-03-29T01:30:00.000Z", minutes: 30 });
    expect(resolveShift(gap, "02:30", "03:00").error).toMatch(/Zeitumstellung/);
  });

  it("sagt mit dem Satz des Servers, was fehlt", () => {
    expect(resolveShift(JUNE, "10:00", "10:00").error).toBe("Beginn und Ende sind gleich.");
    expect(resolveShift(JUNE, "", "10:00").error).toBe("Der Beginn fehlt oder ist keine Uhrzeit (HH:MM).");
    expect(resolveShift(null, "10:00", "12:00").error).toBe("Bitte einen Tag wählen.");
  });

  it("zählt Kalendertage, nicht 24 Stunden", () => {
    expect(nextDay("2026-10-24")).toBe("2026-10-25");
    expect(nextDay("2026-03-28")).toBe("2026-03-29");
    expect(nextDay("2026-12-31")).toBe("2027-01-01");
  });
});

describe("Texte", () => {
  it("Dauer, Tag und Zeitraum", () => {
    expect([durationText(30), durationText(240), durationText(270)]).toEqual(["30 Min.", "4 Std.", "4 Std. 30 Min."]);
    expect(dayLabel("2026-11-28")).toBe("Sa 28. November");
    expect(rangeText("2026-06-13T10:00:00Z", "2026-06-13T14:00:00Z")).toBe("12:00–16:00");
    expect(rangeText("2026-06-13T20:00:00Z", "2026-06-14T00:00:00Z")).toBe("22:00–02:00 (So)");
  });

  it("Besetzung als Zahl und als Satz für Vorlesehilfen", () => {
    const short = { start_at: "2026-06-13T08:00:00Z", end_at: "2026-06-13T10:00:00Z", count: 1, min: 2, want: 3, state: "short", staffed: true };
    expect(coverageText(short)).toBe("1 von 2");
    expect(coverageText({ ...short, count: 4, state: "over" })).toBe("4 von 3");
    expect(coverageText({ ...short, staffed: false, count: 2 })).toBe("2");
    expect(coverageSentence(short)).toBe("10:00–12:00: 1 eingeteilt, mindestens 2, Wunsch 3 – fehlt");
  });

  it("Stand des Plans und Zahl der Hinweise", () => {
    expect(rosterState({ roster: { published_version: null } }).label).toBe("Entwurf");
    expect(rosterState({ roster: { published_version: 2 }, pending: { has_changes: true } }).label).toBe("Änderungen offen");
    expect(rosterState({ roster: { published_version: 2 }, pending: { has_changes: false } }).label).toBe("Veröffentlicht");
    expect(hintCounts([{ level: "warn" }, { level: "info" }, { level: "warn" }])).toEqual({ warn: 2, info: 1, all: 3 });
  });
});

describe("Raster", () => {
  it("je Person eine Zeile mit Diensten und Pausen, nach Beginn sortiert", () => {
    const shifts = [
      { id: "b", user_id: "u2", name: "Ben", area_id: "a", event_day: "2026-06-13", kind: "duty", start_at: "2026-06-13T12:00:00Z" },
      { id: "a", user_id: "u1", name: "Anna", area_id: "a", event_day: "2026-06-13", kind: "duty", start_at: "2026-06-13T10:00:00Z" },
      { id: "p", user_id: "u1", name: "Anna", area_id: "a", event_day: "2026-06-13", kind: "break", start_at: "2026-06-13T11:00:00Z" },
      { id: "x", user_id: "u3", name: "Carl", area_id: "b", event_day: "2026-06-13", kind: "duty", start_at: "2026-06-13T10:00:00Z" },
    ];
    const lanes = lanesFor("a", "2026-06-13", shifts);
    expect(lanes.map((lane) => [lane.name, lane.duties.map((s) => s.id), lane.breaks.map((s) => s.id)])).toEqual([["Anna", ["a"], ["p"]], ["Ben", ["b"], []]]);
  });

  it("die Achse umfasst ganze Stunden um Tag und Blöcke, mindestens sechs Stunden", () => {
    const axis = axisFor(JUNE, [{ start_at: "2026-06-13T07:30:00Z", end_at: "2026-06-13T09:00:00Z" }]);
    expect(new Date(axis.start).toISOString()).toBe("2026-06-13T07:00:00.000Z");
    expect(new Date(axis.end).toISOString()).toBe("2026-06-13T21:00:00.000Z");
    expect(axisFor({ date: "2026-06-13" }, [])).toBeNull();
  });
});

describe("kurze Blöcke (Review #2635)", () => {
  const block = (minutes, kind = "duty") => ({ kind, start_at: "2026-06-13T10:00:00Z", end_at: new Date(Date.parse("2026-06-13T10:00:00Z") + minutes * 60000).toISOString() });
  // 1,6 px je Minute wie im Raster.
  const width = (minutes) => minutes * 1.6;

  it("zeigt die ganze Zeit, nur den Beginn, ein Symbol oder nichts - nie ein halbes Wort", () => {
    expect(blockLabel(block(240), width(240))).toEqual({ kind: "full", text: "12:00–16:00" });
    expect(blockLabel(block(60), width(60))).toEqual({ kind: "start", text: "12:00" });
    expect(blockLabel(block(30), width(30))).toEqual({ kind: "icon" });
    expect(blockLabel(block(10), width(10))).toEqual({ kind: "none" });
    expect(blockLabel(block(45, "break"), width(45))).toEqual({ kind: "full", text: "Pause" });
    expect(blockLabel(block(30, "break"), width(30))).toEqual({ kind: "icon" });
  });

  it("was als Text kommt, passt immer in die Breite", () => {
    for (let minutes = 5; minutes <= 600; minutes += 5) {
      const shown = blockLabel(block(minutes), width(minutes));
      if (shown.text) expect(shown.text.length * 7.8 + 14).toBeLessThanOrEqual(width(minutes));
    }
  });
});

describe("Aufbau und Abbau (Review #2635, Punkt 8)", () => {
  const setup = { date: "2026-12-11", kind: "setup", title: "Aufbau", start: null, end: null, start_at: null, end_at: null };
  it("ein Tag ohne Event-Zeiten bekommt eine Achse von 08:00 bis 20:00 und sein Wort", () => {
    const axis = axisFor(setup, []);
    expect(new Date(axis.start).toISOString()).toBe("2026-12-11T07:00:00.000Z");
    expect(axis.minutes).toBe(12 * 60);
    expect(isExtraDay(setup)).toBe(true);
    expect(dayWindowText(setup)).toBe("Aufbau-Tag, ohne Event-Zeiten");
    expect(dayWindowText({ date: "2026-12-12", start: "10:00", end: "22:00" })).toBe("Event 10:00–22:00");
    expect(dayOptions([setup])).toEqual([["2026-12-11", "Fr 11. Dezember · Aufbau"]]);
  });
});

// Review #2635, dritte Runde: Ein Klick ins Raster ergibt nur dort einen Beginn, wo die Uhrzeit genau diesen Zeitpunkt meint -
// nach Mitternacht eines Tages, der nicht über Mitternacht geht, wäre „01:00“ der frühe Morgen desselben Tages.
describe("Klickfläche im Raster", () => {
  it("endet an einem Tag ohne Nacht um Mitternacht", () => {
    const late = { start_at: "2026-06-13T20:00:00Z", end_at: "2026-06-14T01:00:00Z" };
    const axis = axisFor(JUNE, [late]);
    expect(axis.minutes).toBe(17 * 60);
    expect(clickWindow(JUNE, axis, 15)).toEqual({ from: 0, to: 14 * 60 - 15 });
  });
  it("reicht in der Nacht bis zum Tagesende", () => {
    const late = { start_at: "2026-06-13T20:00:00Z", end_at: "2026-06-14T02:00:00Z" };
    const axis = axisFor(NIGHT, [late]);
    expect(clickWindow(NIGHT, axis, 15)).toEqual({ from: 0, to: 6 * 60 });
  });
});

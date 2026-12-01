import { runAtTestClock } from "@/testClock";
import { REQUEST_KINDS, requestFor, requestKindsFor, requestable, swapOptions, templateFromArea, templateStaffing } from "./dutyRoster";
import { dutyGroups, dutyPrintPages, dutyRowHeight, dutyRows, listCapacity, parseParts, printParts, DUTYPLAN } from "./printView";

// Dienstplan (#2635, Stufe 2): Wünsche (welche Arten zu welchem Block, wann noch, Tausch-Ziele aus dem Plan), Vorlagen (was hinein-
// und herauskommt) und der Druck je Bereich bzw. Tag (umbrechen statt „…“, jede Gruppe auf neuen Seiten). Namen sind erfunden.
runAtTestClock();

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z", kind: "event", title: "" };
const SETUP = { date: "2026-12-11", start: null, end: null, start_at: null, end_at: null, kind: "setup", title: "Aufbau" };

describe("Wünsche", () => {
  it("zu einer Pause nur andere Zeit und Sonstiges - bei „kann nicht“ und „Sonstiges“ braucht es einen Grund", () => {
    expect(requestKindsFor({ kind: "duty" }).map((kind) => kind.key)).toEqual(["time", "area", "swap", "cannot", "other"]);
    expect(requestKindsFor({ kind: "break" }).map((kind) => kind.key)).toEqual(["time", "other"]);
    expect(REQUEST_KINDS.filter((kind) => kind.reason).map((kind) => kind.key)).toEqual(["cannot", "other"]);
  });

  it("geht nur vor dem Ende des Blocks und nicht bei einem abgesagten Event", () => {
    const block = { end_at: "2026-11-28T10:30:00Z" };
    expect(requestable(block)).toBe(true);
    expect(requestable(block, { now: Date.parse("2026-11-28T10:30:00Z") })).toBe(false);
    expect(requestable(block, { cancelled: true })).toBe(false);
    expect(requestable(null)).toBe(false);
  });

  it("zeigt den offenen Wunsch zu einem Block, sonst den letzten entschiedenen", () => {
    const rows = [{ id: "neu", shift_id: "s-1", open: false, status: "rejected" }, { id: "alt", shift_id: "s-1", open: false, status: "withdrawn" }];
    expect(requestFor("s-1", rows).id).toBe("neu");
    expect(requestFor("s-1", [...rows, { id: "offen", shift_id: "s-1", open: true }]).id).toBe("offen");
    expect(requestFor("s-2", rows)).toBeNull();
  });

  it("Tausch-Ziele: Dienste anderer aus dem ganzen Plan, ohne Pausen und Vergangenes, nach Beginn", () => {
    const plan = [{ date: DAY.date, areas: [
      { area_id: "a-1", blocks: [
        { id: "mein", kind: "duty", me: true, name: "Anna", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z" },
        { id: "pause", kind: "break", me: false, name: "Ben", start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T13:30:00Z" },
      ] },
      { area_id: "a-2", blocks: [
        { id: "spaet", kind: "duty", me: false, name: "Ben", start_at: "2026-12-12T15:00:00Z", end_at: "2026-12-12T19:00:00Z" },
        { id: "frueh", kind: "duty", me: false, name: "Carla", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T11:00:00Z" },
        { id: "vorbei", kind: "duty", me: false, name: "Dora", start_at: "2026-11-27T09:00:00Z", end_at: "2026-11-27T11:00:00Z" },
      ] },
    ] }];
    expect(swapOptions(plan).map((row) => [row.id, row.area_id, row.event_day])).toEqual([["frueh", "a-2", DAY.date], ["spaet", "a-2", DAY.date]]);
  });
});

describe("Vorlagen", () => {
  it("nimmt Name, Beschreibung, Aufgaben, Farbe und die höchste Besetzung der Zeiträume - nie Ansprechperson oder Telefon", () => {
    const template = templateFromArea({ name: " Einlass ", description: "Bänder", tasks: ["A"], color: "#4FD1C5", contact_user_id: "u-1", contact_phone: "+43",
      staffing: [{ min: 2, want: 1 }, { min: 5, want: 6 }, { min: 3, want: 9 }] });
    expect(template).toEqual({ name: "Einlass", description: "Bänder", tasks: ["A"], color: "#4FD1C5", min: 5, want: 9 });
    expect(templateFromArea({ name: "Bar", staffing: [] })).toMatchObject({ min: 0, want: 0 });
  });

  it("füllt je Event-Tag einen Zeitraum - Aufbau-Tage ohne Zeiten bleiben leer, ohne Besetzung nichts", () => {
    expect(templateStaffing({ min: 1, want: 3 }, [SETUP, DAY])).toEqual([{ event_day: DAY.date, start: "10:00", end: "22:00", min: 1, want: 3 }]);
    expect(templateStaffing({ min: 0, want: 0 }, [DAY])).toEqual([]);
    expect(templateStaffing(null, [DAY])).toEqual([]);
  });
});

const PRINT = {
  event: { id: "e-1", name: "Winterfest", slug: "winterfest", days: [SETUP, DAY] },
  areas: [
    { id: "a-1", name: "Einlass", place: "Haupteingang", location: "Halle A", contact_name: "Lena Leitung", contact_phone: "+43 660 1234567" },
    { id: "a-2", name: "Bar", place: "", location: null, contact_name: null, contact_phone: null },
  ],
  blocks: [
    { id: "s-1", area_id: "a-1", user_id: "anna", kind: "duty", name: "Anna Helferin", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z" },
    { id: "p-1", area_id: "a-1", user_id: "anna", kind: "break", name: "Anna Helferin", event_day: DAY.date, start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T13:30:00Z" },
    { id: "s-2", area_id: "a-2", user_id: "ben", kind: "duty", name: "Ben Theke", event_day: DAY.date, start_at: "2026-12-12T21:00:00Z", end_at: "2026-12-12T23:30:00Z" },
    { id: "s-3", area_id: "a-1", user_id: "carla", kind: "duty", name: "Carla Aufbau", event_day: SETUP.date, start_at: "2026-12-11T08:00:00Z", end_at: "2026-12-11T12:00:00Z" },
    { id: "p-2", area_id: "a-2", user_id: "dora", kind: "break", name: "Dora Pause", event_day: DAY.date, start_at: "2026-12-12T16:00:00Z", end_at: "2026-12-12T16:30:00Z" },
  ],
};

describe("Druck", () => {
  it("der Dienstplan ist ein Teil nur für die Leitung und nie Vorgabe", () => {
    expect(printParts("event").map((part) => part.key)).toEqual(["tagesplan"]);
    expect(printParts("event", { duty: true }).map((part) => part.key)).toEqual(["tagesplan", "dienstplan"]);
    expect(parseParts("", "event", { duty: true })).toEqual(["tagesplan"]);
    expect(parseParts("dienstplan", "event", { duty: true })).toEqual(["dienstplan"]);
    expect(parseParts("dienstplan", "event", { duty: false })).toEqual(["tagesplan"]);
  });

  it("je Bereich: Dienste mit den Pausen der Person darin, Pause ohne Dienst für sich, über Mitternacht mit +1", () => {
    expect(dutyRows(PRINT.blocks, "a-1", DAY.date).map((row) => [row.time, row.name, row.pause])).toEqual([["12:00–16:00", "Anna Helferin", "Pause 14:00–14:30"]]);
    expect(dutyRows(PRINT.blocks, "a-2", DAY.date).map((row) => [row.time, row.name, row.pause])).toEqual([
      ["17:00–17:30", "Dora Pause", "Pause"], ["22:00–00:30 (+1)", "Ben Theke", ""]]);
  });

  it("je Bereich eigene Seiten mit Ort und Ansprechperson, je Tag alle Bereiche des Tages", () => {
    const byArea = dutyGroups(PRINT);
    expect(byArea.map((group) => [group.kicker, group.sections.map((section) => section.title)])).toEqual([
      ["Dienstplan · Einlass", ["Fr 11. Dezember · Aufbau", "Sa 12. Dezember"]], ["Dienstplan · Bar", ["Sa 12. Dezember"]]]);
    expect(byArea[0].sections[0].note).toBe("Halle A · Haupteingang · Ansprechperson Lena Leitung, +43 660 1234567");
    expect(byArea[0].sections[1].note).toBe("");
    const byDay = dutyGroups(PRINT, { group: "tag" });
    expect(byDay.map((group) => [group.kicker, group.sections.map((section) => section.title)])).toEqual([
      ["Dienstplan · Fr 11. Dezember · Aufbau", ["Einlass"]], ["Dienstplan · Sa 12. Dezember", ["Einlass", "Bar"]]]);
    const pages = dutyPrintPages(PRINT);
    expect(pages.map((page) => page.kicker)).toEqual(["Dienstplan · Einlass", "Dienstplan · Bar"]);
    expect(pages.every((page) => page.kind === "dienstplan" && page.orientation === "portrait")).toBe(true);
  });

  it("lange Namen brechen um - die Zeile wird höher, und keine Seite läuft über", () => {
    const long = "Maximiliane Theresia von Hohenzollern-Sigmaringen-Wolkenstein-Trostburg";
    expect(dutyRowHeight({ time: "12:00–16:00", name: long, pause: "" })).toBeGreaterThan(dutyRowHeight({ time: "12:00–16:00", name: "Ben", pause: "" }));
    expect(dutyRowHeight({ time: "12:00–16:00", name: "Ben", pause: "" })).toBe(DUTYPLAN.minRow);
    const many = { ...PRINT, blocks: Array.from({ length: 80 }, (_, index) => ({ id: `x-${index}`, area_id: "a-1", user_id: `u-${index}`, kind: "duty",
      name: index % 3 ? `Helfer ${index}` : long, event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z" })) };
    const pages = dutyPrintPages(many);
    expect(pages.length).toBeGreaterThan(1);
    for (const page of pages) {
      const used = DUTYPLAN.tableHead + page.sections.reduce((sum, section) => sum + section.headHeight + section.rows.reduce((rows, row) => rows + row.height, 0), 0);
      expect(used).toBeLessThanOrEqual(listCapacity("portrait"));
    }
    expect(pages[1].sections[0].continued).toBe(true);
    expect(pages.flatMap((page) => page.sections.flatMap((section) => section.rows))).toHaveLength(80);
  });
});

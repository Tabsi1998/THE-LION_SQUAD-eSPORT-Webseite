import { areaShiftCells, busyAt, cellStaffing, dayOfKey, keyLabel, planMode, presentKeys, shiftStaffingRows, shiftsOfDay, splitStaffing, wishFit, wishRoundText,
  wishWord } from "./dutyShifts";
import { dutyPrintPages, dutyShiftGroups } from "./printView";
import { daysText, defaultDeadline } from "@/pages/admin/duty/roster/DutyShiftsPanel";

test("Tage einer Schicht relativ zum Event (Review #2718): nach dem heutigen Plan benannt, ein fehlender Tag als solcher", () => {
  // Feste Uhr im Planungsjahr: Ein Tag aus einem anderen Jahr bekäme die Jahreszahl dazu (Zeitreise-Probe, #2672).
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-01T10:00:00Z"));
  try {
    plannedDays();
  } finally {
    vi.useRealTimers();
  }
});

function plannedDays() {
  const days = [{ date: "2026-12-11", key: "setup:1", title: "Aufbau" }, { date: "2026-12-12", key: "event:1", title: "" }, { date: "2026-12-13", key: "event:2", title: "" }];
  expect(dayOfKey(days, "event:2").date).toBe("2026-12-13");
  expect(dayOfKey(days, "2026-12-12").key).toBe("event:1");
  expect([keyLabel("event:3"), keyLabel("setup:2"), keyLabel("teardown:1")]).toEqual(["Event-Tag 3", "Aufbau-Tag 2 vor dem Event", "Abbau-Tag 1 nach dem Event"]);
  expect(daysText({ days: ["setup:1", "event:3"] }, days)).toBe("Fr 11. Dezember (Aufbau), Event-Tag 3 (gibt es nicht mehr)");
  expect(daysText({ days: null }, days)).toBe("Alle Tage");
  expect(presentKeys({ days: ["event:3", "event:2", "2026-12-12"] }, days)).toEqual(["event:2", "event:1"]);
  expect(presentKeys({ days: null }, days)).toBeNull();
}

// Schichten im Dienstplan (#2718): Ansicht, Zellen, Wünsche, Überschneidung vor dem Senden, Besetzung je Schicht und der Druck mit
// Schicht-Spalten. Dieselben Wörter wie der Server (backend/services/duty_shift_defs.py, duty_shift_wishes.py).

const DAY = "2026-12-12";
const view = {
  roster: { shift_defs: [{ id: "f", name: "Früh", start: "10:00", end: "14:00" }, { id: "s", name: "Spät", start: "14:00", end: "18:00" },
    { id: "n", name: "Nacht", start: "22:00", end: "06:00", days: ["2026-12-13"] }] },
  shift_cells: [
    { event_day: DAY, shift_id: "f", area_id: "a", start: "10:00", end: "14:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T13:00:00Z", count: 1, min: 2, want: 3, state: "short" },
    { event_day: DAY, shift_id: "s", area_id: "a", start: "14:00", end: "20:00", start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T19:00:00Z", count: 4, min: 2, want: 3, state: "over", overridden: true },
  ],
  shifts: [{ id: "x", user_id: "u", kind: "duty", start_at: "2026-12-12T12:00:00Z", end_at: "2026-12-12T13:00:00Z" },
    { id: "p", user_id: "v", kind: "break", start_at: "2026-12-12T10:00:00Z", end_at: "2026-12-12T10:30:00Z" }],
};

test("Ansicht: mit Schichten das Schicht-Raster, sonst die Uhrzeit - eine Wahl in der Adresse gewinnt", () => {
  expect(planMode(null, view)).toBe("schichten");
  expect(planMode(null, { roster: { shift_defs: [] } })).toBe("uhrzeit");
  expect(planMode("uhrzeit", view)).toBe("uhrzeit");
  expect(planMode("quatsch", { roster: {} })).toBe("uhrzeit");
});

test("die Schichten eines Tages sind die mit einer Zelle - in der Reihenfolge der Liste", () => {
  expect(shiftsOfDay(view, DAY).map((row) => row.name)).toEqual(["Früh", "Spät"]);
  expect(shiftsOfDay(view, "2026-12-13")).toEqual([]);
});

test("Besetzung einer Zelle mit Zahl und Wort wie im Uhrzeit-Raster", () => {
  expect(cellStaffing(view.shift_cells[0])).toEqual({ state: "short", number: "1 von 2", word: "fehlt" });
  expect(cellStaffing(view.shift_cells[1])).toEqual({ state: "over", number: "4 von 3", word: "zu viele" });
  expect(cellStaffing({ count: 2, state: "free" })).toEqual({ state: "free", number: "2", word: "ohne Vorgabe" });
});

test("Schicht-Wunsch am Namen: passt, andere Schicht, kann nicht, offen - und nicht gefragt", () => {
  expect(wishFit({ choice: "f" }, "f")).toBe("match");
  expect(wishFit({ choice: "all" }, "f")).toBe("match");
  expect(wishFit({ choice: "s", choice_label: "Spät" }, "f")).toBe("other");
  expect(wishFit({ choice: "cannot" }, "f")).toBe("cannot");
  expect(wishFit({ choice: null }, "f")).toBe("open");
  expect(wishFit(undefined, "f")).toBeNull();
  expect([wishWord({ choice: "s", choice_label: "Spät" }), wishWord({ choice: "all" }), wishWord({ choice: "cannot" }), wishWord({ choice: null }), wishWord(null)])
    .toEqual(["wünscht Spät", "ganzer Tag", "kann nicht", "noch keine Antwort", ""]);
});

test("Überschneidung vor dem Senden: ein Dienst zur selben Zeit zählt, eine Pause nicht, Anschluss auch nicht", () => {
  expect(busyAt(view, "u", view.shift_cells[0])?.id).toBe("x");
  expect(busyAt(view, "u", view.shift_cells[1])).toBeNull();
  expect(busyAt(view, "v", view.shift_cells[0])).toBeNull();
});

test("Besetzung je Schicht (Review #2718): Zellen auch mit eigenen Zeiten aus dem Formular, Zeiträume geteilt und zurück", () => {
  const days = [{ date: DAY, key: "event:1" }, { date: "2026-12-13", key: "event:2" }];
  const defs = [{ id: "f", name: "Früh", start: "10:00", end: "14:00", days: null }, { id: "s", name: "Spät", start: "14:00", end: "18:00", days: ["event:2"] }];
  const cells = areaShiftCells(defs, days, { f: { mode: "own", start: "09:00", end: "14:00" } });
  expect(cells.map((cell) => [cell.key, cell.start, cell.end])).toEqual([
    [`${DAY}|f`, "09:00", "14:00"], ["2026-12-13|f", "09:00", "14:00"], ["2026-12-13|s", "14:00", "18:00"]]);
  expect(areaShiftCells(defs, days, { f: { mode: "off" } }).map((cell) => cell.key)).toEqual(["2026-12-13|s"]);
  const { perShift, free } = splitStaffing([
    { id: "w1", event_day: DAY, start: "09:00", end: "14:00", min: 2, want: 3 },
    { id: "w2", event_day: DAY, start: "11:00", end: "12:00", min: 4, want: 4 }], cells);
  expect(perShift).toEqual({ [`${DAY}|f`]: { id: "w1", min: 2, want: 3 } });
  expect(free.map((row) => row.id)).toEqual(["w2"]);
  // Zurück: nur Zellen mit Zahl; Wunsch nie unter Mindest; die Zeiten der Zelle, wie sie jetzt im Formular stehen.
  const moved = areaShiftCells(defs, days, { f: { mode: "own", start: "08:00", end: "13:00" } });
  expect(shiftStaffingRows(moved, { ...perShift, "2026-12-13|s": { min: "3", want: "1" }, "2026-12-13|f": { min: "", want: "" } })).toEqual([
    { id: "w1", event_day: DAY, start: "08:00", end: "13:00", min: 2, want: 3 },
    { id: null, event_day: "2026-12-13", start: "14:00", end: "18:00", min: 3, want: 3 }]);
});

test("Frist: drei Tage vor dem Event, nicht vor heute, nicht nach dem letzten Tag; Stand der Abfrage in einem Satz", () => {
  expect(defaultDeadline("2026-12-12", "2026-12-13", "2026-12-01")).toBe("2026-12-09");
  expect(defaultDeadline("2026-12-12", "2026-12-13", "2026-12-11")).toBe("2026-12-11");
  expect(defaultDeadline("", "", "2026-12-11")).toBe("2026-12-11");
  const wishes = { round: { open: true, deadline_at: "x" }, invited: 1, answered: 0 };
  expect(wishRoundText(wishes, () => "Mi 9. Dezember")).toBe("Läuft bis Mi 9. Dezember · 0 von 1 hat geantwortet");
  expect(wishRoundText({ ...wishes, round: { open: false }, invited: 4, answered: 3 }, () => "")).toBe("Beendet · 3 von 4 haben geantwortet");
});

test("Druck mit Schicht-Spalten: je Tag Bereich × Schicht, Namen untereinander, eigene Zeit darüber, eine Spalte „Freie Uhrzeit“", () => {
  const data = {
    event: { days: [{ date: DAY, title: "" }] },
    areas: [{ id: "a", name: "Einlass" }, { id: "b", name: "Leer" }],
    shift_defs: view.roster.shift_defs,
    shift_cells: view.shift_cells,
    blocks: [
      { id: "1", area_id: "a", kind: "duty", event_day: DAY, shift_id: "f", name: "Ben", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T13:00:00Z" },
      { id: "2", area_id: "a", kind: "duty", event_day: DAY, shift_id: "f", name: "Anna", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T13:00:00Z" },
      { id: "3", area_id: "a", kind: "duty", event_day: DAY, shift_id: null, name: "Carla", start_at: "2026-12-12T17:00:00Z", end_at: "2026-12-12T21:00:00Z" },
      { id: "4", area_id: "a", kind: "break", event_day: DAY, shift_id: null, name: "Ben", start_at: "2026-12-12T10:00:00Z", end_at: "2026-12-12T10:30:00Z" },
    ],
  };
  const [group] = dutyShiftGroups(data);
  expect(group.heads).toEqual(["Früh\n10:00–14:00", "Spät\n14:00–18:00", "Freie Uhrzeit"]);
  expect(group.rows).toEqual([{ id: "a", area: "Einlass", cells: ["Anna\nBen", "14:00–20:00", "18:00–22:00 Carla"] }]);
  const pages = dutyPrintPages(data, { group: "schicht" });
  expect(pages).toHaveLength(1);
  expect(pages[0].shiftHeads).toEqual(group.heads);
  expect(pages[0].rows[0].height).toBeGreaterThan(8);
  // Ohne Schichten bleibt es beim Druck je Bereich.
  expect(dutyShiftGroups({ ...data, shift_defs: [] })).toEqual([]);
});

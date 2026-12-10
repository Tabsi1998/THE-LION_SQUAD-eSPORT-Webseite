import { doneGroups, doneKey, parseMinutes } from "./dutyDone";

// Dienstplan (#2635, Stufe 4): Gruppen je Tag, offene Kennungen, Minuten aus dem Formular. Namen sind erfunden.
const view = {
  event: { days: [{ date: "2026-12-12" }, { date: "2026-12-13" }] },
  roster: { areas: [{ id: "a-1", name: "Bar" }] },
  shifts: [
    { id: "s-3", kind: "duty", event_day: "2026-12-13", start_at: "2026-12-13T09:00:00Z", name: "Cleo", area_id: "a-1", can_mark: true, done_state: null },
    { id: "s-2", kind: "duty", event_day: "2026-12-12", start_at: "2026-12-12T11:00:00Z", name: "Ben", area_id: "a-1", can_mark: true, done_state: "done" },
    { id: "s-1", kind: "duty", event_day: "2026-12-12", start_at: "2026-12-12T11:00:00Z", name: "Anna", area_id: "x", can_mark: true, done_state: null },
    { id: "s-4", kind: "duty", event_day: "2026-12-13", start_at: "2026-12-13T20:00:00Z", name: "Dora", area_id: "a-1", can_mark: false },
    { id: "p-1", kind: "break", event_day: "2026-12-12", start_at: "2026-12-12T12:00:00Z", name: "Anna", area_id: "a-1" },
  ],
};

describe("doneGroups", () => {
  it("gruppiert je Tag in der Reihenfolge des Plans, nach Beginn und Name", () => {
    const { groups, later, openIds } = doneGroups(view);
    expect(groups.map((group) => group.date)).toEqual(["2026-12-12", "2026-12-13"]);
    expect(groups[0].rows.map((row) => row.id)).toEqual(["s-1", "s-2"]);
    expect(groups[0].rows[0].area_name).toBe("Bereich");
    expect(groups[1].rows[0].area_name).toBe("Bar");
    expect(later).toBe(1);
    expect(openIds.sort()).toEqual(["s-1", "s-3"]);
  });

  it("kommt ohne Plan aus", () => {
    expect(doneGroups(null)).toEqual({ groups: [], later: 0, openIds: [] });
  });
});

describe("doneKey und parseMinutes", () => {
  it("kennt drei Stände", () => {
    expect(doneKey({ done_state: "done" })).toBe("done");
    expect(doneKey({ done_state: "no_show" })).toBe("no_show");
    expect(doneKey({ done_state: null })).toBe("open");
    expect(doneKey({ done_state: "seltsam" })).toBe("open");
  });

  it("nimmt nur ganze Minuten von 1 bis 24 Std.", () => {
    expect(parseMinutes("210")).toBe(210);
    expect(parseMinutes(" 15 ")).toBe(15);
    expect(parseMinutes("0")).toBeNull();
    expect(parseMinutes("1441")).toBeNull();
    expect(parseMinutes("2,5")).toBeNull();
    expect(parseMinutes("")).toBeNull();
  });
});

describe("doneGroups mit gelöschtem Konto", () => {
  it("listet einen erfassten Dienst ohne can_mark und zählt ihn nicht als „noch nicht begonnen“", () => {
    const gone = { id: "s-9", kind: "duty", event_day: "2026-12-12", start_at: "2026-12-12T08:00:00Z", name: "Gelöschtes Konto", area_id: "a-1",
      can_mark: false, gone: true, done_state: "done", done_minutes: 60 };
    const { groups, later, openIds } = doneGroups({ ...view, shifts: [...view.shifts, gone] });
    expect(groups[0].rows.map((row) => row.id)).toContain("s-9");
    expect(later).toBe(1);
    expect(openIds).not.toContain("s-9");
  });
});

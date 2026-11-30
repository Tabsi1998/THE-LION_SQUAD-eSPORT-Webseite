import { activeSites, attendanceText, attendingText, changeSummary, formToSitePlans, showsSchedule, sitePlansError, sitePlansToForm, siteStateText } from "./eventSites";

// Standorte mit Plänen (#2636): Prüfen, Umwandeln und die Sätze für Seite und Verwaltung.

const RODELN = {
  key: "rodeln", label: "Rodeln", name: "Rodeln", has_plans: true, cancelled: false, decided: false, current_plan: "plan-a",
  plans: [{ key: "plan-a", label: "Plan A", name: "Rodelbahn Hochegg" }, { key: "plan-b", label: "Plan B", name: "Gaisalm", cancelled: true }],
};
const PARTY = { key: "party", label: "Silvesterparty", name: "Silvesterparty", has_plans: false, cancelled: false, plans: [] };

test("Pläne prüfen: mindestens zwei, Name oder Adresse, Ende nach dem Beginn", () => {
  expect(sitePlansError([], "Rodeln")).toBe("");
  expect(sitePlansError([{ name: "A" }], "Rodeln")).toMatch(/mindestens zwei/);
  expect(sitePlansError([{ name: "A" }, { note: "nur Hinweis" }], "Rodeln")).toMatch(/Rodeln, Plan B: Name oder Adresse/);
  expect(sitePlansError([{ name: "A" }, { name: "B", start_date: "2026-12-31T15:00", end_date: "2026-12-31T14:00" }], "Rodeln")).toMatch(/Ende liegt vor/);
});

test("Umwandeln: Zeiten leer als null, Texte getrimmt", () => {
  const form = sitePlansToForm([{ key: "plan-a", name: "Hochegg", start_date: "2026-12-31T14:00:00+01:00" }, { key: "", name: "x" }]);
  expect(form).toHaveLength(1);
  const out = formToSitePlans([{ ...form[0], name: " Hochegg ", end_date: "" }]);
  expect(out[0].name).toBe("Hochegg");
  expect(out[0].end_date).toBeNull();
  expect(out[0].start_date).toBeTruthy();
});

test("Zustand in Worten", () => {
  expect(siteStateText(RODELN)).toBe("Plan A · noch offen");
  expect(siteStateText({ ...RODELN, decided: true })).toBe("Plan A gilt");
  expect(siteStateText({ ...RODELN, decided: true, chosen_by: "poll" })).toBe("Plan A gilt (abgestimmt)");
  expect(siteStateText({ ...RODELN, cancelled: true })).toBe("fällt aus");
  expect(siteStateText(PARTY)).toBe("");
  expect(showsSchedule([PARTY])).toBe(false);
  expect(showsSchedule([RODELN, PARTY])).toBe(true);
  expect(activeSites([{ ...RODELN, cancelled: true }, PARTY])).toEqual([PARTY]);
});

test("Zählung und „nur zu …“", () => {
  expect(attendanceText({ people: 1, waitlist: 0 })).toBe("1 Person");
  expect(attendanceText({ people: 8, waitlist: 2 })).toBe("8 Personen · 2 auf der Warteliste");
  expect(attendingText([RODELN, PARTY], [])).toBe("");
  expect(attendingText([RODELN, PARTY], ["rodeln"])).toBe("Nur zu: Silvesterparty");
});

test("Vorschau: was sich ändert", () => {
  const text = changeSummary({
    site: "Rodeln", dropped: true, voters: 2,
    changes: { time_changed: true, start_before: "2030-12-31T13:00:00Z", start_after: "2030-12-31T18:00:00Z", place_changed: true, where_after: "Silvesterparty, Dorfstraße 1" },
  });
  expect(text).toMatch(/^Rodeln fällt weg\. Neuer Beginn: .*19:00 \(bisher .*14:00\)\./);
  expect(text).toMatch(/Ort in Listen und Kalender: Silvesterparty, Dorfstraße 1\./);
  expect(text).toMatch(/2 Personen haben dafür gestimmt/);
});

import { describe, expect, it } from "vitest";
import { copyPayload, copyTarget, nextYearStart } from "./itemCopies";

// Fast Lap und Event als Vorlage kopieren (#1658): Datumsvorschlag und Anfrage.

describe("Datumsvorschlag", () => {
  it("nimmt denselben Wochentag ein Jahr später zur selben Wiener Uhrzeit", () => {
    // Sa 4. Juli 2026, 19:00 in Wien -> Sa 3. Juli 2027, 19:00
    expect(nextYearStart("2026-07-04T17:00:00Z")).toBe("2027-07-03T19:00");
    // Winterzeit bleibt Wiener Uhrzeit: Sa 31. Okt. 2026, 10:00 -> Sa 30. Okt. 2027, 10:00
    expect(nextYearStart("2026-10-31T09:00:00Z")).toBe("2027-10-30T10:00");
  });

  it("ohne gültigen Beginn kein Vorschlag", () => {
    expect(nextYearStart(null)).toBe("");
    expect(nextYearStart("")).toBe("");
  });
});

describe("Anfrage", () => {
  it("schickt beim Fast Lap Titel, Beginn in UTC und das Event", () => {
    expect(copyPayload("fastlap", { title: " Monza 2 ", start_date: "2027-07-03T19:00", event_id: "e1" }))
      .toEqual({ title: "Monza 2", start_date: "2027-07-03T17:00:00.000Z", event_id: "e1" });
    expect(copyPayload("fastlap", { title: "Monza 2", start_date: "" })).toEqual({ title: "Monza 2" });
  });

  it("schickt beim Event den Namen und ob das Programm mitkommt", () => {
    expect(copyPayload("event", { title: "LAN 2", start_date: "2027-07-03T10:00", with_program: true }))
      .toEqual({ name: "LAN 2", start_date: "2027-07-03T08:00:00.000Z", with_program: true });
    expect(copyPayload("event", { title: "LAN 2" })).toEqual({ name: "LAN 2", with_program: false });
  });

  it("führt in die Bearbeitung der Kopie", () => {
    expect(copyTarget("event", "e9")).toBe("/admin/events/e9");
    expect(copyTarget("fastlap", "f9")).toBe("/admin/f1/f9");
  });
});

import { describe, expect, it } from "vitest";
import { parseReminderDays, reminderDaysText, sameDays } from "./shopReminders";

describe("Erinnerungstage des Shops (#1722)", () => {
  it("liest Tage mit Komma, Strichpunkt oder Leerzeichen und sortiert sie", () => {
    expect(parseReminderDays("17, 10")).toEqual({ days: [10, 17], error: "" });
    expect(parseReminderDays("3;21 7")).toEqual({ days: [3, 7, 21], error: "" });
  });

  it("leer heißt keine Erinnerung", () => {
    expect(parseReminderDays("  ")).toEqual({ days: [], error: "" });
  });

  it("lehnt ab, was der Server ablehnt", () => {
    expect(parseReminderDays("0").days).toBeNull();
    expect(parseReminderDays("61").days).toBeNull();
    expect(parseReminderDays("5, 5").days).toBeNull();
    expect(parseReminderDays("1, 2, 3, 4").days).toBeNull();
    expect(parseReminderDays("7,5").days).toEqual([5, 7]);
    expect(parseReminderDays("7.5").days).toBeNull();
    expect(parseReminderDays("zehn").error).toMatch(/ganze Tage/);
    expect(parseReminderDays("90", { maxDay: 90 }).days).toEqual([90]);
  });

  it("schreibt und vergleicht Tage", () => {
    expect(reminderDaysText([10, 17])).toBe("10, 17");
    expect(reminderDaysText(undefined)).toBe("");
    expect(sameDays([10, 17], [10, 17])).toBe(true);
    expect(sameDays([10], [10, 17])).toBe(false);
    expect(sameDays(null, [])).toBe(false);
  });
});

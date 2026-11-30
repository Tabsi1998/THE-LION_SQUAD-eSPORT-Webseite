import { describe, expect, test } from "vitest";
import { calendarWindow } from "@/lib/calendarLinks";
import { formatClock, getRegistrationState } from "@/lib/datetime";
import { liveAfterEnd } from "@/lib/endedLive";
import { eventSortTime } from "@/lib/eventDays";
import { nextCountdownTarget } from "@/lib/liveChanges";
import { effectiveCheckIn } from "@/lib/checkInTimes";
import { asInstant, fromViennaInput } from "@/lib/vienna";

// Altwerte ohne Zone (#1568): „2026-07-04T18:00:00“ in der Datenbank meint die Wiener Uhr. Rechnen (Sortieren, Vergleich
// mit jetzt, Kalender-Link, Countdown) liest ihn wie die Anzeige - sonst hinge das Ergebnis an der Zone des Geräts. Der
// gleichwertige Neuwert mit Zone kommt aus fromViennaInput, nie fest eingetragen; geprüft wird auch mit TZ=UTC.
const CASES = [
  ["Sommer", "2026-07-04T18:00:00"],
  ["Winter", "2026-12-05T18:00:00"],
];
const MINUTE = 60 * 1000;

describe.each(CASES)("ohne Zone im %s", (_season, raw) => {
  const zoned = fromViennaInput(raw);
  const at = Date.parse(zoned);

  test("der Neuwert zeigt dieselbe Wiener Uhr", () => {
    expect(formatClock(zoned)).toBe("18:00");
    expect(formatClock(raw)).toBe("18:00");
  });

  test("Kalender-Link: Beginn und Ende wie der Neuwert", () => {
    const old = calendarWindow({ start: raw, end: raw.replace("T18", "T21") });
    const fresh = calendarWindow({ start: zoned, end: fromViennaInput(raw.replace("T18", "T21")) });
    expect(old.start.getTime()).toBe(fresh.start.getTime());
    expect(old.end.getTime()).toBe(fresh.end.getTime());
  });

  test("Anmeldung öffnet zur Wiener Uhr", () => {
    const item = { status: "registration_open", registration_enabled: true, registration_open_from: raw };
    expect(getRegistrationState(item, "Anmeldung", at - MINUTE).state).toBe("scheduled");
    expect(getRegistrationState(item, "Anmeldung", at + MINUTE).state).toBe("open");
  });

  test("Sortierung, Countdown und „Ende vorbei“ wie der Neuwert", () => {
    expect(eventSortTime({ start_date: raw })).toBe(at);
    expect(nextCountdownTarget([{ start_date: raw }], at - MINUTE)?.targetMs).toBe(at);
    expect(liveAfterEnd({ status: "live", end_date: raw }, at - MINUTE)).toBe(false);
    expect(liveAfterEnd({ status: "live", end_date: raw }, at + MINUTE)).toBe(true);
  });

  test("eine offene Check-in-Zeit gilt ab der Wiener Uhr", () => {
    // Der Check-in läuft schon (18:30 in Wien) - eine Öffnung um 18:00 ist glaubwürdig und bleibt stehen.
    const later = raw.replace("T18", "T19");
    const running = { status: "check_in", check_in_from: raw, check_in_until: later };
    expect(effectiveCheckIn(running, at + 30 * MINUTE)).toEqual({ from: raw, until: later });
  });
});

test("doppelte Stunde im Oktober: 02:30 ohne Zone meint die erste - wie fromViennaInput und der Server", () => {
  expect(asInstant("2026-10-25T02:30").toISOString()).toBe("2026-10-25T00:30:00.000Z");
  expect(asInstant("2026-10-25T02:30:00").toISOString()).toBe(fromViennaInput("2026-10-25T02:30"));
  expect(eventSortTime({ start_date: "2026-10-25T02:30:00" })).toBe(Date.parse("2026-10-25T00:30:00Z"));
  // Die Lücke im März bleibt: 02:30 gibt es nicht, die Uhr rückt auf 03:30 MESZ vor.
  expect(asInstant("2026-03-29T02:30").toISOString()).toBe(fromViennaInput("2026-03-29T02:30"));
  expect(formatClock("2026-03-29T02:30:00")).toBe("03:30");
});

test("Werte mit Zone bleiben, wie sie sind", () => {
  expect(eventSortTime({ start_date: "2026-07-04T16:00:00Z" })).toBe(Date.parse("2026-07-04T16:00:00Z"));
  expect(calendarWindow({ start: "2026-12-05T18:00:00+01:00" }).start.toISOString()).toBe("2026-12-05T17:00:00.000Z");
});

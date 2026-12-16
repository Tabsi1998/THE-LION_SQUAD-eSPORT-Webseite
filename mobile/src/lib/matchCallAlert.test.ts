import { CALL_LATE_MS, callEventFrom, callFromNotification, callRingShare } from "./matchCallAlert";
import type { UserNotification } from "../types";

// Aufruf-Karte der App (#1164) - dieselben Regeln wie die Karte der Website (frontend/src/lib/matchCallAlert.js).

const CALLED = "2026-12-15T13:00:00+00:00";
const DUE = "2026-12-15T13:02:00+00:00";
const T0 = Date.parse(CALLED);

function call(extra: Partial<UserNotification> = {}, meta: Record<string, unknown> = {}): UserNotification {
  return {
    id: "n-call",
    kind: "match_call",
    title: "Du bist dran: PC 3",
    body: "Cup: Anna gegen Ben – bitte bis 14:02 an PC 3 antreten.",
    url: "/matches/m-1",
    created_at: CALLED,
    meta: { match_id: "m-1", called_at: CALLED, report_by: DUE, station_text: "PC 3", ...meta },
    ...extra,
  } as UserNotification;
}

test("ein Aufruf wird zur Karte mit Station, Text und Frist", () => {
  expect(callFromNotification(call())).toEqual({
    id: "n-call", matchId: "m-1", station: "PC 3", body: "Cup: Anna gegen Ben – bitte bis 14:02 an PC 3 antreten.",
    url: "/matches/m-1", calledAt: T0, dueAt: T0 + 120_000, withdrawn: false,
  });
});

test("ältere Meldungen ohne Station im Klartext nehmen sie aus dem Titel", () => {
  expect(callFromNotification(call({ title: "Du bist dran: Switch 1" }, { station_text: undefined }))?.station).toBe("Switch 1");
});

test("andere Meldungen und Aufrufe ohne Spiel sind keine Karte", () => {
  expect(callFromNotification(call({ kind: "match_chat_message" }))).toBeNull();
  expect(callFromNotification(call({}, { match_id: undefined }))).toBeNull();
  expect(callFromNotification(null)).toBeNull();
});

test("der neueste offene Aufruf kommt groß", () => {
  const older = call({ id: "alt", created_at: "2026-12-15T12:58:00+00:00" }, { match_id: "m-0", called_at: "2026-12-15T12:58:00+00:00" });
  expect(callEventFrom([older, call()], T0 + 1000)?.show?.id).toBe("n-call");
});

test("Rücknahme und Spielstart schließen die Karte", () => {
  const withdrawn = call({ id: "zurueck", created_at: "2026-12-15T13:01:00+00:00" }, { withdrawn: true });
  expect(callEventFrom([withdrawn, call()], T0 + 1000)).toEqual({ show: null, close: ["m-1"] });
  const started = { id: "los", kind: "match_station", title: "Match startet jetzt", created_at: "2026-12-15T13:01:30+00:00", meta: { match_id: "m-1" } } as UserNotification;
  expect(callEventFrom([started, call()], T0 + 1000)).toEqual({ show: null, close: ["m-1"] });
});

test("ein neuer Aufruf nach der Rücknahme kommt trotzdem groß", () => {
  const withdrawn = call({ id: "zurueck" }, { withdrawn: true });
  const again = call({ id: "neu", created_at: "2026-12-15T13:05:00+00:00" }, { called_at: "2026-12-15T13:05:00+00:00", report_by: "2026-12-15T13:07:00+00:00" });
  expect(callEventFrom([again, withdrawn, call()], T0 + 5 * 60_000)?.show?.id).toBe("neu");
});

test("lange nach der Frist kommt der Aufruf nicht mehr groß", () => {
  expect(callEventFrom([call()], T0 + 120_000 + CALL_LATE_MS + 1)).toBeNull();
  expect(callEventFrom([call()], T0 + 120_000 + CALL_LATE_MS - 1)?.show?.id).toBe("n-call");
});

test("der Ring schrumpft von voll bis leer", () => {
  const card = callFromNotification(call())!;
  expect(callRingShare(card, T0)).toBe(1);
  expect(callRingShare(card, T0 + 60_000)).toBeCloseTo(0.5);
  expect(callRingShare(card, T0 + 999_999)).toBe(0);
  expect(callRingShare({ ...card, dueAt: null }, T0)).toBe(1);
});

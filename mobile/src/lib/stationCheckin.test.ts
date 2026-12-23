import { checkinHeadline, keepPolling, type CheckinView } from "./stationCheckin";

// Selbst-Check-in an der Station (#1654): dieselben Sätze wie im Web (frontend/src/lib/stationCheckin.js).
const called = (appeared: boolean[]): CheckinView => ({
  state: "called", mine: true, lineup: appeared.map((value, index) => ({ registration_id: `r${index}`, name: `P${index}`, appeared: value })),
});

test("die Zeile sagt, wer noch fehlt", () => {
  expect(checkinHeadline(called([true, false]))).toBe("Du bist angetreten. Es fehlt noch 1.");
  expect(checkinHeadline(called([true, false, false]))).toBe("Du bist angetreten. Es fehlen noch 2.");
  expect(checkinHeadline(called([true, true]))).toBe("Alle sind da – es geht los.");
  expect(checkinHeadline({ state: "running", mine: true })).toMatch(/läuft/);
  expect(checkinHeadline({ state: "idle", mine: false })).toMatch(/nicht dein Spiel/);
});

test("nachfragen nur, solange der eigene Aufruf läuft", () => {
  expect(keepPolling(called([true]))).toBe(true);
  expect(keepPolling({ state: "running", mine: true })).toBe(false);
  expect(keepPolling(null)).toBe(false);
});

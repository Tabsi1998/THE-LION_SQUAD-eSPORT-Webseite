import { checkinHeadline, keepPolling, softBuzz, stationCheckinPath } from "./stationCheckin";

const called = (lineup) => ({ state: "called", mine: true, lineup });

test("Selbst-Check-in: die Zeile sagt, wer noch fehlt (#1654)", () => {
  expect(checkinHeadline(called([{ appeared: true }, { appeared: false }]))).toBe("Du bist angetreten. Es fehlt noch 1.");
  expect(checkinHeadline(called([{ appeared: true }, { appeared: false }, { appeared: false }]))).toBe("Du bist angetreten. Es fehlen noch 2.");
  expect(checkinHeadline(called([{ appeared: true }, { appeared: true }]))).toBe("Alle sind da – es geht los.");
  expect(checkinHeadline({ state: "running", mine: true })).toMatch(/läuft/);
  expect(checkinHeadline({ state: "idle", mine: false })).toMatch(/nicht dein Spiel/);
  expect(checkinHeadline(null)).toBe("");
});

test("Selbst-Check-in: nachfragen nur, solange der eigene Aufruf läuft", () => {
  expect(keepPolling(called([]))).toBe(true);
  expect(keepPolling({ state: "running", mine: true })).toBe(false);
  expect(keepPolling({ state: "called", mine: false })).toBe(false);
});

test("Selbst-Check-in: Vibration nur mit Bewegung und wo es das Gerät kann", () => {
  const nav = { vibrate: vi.fn(() => true) };
  expect(softBuzz(nav, true)).toBe(true);
  expect(nav.vibrate).toHaveBeenCalledWith(30);
  expect(softBuzz(nav, false)).toBe(false);
  expect(softBuzz({}, true)).toBe(false);
  expect(stationCheckinPath("herbst cup", "s-1")).toBe("/tournaments/herbst%20cup/station-checkin/s-1");
});

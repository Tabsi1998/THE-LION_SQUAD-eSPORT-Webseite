import React from "react";
import { act, render, screen, waitFor } from "@testing-library/react-native";
import { LiveQueuePlayerCard } from "./LiveQueuePlayerCard";
import { myQueueLine, stationsNowNext } from "../../lib/liveQueue";

// Spieler-Sicht vor Ort in der App (#1637): die eigene Zeile und „Jetzt / Als Nächstes“ je Station - wie
// LiveQueueStatus und StationNowNext im Web (#1556). Online-Turniere zeigen nichts. Erfundene Daten.

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({ api: { get: (...args: unknown[]) => mockGet(...args) } }));
const mockRefresh: { load: null | (() => Promise<void>); options: Record<string, unknown> } = { load: null, options: {} };
jest.mock("../../realtime/LiveChangesProvider", () => ({
  useLiveRefresh: (load: () => Promise<void>, _topics: string[], options: Record<string, unknown>) => { mockRefresh.load = load; mockRefresh.options = options; },
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
const mockVibrate = jest.fn();
jest.mock("../../lib/vibration", () => ({ vibrateImpact: () => mockVibrate() }));

const QUEUE = {
  applies: true,
  stations: [
    {
      id: "s1", name: "Station 1", station_text: "Station 1", status: "busy",
      running: { match_id: "m1", label: "Viertelfinale", state: "running", names: ["Lena", "Max"], started_at: "2026-12-23T17:00:00Z", duration_minutes: 20 },
      next: { match_id: "m2", label: "Viertelfinale", state: "called", names: ["Ida", "Tom"], called_at: "2026-12-23T17:20:00Z" },
    },
    { id: "s2", name: "Station 2", station_text: "Station 2", status: "free", running: null, next: null },
  ],
};

const reanimated = jest.requireMock("react-native-reanimated");
// Das Anheben der eigenen Zeile: 6 Punkte nach oben, dann zurück.
const lifts = (timing: jest.SpyInstance) => timing.mock.calls.filter(([to]) => to === -6).length;

beforeEach(() => jest.clearAllMocks());
afterEach(() => jest.restoreAllMocks());

test("eigene Zeile: aufgerufen, als Nächstes, später, läuft", () => {
  expect(myQueueLine({ match_id: "m", state: "called", station_text: "Station 2" })).toEqual({ title: "Du bist dran: Station 2", detail: "Bitte jetzt antreten", tone: "call" });
  expect(myQueueLine({ match_id: "m", state: "queued", station_text: "Station 2", position: 1 })?.title).toBe("Du bist als Nächstes an Station 2");
  expect(myQueueLine({ match_id: "m", state: "queued", station_text: "Station 2", position: 2 })?.title).toBe("Danach an Station 2");
  expect(myQueueLine({ match_id: "m", state: "queued", station_text: "Station 2", position: 4 })?.title).toBe("Später an Station 2");
  expect(myQueueLine({ match_id: "m", state: "queued" })?.title).toBe("Dein nächstes Spiel");
  expect(myQueueLine({ match_id: "m", state: "running", station_text: "Station 2" })).toEqual({ title: "Läuft an Station 2", detail: "", tone: "live" });
  expect(myQueueLine(null)).toBeNull();
});

test("Stationen: nur mit Spiel jetzt oder als Nächstes, online keine", () => {
  expect(stationsNowNext(QUEUE).map((station) => station.id)).toEqual(["s1"]);
  expect(stationsNowNext({ ...QUEUE, applies: false })).toEqual([]);
  expect(stationsNowNext(null)).toEqual([]);
});

test("vor Ort: je Station Jetzt und Als Nächstes, dazu die eigene Zeile", async () => {
  mockGet.mockImplementation((path: string) => Promise.resolve({
    data: path.endsWith("/me") ? { applies: true, entries: [{ match_id: "m3", state: "queued", station_text: "Station 1", position: 2 }] } : QUEUE,
  }));
  await render(<LiveQueuePlayerCard tournamentId="cup" signedIn />);
  await waitFor(() => expect(screen.getByTestId("live-queue-mine")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/tournaments/cup/live-queue");
  expect(mockGet).toHaveBeenCalledWith("/tournaments/cup/live-queue/me");
  expect(screen.getByText("Danach an Station 1")).toBeTruthy();
  expect(screen.getByText("Lena gegen Max")).toBeTruthy();
  expect(screen.getByText("Ida gegen Tom")).toBeTruthy();
  expect(screen.getByTestId("live-queue-station-s1")).toBeTruthy();
  expect(screen.queryByTestId("live-queue-station-s2")).toBeNull();
  // Beim Öffnen kein Stoß.
  expect(mockVibrate).not.toHaveBeenCalled();
});

test("ohne Konto nur die öffentliche Warteschlange; online nichts", async () => {
  mockGet.mockResolvedValue({ data: QUEUE });
  const view = await render(<LiveQueuePlayerCard tournamentId="cup" signedIn={false} />);
  await waitFor(() => expect(screen.getByTestId("live-queue-player")).toBeTruthy());
  expect(mockGet).not.toHaveBeenCalledWith("/tournaments/cup/live-queue/me");
  expect(screen.queryByTestId("live-queue-mine")).toBeNull();
  await view.unmount();

  mockGet.mockResolvedValue({ data: { ...QUEUE, applies: false } });
  await render(<LiveQueuePlayerCard tournamentId="cup" signedIn={false} />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(2));
  expect(screen.queryByTestId("live-queue-player")).toBeNull();
});

test("aufgerufen: einmal ein Stoß beim Wechsel, nicht beim Öffnen und nicht doppelt", async () => {
  let mineState = "queued";
  mockGet.mockImplementation((path: string) => Promise.resolve({
    data: path.endsWith("/me") ? { applies: true, entries: [{ match_id: "m3", state: mineState, station_text: "Station 1", position: 1, called_at: "2026-12-23T17:30:00Z" }] } : QUEUE,
  }));
  jest.spyOn(reanimated, "useReducedMotion").mockReturnValue(false);
  const timing = jest.spyOn(reanimated, "withTiming");
  await render(<LiveQueuePlayerCard tournamentId="cup" signedIn />);
  await waitFor(() => expect(screen.getByText("Du bist als Nächstes an Station 1")).toBeTruthy());
  expect(mockVibrate).not.toHaveBeenCalled();
  expect(lifts(timing)).toBe(0);
  expect(mockRefresh.options.enabled).toBe(true);

  mineState = "called";
  await act(async () => { await mockRefresh.load?.(); });
  await waitFor(() => expect(screen.getByText("Du bist dran: Station 1")).toBeTruthy());
  expect(mockVibrate).toHaveBeenCalledTimes(1);
  expect(lifts(timing)).toBe(1);

  // Gleicher Stand beim nächsten Nachladen: kein zweiter Stoß, kein zweites Anheben.
  await act(async () => { await mockRefresh.load?.(); });
  expect(mockVibrate).toHaveBeenCalledTimes(1);
  expect(lifts(timing)).toBe(1);
});

test("schon beim Öffnen aufgerufen: kein Stoß und kein Anheben", async () => {
  jest.spyOn(reanimated, "useReducedMotion").mockReturnValue(false);
  const timing = jest.spyOn(reanimated, "withTiming");
  mockGet.mockImplementation((path: string) => Promise.resolve({
    data: path.endsWith("/me") ? { applies: true, entries: [{ match_id: "m3", state: "called", station_text: "Station 1", called_at: "2026-12-23T17:30:00Z" }] } : QUEUE,
  }));
  await render(<LiveQueuePlayerCard tournamentId="cup" signedIn />);
  await waitFor(() => expect(screen.getByText("Du bist dran: Station 1")).toBeTruthy());
  expect(mockVibrate).not.toHaveBeenCalled();
  expect(lifts(timing)).toBe(0);
});

test("aufgerufen ohne Zwischenstand: von „kein Spiel“ direkt und vom einen Aufruf zum nächsten Spiel", async () => {
  let entries: unknown[] = [];
  mockGet.mockImplementation((path: string) => Promise.resolve({ data: path.endsWith("/me") ? { applies: true, entries } : QUEUE }));
  await render(<LiveQueuePlayerCard tournamentId="cup" signedIn />);
  await waitFor(() => expect(screen.getByTestId("live-queue-player")).toBeTruthy());
  expect(screen.queryByTestId("live-queue-mine")).toBeNull();

  entries = [{ match_id: "m3", state: "called", station_text: "Station 1", called_at: "2026-12-23T17:30:00Z" }];
  await act(async () => { await mockRefresh.load?.(); });
  await waitFor(() => expect(screen.getByText("Du bist dran: Station 1")).toBeTruthy());
  expect(mockVibrate).toHaveBeenCalledTimes(1);

  // Das Spiel ist fertig, das nächste schon aufgerufen - zwischen zwei Abrufen.
  entries = [{ match_id: "m4", state: "called", station_text: "Station 2", called_at: "2026-12-23T17:55:00Z" }];
  await act(async () => { await mockRefresh.load?.(); });
  await waitFor(() => expect(screen.getByText("Du bist dran: Station 2")).toBeTruthy());
  expect(mockVibrate).toHaveBeenCalledTimes(2);
});

test("online: kein Nachladen im Takt", async () => {
  mockGet.mockResolvedValue({ data: { ...QUEUE, applies: false } });
  await render(<LiveQueuePlayerCard tournamentId="cup" signedIn={false} />);
  await waitFor(() => expect(mockGet).toHaveBeenCalled());
  expect(mockRefresh.options.enabled).toBe(false);
});

import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { TournamentLeadScreen } from "./TournamentLeadScreen";

// Stationen im Cockpit, Teil 2 von #2393 (#1162): „Umlegen“ auf eine freie Station, „Station räumen“, wenn sie hängt,
// „Anderes Spiel aufrufen“ (Spieler anderswo ausgegraut, `busy_at`) und „Alle freien Stationen aufrufen“ mit Rückfrage.
// Absagen des Servers (409) stehen im Klartext da. Namen erfunden.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args), patch: jest.fn(), delete: jest.fn() },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("expo-secure-store", () => ({ getItemAsync: jest.fn(async () => null), setItemAsync: jest.fn(async () => undefined) }));
jest.mock("../../realtime/LiveChangesProvider", () => ({ useLiveRefresh: () => undefined }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ accessToken: "zugang" }) }));
jest.mock("../../components/AuthorizedImage", () => ({ AuthorizedImage: () => null }));
jest.mock("@react-navigation/native", () => {
  const { useEffect } = jest.requireActual("react");
  return {
    ...jest.requireActual("@react-navigation/native"),
    useFocusEffect: (effect: () => void) => useEffect(() => effect(), [effect]),
    useIsFocused: () => true,
  };
});

const navigation = { navigate: jest.fn() } as never;
const route = { key: "l", name: "TournamentLead", params: { id: "fc-cup" } } as never;

const LEAD = { tournament: { id: "t1", slug: "fc-cup", title: "FC 26 Winter-Cup" }, matches: [], recent: [], counts: {}, attention: [], stations: [] };
const RUNNING = { match_id: "m3", label: "Viertelfinale", names: ["Kometa", "Zackenbarsch"], state: "running", started_at: "2026-12-15T09:00:00Z", duration_minutes: 20, ready: true };
const Q1 = { match_id: "m11", label: "Halbfinale", names: ["NeonFalke", "Jo"], state: "queued", ready: true, forecast_at: "2026-12-15T10:00:00Z" };
const Q2 = { match_id: "m12", label: "Spiel um Platz 3", names: ["TurboTina", "Frostbiss"], state: "queued", ready: true, forecast_at: "2026-12-15T10:20:00Z", busy_at: { state: "running", station_text: "PC 3 · PC" } };
const Q3 = { match_id: "m13", label: "Finale", names: ["Berta", "Kurt"], state: "queued", ready: true, forecast_at: "2026-12-15T10:40:00Z" };
const QUEUE = {
  applies: true,
  now: "2026-12-15T09:10:00Z",
  operate: { all: true },
  stations: [
    { id: "pc1", name: "PC 1", station_text: "PC 1 · PC", status: "free", running: null, next: Q1 },
    { id: "pc2", name: "PC 2", station_text: "PC 2 · PC", status: "free", running: null, next: Q3 },
    { id: "pc3", name: "PC 3", station_text: "PC 3 · PC", status: "busy", running: RUNNING, next: null },
    { id: "pc5", name: "PC 5", station_text: "PC 5 · PC", status: "busy", running: null, next: null, hold_issue: { kind: "stuck" } },
  ],
  matches: { m11: Q1, m12: Q2, m13: Q3 },
};

beforeEach(() => {
  jest.clearAllMocks();
  mockGet.mockImplementation(async (path: string) => (path.endsWith("/live-queue") ? { data: QUEUE } : { data: LEAD }));
  mockPost.mockResolvedValue({ data: {} });
});

test("Umlegen: das laufende Spiel auf eine freie Station, die Uhr läuft weiter", async () => {
  mockPost.mockResolvedValueOnce({ data: { state: "running", to: "PC 1 · PC" } });
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("live-move-pc3")).toBeTruthy());
  // Was nichts hält, lässt sich nicht umlegen.
  expect(screen.getByTestId("live-move-pc1")).toBeDisabled();
  await fireEvent.press(screen.getByTestId("live-move-pc3"));
  expect(screen.getByTestId("live-move-picker-pc3")).toHaveTextContent(/Laufendes Spiel auf welche Station\?/);
  // Nur freie Stationen ohne Aufruf - nicht die hängende, nicht die eigene.
  expect(screen.getByTestId("live-move-to-pc3-pc1")).toBeTruthy();
  expect(screen.getByTestId("live-move-to-pc3-pc2")).toBeTruthy();
  expect(screen.queryByTestId("live-move-to-pc3-pc5")).toBeNull();
  await act(async () => { await fireEvent.press(screen.getByTestId("live-move-to-pc3-pc1")); });
  expect(mockPost).toHaveBeenCalledWith("/tournaments/fc-cup/live-queue/move", { station_id: "pc3", match_id: "m3", to_station_id: "pc1" });
  await waitFor(() => expect(screen.getByTestId("lead-notice")).toHaveTextContent("Von PC 3 · PC an PC 1 · PC umgelegt – die Uhr läuft weiter."));
});

test("Umlegen abgelehnt (409): die Meldung des Servers im Klartext", async () => {
  mockPost.mockRejectedValueOnce(new Error("Diese Station passt nicht zum Spiel dieses Turniers (Spiel oder Gerät)."));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("live-move-pc3")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("live-move-pc3"));
  await act(async () => { await fireEvent.press(screen.getByTestId("live-move-to-pc3-pc2")); });
  await waitFor(() => expect(screen.getByTestId("lead-notice")).toHaveTextContent("Diese Station passt nicht zum Spiel dieses Turniers (Spiel oder Gerät)."));
});

test("eine hängende Station räumen", async () => {
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("live-stuck-hint-pc5")).toBeTruthy());
  expect(screen.getByTestId("live-stuck-hint-pc5")).toHaveTextContent(/„Station räumen“ macht sie wieder frei/);
  await act(async () => { await fireEvent.press(screen.getByTestId("live-clear-pc5")); });
  expect(mockPost).toHaveBeenCalledWith("/tournaments/fc-cup/live-queue/clear", { station_id: "pc5" });
  await waitFor(() => expect(screen.getByTestId("lead-notice")).toHaveTextContent("PC 5 · PC ist geräumt und wieder frei."));
});

test("anderes Spiel aufrufen: Spieler, die gerade anderswo spielen, lassen sich nicht aufrufen", async () => {
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("live-pick-pc1")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("live-pick-pc1"));
  expect(screen.getByTestId("live-pick-list-pc1")).toHaveTextContent(/Als Nächstes · Halbfinale/);
  expect(screen.getByTestId("live-pick-busy-m12")).toHaveTextContent("spielt gerade an PC 3 · PC");
  expect(screen.getByTestId("live-pick-pc1-m12")).toBeDisabled();
  await act(async () => { await fireEvent.press(screen.getByTestId("live-pick-pc1-m13")); });
  expect(mockPost).toHaveBeenCalledWith("/tournaments/fc-cup/live-queue/call", { station_id: "pc1", match_id: "m13" });
  // An einer belegten Station gibt es die Auswahl nicht.
  expect(screen.queryByTestId("live-pick-pc3")).toBeNull();
});

test("alle freien Stationen aufrufen: Rückfrage mit Anzahl, Absagen mit Station und Grund", async () => {
  mockPost
    .mockResolvedValueOnce({ data: {} })
    .mockRejectedValueOnce(new Error("Spieler dieses Spiels spielen gerade an PC 3 · PC – erst danach aufrufen."));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("live-call-all")).toHaveTextContent("Alle freien Stationen aufrufen (2)"));
  await fireEvent.press(screen.getByTestId("live-call-all"));
  expect(screen.getByTestId("live-call-all-confirm")).toHaveTextContent(/2 Stationen aufrufen\? Die Spieler bekommen „Du bist dran“, gestartet wird nichts\./);
  expect(mockPost).not.toHaveBeenCalled();
  await act(async () => { await fireEvent.press(screen.getByTestId("live-call-all-yes")); });
  expect(mockPost).toHaveBeenNthCalledWith(1, "/tournaments/fc-cup/live-queue/call", { station_id: "pc1", match_id: "m11" });
  expect(mockPost).toHaveBeenNthCalledWith(2, "/tournaments/fc-cup/live-queue/call", { station_id: "pc2", match_id: "m13" });
  await waitFor(() => expect(screen.getByTestId("lead-notice")).toHaveTextContent(
    "1 Station aufgerufen – die Spieler bekommen Bescheid. PC 2 · PC: Spieler dieses Spiels spielen gerade an PC 3 · PC – erst danach aufrufen.",
  ));
});

test("ohne Stations-Recht weder Umlegen noch Räumen noch alle aufrufen", async () => {
  mockGet.mockImplementation(async (path: string) => (path.endsWith("/live-queue") ? { data: { ...QUEUE, operate: null } } : { data: LEAD }));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("live-stuck-hint-pc5")).toBeTruthy());
  expect(screen.queryByTestId("live-move-pc3")).toBeNull();
  expect(screen.queryByTestId("live-clear-pc5")).toBeNull();
  expect(screen.queryByTestId("live-call-all")).toBeNull();
  expect(screen.queryByTestId("live-pick-pc1")).toBeNull();
});

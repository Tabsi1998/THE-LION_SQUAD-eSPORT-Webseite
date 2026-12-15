import React from "react";
import { Alert, Linking } from "react-native";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { TournamentLeadScreen } from "./TournamentLeadScreen";

// Reiter „Check-in“ in der App (#1161, #2393): wie im Web - nur mit Check-in-Recht; Zähler „N von M da“ sofort beim
// Tippen, Rücknahme bei Fehler; Rückfrage vor „Nicht erschienen“, wenn jemand von der Warteliste nachrückt (mit Namen);
// „Turnier ist voll“ fragt nach und schickt erst dann `allow_overbooking`; „Erst freigeben“ öffnet die Verwaltung im Web.
// Suche mit ß/ss. Namen erfunden.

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

const ROWS = [
  { id: "r1", name: "Jonas Weißensteiner", ingame_name: "NeonFalke", status: "approved", kind: "solo", fee: "open", fee_cents: 1500 },
  { id: "r2", name: "Berta Blitz", status: "checked_in", checked_in: true, checked_in_at: "2026-12-15T08:05:00Z", kind: "solo" },
  { id: "r3", name: "Kurt Komet", status: "pending", kind: "solo" },
  { id: "r4", name: "Zoë Ångström", status: "approved", kind: "solo", fee: "onsite", fee_cents: 1000 },
];
const lead = (tournament: object = {}) => ({
  tournament: { id: "t1", slug: "fc-cup", title: "FC 26 Winter-Cup", status: "check_in", can_check_in: true, self_checkin: false, ...tournament },
  matches: [], recent: [], counts: {}, attention: [], stations: [],
});
const board = (extra: object = {}) => ({
  applies: true, team_mode: false, waitlist_moves_up: false, rows: ROWS,
  tournament: { id: "t1", slug: "fc-cup", title: "FC 26 Winter-Cup", self_checkin: false }, ...extra,
});

function answer(leadData: object = lead(), boardData: object = board()) {
  mockGet.mockImplementation(async (path: string) => {
    if (path.endsWith("/live-queue")) return { data: { applies: false } };
    if (path.endsWith("/lead/checkin")) return { data: boardData };
    return { data: leadData };
  });
}

let alertSpy: jest.SpyInstance;
beforeEach(() => {
  jest.clearAllMocks();
  answer();
  alertSpy = jest.spyOn(Alert, "alert").mockImplementation(() => {});
});
afterEach(() => alertSpy.mockRestore());

type AlertButton = { text?: string; onPress?: () => void };
const pressAlert = async (label: string) => {
  const buttons = (alertSpy.mock.calls.at(-1)?.[2] || []) as AlertButton[];
  await act(async () => { buttons.find((button) => button.text === label)?.onPress?.(); });
};

test("im Check-in vor Ort öffnet die Ansicht beim Check-in; Zähler und Haken sofort beim Tippen", async () => {
  let release: (value: unknown) => void = () => {};
  mockPost.mockImplementation(() => new Promise((resolve) => { release = resolve; }));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/tournaments/fc-cup/lead/checkin");
  expect(screen.getByTestId("lead-checkin-counter")).toHaveTextContent(/1\s*von 4 da/);
  expect(screen.getByTestId("lead-checkin-summary")).toHaveTextContent("3 fehlen noch · 1 Startgeld offen · 1 zahlt vor Ort");
  expect(screen.getByTestId("lead-checkin-fee-r1")).toHaveTextContent("Startgeld offen · 15,00 €");
  expect(screen.getByTestId("lead-checkin-onsite-r4")).toHaveTextContent("Zahlt vor Ort · 10,00 €");

  await fireEvent.press(screen.getByTestId("lead-checkin-here-r1"));
  // Optimistisch: schon vor der Antwort da - und ein zweiter Tipp schickt nichts.
  expect(screen.getByTestId("lead-checkin-counter")).toHaveTextContent(/2\s*von 4 da/);
  expect(screen.getByTestId("lead-checkin-undo-r1")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("lead-checkin-undo-r1"));
  expect(mockPost).toHaveBeenCalledTimes(1);
  expect(mockPost).toHaveBeenCalledWith("/tournaments/t1/registrations/r1/checkin", { status: "checked_in" });
  // Check-in geschafft (#1168): einmal kurz.
  expect(jest.requireMock("expo-haptics").notificationAsync).toHaveBeenCalled();
  await act(async () => { release({ data: { status: "checked_in", checked_in_at: "2026-12-15T08:10:00Z" } }); });
  expect(screen.getByTestId("lead-notice")).toHaveTextContent("Jonas Weißensteiner: Check-in gesetzt.");
  expect(screen.getByTestId("lead-checkin-at-r1")).toHaveTextContent(/^Da · \d\d:\d\d$/);
});

test("geht es schief, springt die Zeile zurück und die Meldung sagt warum", async () => {
  mockPost.mockRejectedValue(new Error("Diese Anmeldung kann nicht eingecheckt werden"));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-here-r1")).toBeTruthy());
  await act(async () => { await fireEvent.press(screen.getByTestId("lead-checkin-here-r1")); });
  expect(screen.getByTestId("lead-checkin-counter")).toHaveTextContent(/1\s*von 4 da/);
  expect(screen.getByTestId("lead-checkin-here-r1")).toBeTruthy();
  expect(screen.getByTestId("lead-notice")).toHaveTextContent("Jonas Weißensteiner: Diese Anmeldung kann nicht eingecheckt werden");
});

test("„Nicht erschienen“ mit Nachrücken: erst die Rückfrage, dann die Namen der Nachrücker", async () => {
  answer(lead(), board({ waitlist_moves_up: true }));
  mockPost.mockResolvedValue({ data: { status: "no_show", waitlist_moved_up: ["w1"], waitlist_moved_up_names: ["Frida Funke"] } });
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-noshow-r1")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("lead-checkin-noshow-r1"));
  expect(alertSpy).toHaveBeenCalledWith("Jonas Weißensteiner nicht erschienen?", expect.stringContaining("Warteliste"), expect.any(Array));
  expect(mockPost).not.toHaveBeenCalled();
  await pressAlert("Ja, nicht erschienen");
  expect(mockPost).toHaveBeenCalledWith("/tournaments/t1/registrations/r1/checkin", { status: "no_show" });
  expect(screen.getByTestId("lead-notice")).toHaveTextContent("Jonas Weißensteiner: Nicht erschienen gesetzt – Nachrücker: Frida Funke.");
  expect(screen.getByTestId("lead-checkin-gone-r1")).toBeTruthy();
});

test("ohne Nachrücken keine Rückfrage", async () => {
  mockPost.mockResolvedValue({ data: { status: "no_show" } });
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-noshow-r1")).toBeTruthy());
  await act(async () => { await fireEvent.press(screen.getByTestId("lead-checkin-noshow-r1")); });
  expect(alertSpy).not.toHaveBeenCalled();
  expect(mockPost).toHaveBeenCalledWith("/tournaments/t1/registrations/r1/checkin", { status: "no_show" });
});

test("Turnier ist voll: nachfragen, erst „Trotzdem eintragen“ schickt allow_overbooking", async () => {
  mockPost
    .mockRejectedValueOnce({ response: { status: 409, data: { detail: { code: "tournament_full", message: "16 von 16 Plätzen belegt." } } } })
    .mockResolvedValueOnce({ data: { status: "approved" } });
  answer(lead(), board({ rows: [{ ...ROWS[1] }] }));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-undo-r2")).toBeTruthy());
  await act(async () => { await fireEvent.press(screen.getByTestId("lead-checkin-undo-r2")); });
  expect(alertSpy).toHaveBeenCalledWith("Turnier ist voll.", "16 von 16 Plätzen belegt.", expect.any(Array));
  await pressAlert("Trotzdem eintragen");
  expect(mockPost).toHaveBeenLastCalledWith("/tournaments/t1/registrations/r2/checkin", { status: "approved", allow_overbooking: true });
});

test("ausstehend: „Erst freigeben“ öffnet die Turnierverwaltung im Web statt abzuhaken", async () => {
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-approve-r3")).toBeTruthy());
  expect(screen.queryByTestId("lead-checkin-here-r3")).toBeNull();
  await fireEvent.press(screen.getByTestId("lead-checkin-approve-r3"));
  expect(open).toHaveBeenCalledWith(expect.stringMatching(/\/admin\/tournaments\/t1\?tab=participants$/));
  expect(mockPost).not.toHaveBeenCalled();
  open.mockRestore();
});

test("Suche findet ß wie ss und Akzente, Filter zählen mit", async () => {
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-search")).toBeTruthy());
  await fireEvent.changeText(screen.getByTestId("lead-checkin-search"), "weissen");
  expect(screen.getByTestId("lead-checkin-row-r1")).toBeTruthy();
  expect(screen.queryByTestId("lead-checkin-row-r2")).toBeNull();
  await fireEvent.changeText(screen.getByTestId("lead-checkin-search"), "zoe");
  expect(screen.getByTestId("lead-checkin-row-r4")).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId("lead-checkin-search"), "niemand");
  expect(screen.getByTestId("lead-checkin-nobody")).toHaveTextContent("Niemand passt zu „niemand“.");
  await fireEvent.changeText(screen.getByTestId("lead-checkin-search"), "");
  await fireEvent.press(screen.getByText("Da (1)"));
  expect(screen.getByTestId("lead-checkin-row-r2")).toBeTruthy();
  expect(screen.queryByTestId("lead-checkin-row-r1")).toBeNull();
});

test("ohne Check-in-Recht kein Reiter; online beginnt die Ansicht nicht beim Check-in", async () => {
  answer(lead({ can_check_in: false }));
  const first = await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Ergebnisse")).toBeTruthy());
  expect(screen.queryByText("Check-in")).toBeNull();
  expect(mockGet).not.toHaveBeenCalledWith("/tournaments/fc-cup/lead/checkin");
  await first.unmount();

  answer(lead({ self_checkin: true }), board({ tournament: { id: "t1", slug: "fc-cup", self_checkin: true } }));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Check-in")).toBeTruthy());
  expect(screen.queryByTestId("lead-checkin")).toBeNull();
  await fireEvent.press(screen.getByText("Check-in"));
  await waitFor(() => expect(screen.getByTestId("lead-checkin")).toBeTruthy());
  expect(screen.getByText(/Spieler können auch selbst einchecken/)).toBeTruthy();
});

test("Teams: eine Zeile mit Aufstellung und wer „Ich bin da“ gesagt hat", async () => {
  answer(lead(), board({ team_mode: true, rows: [{
    id: "t9", name: "Rote Löwen", team_tag: "RL", status: "approved", kind: "team", lineup_set: true, members_present: 1,
    members: [{ id: "u1", name: "Anna Adler", role: "starter", leader: true, present: true }, { id: "u2", name: "Ben Biber", role: "substitute", present: false }],
  }] }));
  await render(<TournamentLeadScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-members-t9")).toBeTruthy());
  expect(screen.getByTestId("lead-checkin-row-t9")).toHaveTextContent(/\[RL\] Rote Löwen/);
  expect(screen.getByTestId("lead-checkin-members-t9")).toHaveTextContent(/Aufstellung · 1 von 2 sagen „Ich bin da“/);
  expect(screen.getByText("Spielt")).toBeTruthy();
  expect(screen.getByText("Ersatz")).toBeTruthy();
  expect(screen.getByText("Anna Adler (Leitung)")).toBeTruthy();
});

import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { FastLapDetailScreen } from "./FastLapDetailScreen";

// Fast Lap vor Ort in der App (#1637): „Am Start / Als Nächstes“ für alle, für die Leitung Starten und Nächster, dazu
// die Schnelleingabe mit großem Ziffernblock und „Eintragen & nächster Fahrer“ - wie die Website (#1585). Erfundene Daten.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args) },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: null }) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("../../components/AddToCalendarButton", () => ({ AddToCalendarButton: () => null }));
const mockVibrate = jest.fn();
jest.mock("../../lib/vibration", () => ({ ...jest.requireActual("../../lib/vibration"), vibrateImpact: () => mockVibrate() }));

const route = { params: { id: "hotlap" } };
const CHALLENGE = {
  id: "c1", slug: "hotlap", title: "Spielberg Hotlap", status: "active", start_date: "2099-06-01T10:00:00Z", end_date: "2099-06-30T20:00:00Z",
  tracks: [{ id: "tr1", name: "Spielberg" }], participant_count: 0, allow_club_reference_times: false,
};
const LEAD_QUEUE = {
  challenge_id: "c1",
  max_attempts: 3,
  on_track: [{ id: "q1", state: "on_track", track_id: "tr1", station: "Simulator 1", guest_id: "g1", is_guest: true, display_name: "Gast Lena", attempts_used: 1 }],
  next: [{ id: "q2", state: "waiting", track_id: "tr1", station: null, user_id: "u2", display_name: "Max Fahrer", attempts_used: 0 }],
  stations: ["Simulator 1"],
};
const PUBLIC_QUEUE = {
  challenge_id: "c1",
  max_attempts: 3,
  on_track: [{ id: "q1", state: "on_track", station: "Simulator 1", display_name: "Gast Lena", attempts_used: 1, position: 1 }],
  next: [{ id: "q2", state: "waiting", station: null, display_name: "Max Fahrer", attempts_used: 0, position: 1 }],
};

function answer({ manage, queue }: { manage: boolean; queue: unknown }) {
  mockGet.mockImplementation((path: string) => {
    if (path === "/f1/challenges/hotlap") return Promise.resolve({ data: { ...CHALLENGE, can_manage_times: manage } });
    if (path.endsWith("/leaderboard")) return Promise.resolve({ data: { entries: [], track: { id: "tr1", name: "Spielberg" }, max_attempts: 3 } });
    if (path.endsWith("/queue")) return Promise.resolve({ data: queue });
    return Promise.resolve({ data: [] });
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  mockPost.mockResolvedValue({ data: { id: "lap-1" } });
});

test("alle sehen „Am Start / Als Nächstes“ der Strecke - ohne Knöpfe der Leitung", async () => {
  answer({ manage: false, queue: PUBLIC_QUEUE });
  await render(<FastLapDetailScreen route={route} />);
  await waitFor(() => expect(screen.getByTestId("fastlap-queue")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/f1/challenges/c1/queue", { params: { track_id: "tr1" } });
  expect(screen.getByText("Gast Lena")).toBeTruthy();
  expect(screen.getByText("Simulator 1 · Versuch 2 von 3")).toBeTruthy();
  expect(screen.getByText("Max Fahrer")).toBeTruthy();
  expect(screen.queryByTestId("fastlap-queue-next-q1")).toBeNull();
  expect(screen.queryByTestId("fastlap-queue-start-q2")).toBeNull();
  expect(screen.queryByTestId("fastlap-keypad")).toBeNull();
});

test("leere Liste und ältere Server: für Zuschauer keine Karte", async () => {
  answer({ manage: false, queue: [] });
  await render(<FastLapDetailScreen route={route} />);
  await waitFor(() => expect(screen.getByText("Spielberg Hotlap")).toBeTruthy());
  expect(screen.queryByTestId("fastlap-queue")).toBeNull();
});

test("Leitung: Ziffernblock tippt die Zeit, „Eintragen & nächster Fahrer“ trägt für den Gast ein und holt den Nächsten", async () => {
  answer({ manage: true, queue: LEAD_QUEUE });
  mockPost.mockImplementation((path: string) => Promise.resolve({ data: path.endsWith("/queue/next") ? { ...LEAD_QUEUE.next[0], state: "on_track", station: "Simulator 1" } : { id: "lap-1" } }));
  await render(<FastLapDetailScreen route={route} />);
  await waitFor(() => expect(screen.getByTestId("fastlap-quick-ontrack")).toBeTruthy());
  await fireEvent.press(screen.getByText("Gast Lena · Simulator 1"));
  expect(screen.getByTestId("fastlap-quick-attempt")).toHaveTextContent("Versuch 2 von 3");
  for (const key of ["1", "colon", "2", "4", "comma", "5", "8", "7"]) await fireEvent.press(screen.getByTestId(`fastlap-key-${key}`));
  expect(screen.getByTestId("fastlap-time-input").props.value).toBe("1:24,587");
  expect(screen.getByTestId("fastlap-time-preview")).toHaveTextContent("= 1:24,587");
  await fireEvent.press(screen.getByTestId("fastlap-save-next"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/f1/challenges/c1/times", expect.objectContaining({ guest_id: "g1", track_id: "tr1", time_ms: 84587 })));
  const lap = mockPost.mock.calls.find(([path]) => path === "/f1/challenges/c1/times")?.[1] as Record<string, unknown>;
  expect(lap.user_id).toBeUndefined();
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/f1/challenges/c1/queue/next", { done_id: "q1", station: "Simulator 1", track_id: "tr1" }));
  expect(mockVibrate).toHaveBeenCalled();
  // Der Nächste ist gleich gewählt - die nächste Zeit geht an ihn.
  await waitFor(() => expect(screen.getAllByText("Max Fahrer")).toHaveLength(2));
});

test("Leitung: Löschen und Leeren am Ziffernblock, Starten aus der Liste mit leichtem Stoß", async () => {
  answer({ manage: true, queue: LEAD_QUEUE });
  mockPost.mockResolvedValue({ data: { ok: true } });
  await render(<FastLapDetailScreen route={route} />);
  await waitFor(() => expect(screen.getByTestId("fastlap-keypad")).toBeTruthy());
  for (const key of ["9", "0", "back"]) await fireEvent.press(screen.getByTestId(`fastlap-key-${key}`));
  expect(screen.getByTestId("fastlap-time-input").props.value).toBe("9");
  await fireEvent.press(screen.getByTestId("fastlap-key-clear"));
  expect(screen.getByTestId("fastlap-time-input").props.value).toBe("");
  await fireEvent.press(screen.getByTestId("fastlap-queue-start-q2"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/f1/queue/q2/start", { station: null }));
  expect(mockVibrate).toHaveBeenCalledTimes(1);
});

test("Leitung: drei Zeiten hintereinander mit „Eintragen & nächster Fahrer“ - jede geht an den Fahrer am Start", async () => {
  // Die Liste verhält sich wie der Server: „Nächster“ nimmt den Fertigen heraus und holt den Ersten der Wartenden.
  const rows = [
    { id: "q1", state: "on_track", track_id: "tr1", station: "Simulator 1", guest_id: "g1", is_guest: true, display_name: "Gast Lena", attempts_used: 0 },
    { id: "q2", state: "waiting", track_id: "tr1", station: null, user_id: "u2", display_name: "Max Fahrer", attempts_used: 0 },
    { id: "q3", state: "waiting", track_id: "tr1", station: null, user_id: "u3", display_name: "Ida Fahrerin", attempts_used: 0 },
  ];
  const current = () => ({ challenge_id: "c1", max_attempts: 3, on_track: rows.filter((row) => row.state === "on_track"), next: rows.filter((row) => row.state === "waiting"), stations: ["Simulator 1"] });
  mockGet.mockImplementation((path: string) => {
    if (path === "/f1/challenges/hotlap") return Promise.resolve({ data: { ...CHALLENGE, can_manage_times: true } });
    if (path.endsWith("/leaderboard")) return Promise.resolve({ data: { entries: [], track: { id: "tr1", name: "Spielberg" }, max_attempts: 3 } });
    if (path.endsWith("/queue")) return Promise.resolve({ data: current() });
    return Promise.resolve({ data: [] });
  });
  mockPost.mockImplementation((path: string, body: { done_id?: string | null; station?: string | null }) => {
    if (!path.endsWith("/queue/next")) return Promise.resolve({ data: { id: "lap" } });
    const done = rows.findIndex((row) => row.id === body.done_id);
    if (done >= 0) rows.splice(done, 1);
    const following = rows.find((row) => row.state === "waiting");
    if (following) Object.assign(following, { state: "on_track", station: body.station });
    return Promise.resolve({ data: following || null });
  });
  await render(<FastLapDetailScreen route={route} />);
  await waitFor(() => expect(screen.getByText("Gast Lena · Simulator 1")).toBeTruthy());
  await fireEvent.press(screen.getByText("Gast Lena · Simulator 1"));

  const laps = [["8", "4", "comma", "5", "8", "7"], ["8", "5", "comma", "1"], ["9", "0"]];
  for (const [round, keys] of laps.entries()) {
    await waitFor(() => expect(screen.getByTestId("fastlap-quick-attempt")).toHaveTextContent("Versuch 1 von 3"));
    for (const key of keys) await fireEvent.press(screen.getByTestId(`fastlap-key-${key}`));
    await fireEvent.press(screen.getByTestId("fastlap-save-next"));
    await waitFor(() => expect(mockPost.mock.calls.filter(([path]) => path.endsWith("/queue/next"))).toHaveLength(round + 1));
    await waitFor(() => expect(screen.getByTestId("fastlap-time-input").props.value).toBe(""));
  }

  const times = mockPost.mock.calls.filter(([path]) => path === "/f1/challenges/c1/times").map(([, body]) => body as Record<string, unknown>);
  expect(times.map((body) => [body.guest_id ?? body.user_id, body.time_ms])).toEqual([["g1", 84587], ["u2", 85100], ["u3", 90000]]);
  expect(mockPost.mock.calls.filter(([path]) => path.endsWith("/queue/next")).map(([, body]) => body)).toEqual([
    { done_id: "q1", station: "Simulator 1", track_id: "tr1" },
    { done_id: "q2", station: "Simulator 1", track_id: "tr1" },
    { done_id: "q3", station: "Simulator 1", track_id: "tr1" },
  ]);
  await waitFor(() => expect(screen.getByText("Niemand am Start.")).toBeTruthy());
});

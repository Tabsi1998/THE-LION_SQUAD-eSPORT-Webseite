import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { MatchDetailScreen } from "./MatchDetailScreen";

// Nach dem Liga-Spiel in der App (#2590): die gespielten Maps stehen an der Matchseite, Captain oder Vertreter tragen die fehlende
// Aufstellung nach (PUT /matches/{id}/lineups) - wie im Web (MatchPage.jsx). Erfundene Namen.

const mockGet = jest.fn();
const mockPost = jest.fn();
const mockPut = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args), put: (...args: unknown[]) => mockPut(...args), patch: jest.fn() },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
  resolveMediaUrl: (url: string) => url,
}));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u1", username: "neon" } }) }));
jest.mock("../../live", () => ({ isGuestUser: () => false }));
jest.mock("../../lib/chats", () => ({ markChatRead: jest.fn(async () => undefined) }));
jest.mock("../../lib/cache", () => ({ ...jest.requireActual("../../lib/cache"), invalidateCache: jest.fn(async () => undefined) }));
jest.mock("../../realtime/LiveChangesProvider", () => ({ useLiveRefresh: () => undefined }));
jest.mock("../../components/CommendButton", () => ({ CommendButton: () => null }));
jest.mock("../../components/ChatStickers", () => ({ MessageSticker: () => null, StickerButton: () => null, StickerPicker: () => null }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("react-native-safe-area-context", () => ({ ...jest.requireActual("react-native-safe-area-context"), useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("expo-image-picker", () => ({
  launchImageLibraryAsync: jest.fn(async () => ({ canceled: true, assets: [] })),
  launchCameraAsync: jest.fn(async () => ({ canceled: true, assets: [] })),
  requestCameraPermissionsAsync: jest.fn(async () => ({ granted: true })),
}));
jest.mock("react-native-keyboard-controller", () => {
  const { View } = jest.requireActual("react-native");
  return { KeyboardAvoidingView: View };
});
jest.mock("@react-navigation/native", () => {
  const { useEffect } = jest.requireActual("react");
  return {
    ...jest.requireActual("@react-navigation/native"),
    useFocusEffect: (effect: () => void) => useEffect(() => effect(), [effect]),
    useIsFocused: () => true,
  };
});

const navigation = { navigate: jest.fn() } as never;
const route = { key: "m", name: "MatchDetail", params: { id: "m1" } } as never;

const SIDES = [{ registration_id: "r1", name: "Löwen · Rudel A" }, { registration_id: "r2", name: "Falken · Horst" }];
const HOUR = 60 * 60 * 1000;
const GAMES = [
  { position: 1, map_name: "Hafen", mode_label: "Stellung", winner_registration_id: "r1", scores: { r1: 250, r2: 120 },
    lineups: { r2: [{ id: "g1", name: "Gina" }] } },
];
const LEAGUE = {
  lineup_mode: "per_map", best_of: 1, needed: 1, team_size: 1, sides: SIDES, own_registration_id: "r1",
  roster: [{ id: "p1", name: "Anna" }, { id: "p2", name: "Ben" }], games: GAMES, lineups_missing: ["r1"],
  can_amend_lineup: true, amend_until: new Date(Date.now() + 24 * HOUR).toISOString(),
};
const PAGE = {
  tournament: { id: "t1", slug: "liga", title: "Liga 1 · Staffel A" },
  match: { id: "m1", match_key: "S1", status: "completed", updated_at: "a", slots: [{ slot: 1, registration_id: "r1" }, { slot: 2, registration_id: "r2" }] },
  participants: [{ slot: 1, registration_id: "r1", display_name: "Löwen · Rudel A" }, { slot: 2, registration_id: "r2", display_name: "Falken · Horst" }],
  matchday_label: "Spieltag 1", schedule_proposals: [], collection: "matches_v2", can_act: true,
  can_report_score: false, can_player_report_result: false, can_submit_result: false, can_staff_submit_result: false,
  can_dispute: false, event_mode: "online", result_entry_mode: "player_confirmed", schedule_mode: "player_proposal",
  report_state: { status: "agreed" }, league: LEAGUE,
};

function answer(pages: Array<Record<string, unknown>>) {
  let index = 0;
  mockGet.mockImplementation(async (path: string) => {
    if (path === "/matches/m1/page") return { data: pages[Math.min(index++, pages.length - 1)] };
    return { data: [] };
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  mockPut.mockResolvedValue({ data: {} });
});

test("gespielte Maps an der Matchseite, die eigene Aufstellung nachtragen - danach lädt die Seite den neuen Stand", async () => {
  const after = { ...PAGE, match: { ...PAGE.match, updated_at: "b" },
    league: { ...LEAGUE, lineups_missing: [], games: [{ ...GAMES[0], lineups: { ...GAMES[0].lineups, r1: [{ id: "p2", name: "Ben" }] } }] } };
  answer([PAGE, after]);
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-league-games")).toBeTruthy());
  expect(screen.getByTestId("league-games-1-r1")).toHaveTextContent(/Aufstellung fehlt noch/);
  expect(screen.getByTestId("league-games-1-r2")).toHaveTextContent(/Gina/);
  await fireEvent.press(screen.getByTestId("league-amend-lineup-1-p2"));
  await fireEvent.press(screen.getByTestId("league-amend-save"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/matches/m1/lineups", { games: [{ position: 1, lineup: ["p2"] }] }));
  await waitFor(() => expect(screen.getByText("Aufstellung gespeichert.")).toBeTruthy());
  await waitFor(() => expect(screen.getByTestId("league-games-1-r1")).toHaveTextContent(/Ben/));
  expect(screen.getByTestId("league-lineup-amend")).toHaveTextContent(/Aufstellung ändern/);
});

test("Fehler vom Server steht oben, die Auswahl bleibt", async () => {
  mockPut.mockRejectedValue(new Error("Die Frist zum Nachtragen ist vorbei."));
  answer([PAGE]);
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-league-games")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("league-amend-lineup-1-p1"));
  await fireEvent.press(screen.getByTestId("league-amend-save"));
  await waitFor(() => expect(screen.getByText("Die Frist zum Nachtragen ist vorbei.")).toBeTruthy());
  expect(screen.getByTestId("league-amend-lineup-1-count")).toHaveTextContent("1/1");
});

test("Spiel ohne gespielte Maps (vor dem Ergebnis): keine Karte „Maps“", async () => {
  answer([{ ...PAGE, league: { ...LEAGUE, games: [] } }]);
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-headline")).toBeTruthy());
  expect(screen.queryByTestId("match-league-games")).toBeNull();
});

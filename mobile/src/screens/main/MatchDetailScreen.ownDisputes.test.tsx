import React from "react";
import { render, screen } from "@testing-library/react-native";
import { MatchDetailScreen } from "./MatchDetailScreen";

// „Deine Meldung – Entscheidung“ (#2173, #2124 TP4): wer ein Problem gemeldet hat, sieht auf der Matchseite, was die Leitung
// entschieden hat - wie im Web (OwnDisputes.jsx). Fremde Meldungen und Liga-Verfahren erscheinen hier nicht. Erfundene Namen.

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

function page(disputes: unknown[], extra: Record<string, unknown> = {}) {
  return {
    tournament: { id: "t1", slug: "cup", title: "Winter-Cup" },
    match: { id: "m1", match_key: "S1", status: "completed", updated_at: "a", disputes,
      slots: [{ slot: 1, registration_id: "r1" }, { slot: 2, registration_id: "r2" }] },
    participants: [{ slot: 1, registration_id: "r1", display_name: "Löwen" }, { slot: 2, registration_id: "r2", display_name: "Falken" }],
    schedule_proposals: [], collection: "matches_v2", can_act: true,
    can_report_score: false, can_player_report_result: false, can_submit_result: false, can_staff_submit_result: false,
    can_dispute: false, event_mode: "online", result_entry_mode: "player_confirmed", schedule_mode: "fixed_by_staff",
    report_state: { status: "agreed" },
    ...extra,
  };
}

function answer(data: Record<string, unknown>) {
  mockGet.mockImplementation(async (path: string) => (path === "/matches/m1/page" ? { data } : { data: [] }));
}

beforeEach(() => {
  jest.clearAllMocks();
});

test("entschiedene eigene Meldung zeigt Grund, Entscheidung und Begründung", async () => {
  answer(page([
    { at: "2026-12-01T10:00:00Z", user_id: "u1", category: "wrong_result", reason: "Stand vertauscht",
      resolved_at: "2026-12-01T12:00:00Z", decision: "keep", decision_note: "Das Foto zeigt den gemeldeten Stand." },
    { at: "2026-12-01T11:00:00Z", user_id: "u9", category: "other", reason: "Fremde Meldung" },
    { at: "2026-12-01T11:30:00Z" },
  ]));
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  expect(await screen.findByText("Entschieden: Das Ergebnis bleibt.")).toBeTruthy();
  expect(screen.getByText("„Stand vertauscht“")).toBeTruthy();
  expect(screen.getByText("Begründung: Das Foto zeigt den gemeldeten Stand.")).toBeTruthy();
  expect(screen.getByText(/^Deine Meldung · Falsches Ergebnis/)).toBeTruthy();
  expect(screen.getAllByTestId("match-own-dispute")).toHaveLength(1);
  expect(screen.queryByText("„Fremde Meldung“")).toBeNull();
});

test("offene Meldung in der Liga: die Liga-Leitung prüft, ein Liga-Verfahren steht nicht doppelt da", async () => {
  answer(page([
    { at: "2026-12-01T10:00:00Z", user_id: "u1", category: "technical", reason: "Server abgestürzt" },
    { at: "2026-12-01T10:30:00Z", user_id: "u1", kind: "protest", id: "p1", state: "open" },
  ], { league: { sides: [], games: [] }, in_dispute: true }));
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  expect(await screen.findByText("Die Liga-Leitung prüft deine Meldung.")).toBeTruthy();
  expect(screen.getAllByTestId("match-own-dispute")).toHaveLength(1);
  expect(screen.queryByTestId("match-own-dispute-note")).toBeNull();
});

test("ohne eigene Meldung kein Kasten", async () => {
  answer(page([{ at: "2026-12-01T10:00:00Z" }]));
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  expect((await screen.findAllByText(/Löwen/)).length).toBeGreaterThan(0);
  expect(screen.queryByTestId("match-own-dispute")).toBeNull();
});

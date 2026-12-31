import React from "react";
import { NavigationContext } from "@react-navigation/native";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { LEVEL_TOPIC_KEYS, levelPatch, type NotificationLevel } from "../../lib/notificationLevels";
import { followableGames, toggleFollowed } from "../../lib/followedGames";
import { GruppenEinstellungen } from "./SettingsScreen";

// Neue Turniere (#3298): In den Einstellungen → Benachrichtigungen dieselbe Auswahl wie im Web (Profil → Gaming):
// „Benachrichtige mich bei neuen Turnieren für …“ aus dem Spielekatalog. Ein Tipp wählt, gespeichert wird `followed_game_ids`.

const mockUser: { value: Record<string, unknown> | null } = { value: null };
jest.mock("../../auth/AuthContext", () => ({
  useAuth: () => ({ user: mockUser.value, logout: jest.fn(), refreshMe: jest.fn(async () => undefined) }),
}));
jest.mock("../../live", () => ({ isGuestUser: (user: unknown) => !user }));
const mockGet = jest.fn();
const mockPatch = jest.fn(async (_path?: string, body?: Record<string, unknown>, _config?: unknown): Promise<{ data: Record<string, unknown> }> => ({
  data: { ...(mockUser.value || {}), ...(body || {}) },
}));
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), patch: (...args: unknown[]) => mockPatch(...(args as [])), post: jest.fn(), delete: jest.fn() },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));
jest.mock("../../lock/AppLockProvider", () => ({ useAppLock: () => ({ enabled: false, availability: "ready", setEnabled: jest.fn() }) }));
jest.mock("../../components/PasskeysCard", () => ({ PasskeysCard: () => null }));
jest.mock("../../components/BlockedUsersCard", () => ({ BlockedUsersCard: () => null }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../seasons/SeasonStage", () => ({ SeasonBackdropSlot: () => null, appNamesSeason: () => true }));
jest.mock("../../seasons/anchors", () => ({ SeasonPerch: () => null }));
jest.mock("../../navigation/rootNavigation", () => ({ navigateToUrl: () => false }));
jest.mock("../../update/AppUpdateProvider", () => ({ useOptionalAppUpdate: () => ({ openWhatsNew: jest.fn() }) }));

const LEVELS: NotificationLevel[] = [
  { key: "all", label: "Alles", description: "Jedes Thema per Push – nichts verpasst.", modes: Object.fromEntries(LEVEL_TOPIC_KEYS.map((topic) => [topic, "push"])) as NotificationLevel["modes"] },
];
const GAMES = [
  { id: "kart", name: "Mario Kart World" },
  { id: "fc", name: "EA FC 26" },
  { id: "alt", name: "Altes Spiel", status: "archived" },
];

function answer(games: unknown = GAMES) {
  mockGet.mockImplementation((path: string) => {
    if (path === "/games") return Promise.resolve({ data: games });
    if (path === "/users/me/notification-preferences") {
      return Promise.resolve({ data: {
        newsletter_consent: false, preferences: { email: true, push: true, in_app: true, discord: false, ...levelPatch(LEVELS[0]) },
        level: "all", topics: LEVEL_TOPIC_KEYS, levels: LEVELS, quiet_hours: { enabled: false, start: "22:00", end: "07:00" },
        quiet_hours_suggestion: { start: "22:00", end: "07:00" }, quiet_hours_exceptions: [], discord: { linked: false },
      } });
    }
    return Promise.resolve({ data: {} });
  });
}

async function renderSettings() {
  await render(
    <NavigationContext.Provider value={{ navigate: jest.fn() } as never}>
      <GruppenEinstellungen gruppe="benachrichtigungen" />
    </NavigationContext.Provider>,
  );
  await waitFor(() => expect(screen.getByTestId("notification-levels")).toBeTruthy());
}

async function lastPatch() {
  await act(async () => { jest.advanceTimersByTime(800); });
  await act(async () => {});
  const call = mockPatch.mock.calls.at(-1) as unknown as [string, Record<string, any>] | undefined;
  return call?.[1];
}

const selected = (id: string) => screen.getByTestId(id).props.accessibilityState?.selected;

beforeEach(() => {
  jest.clearAllMocks();
  jest.useFakeTimers();
  mockUser.value = { id: "u-1", username: "neonfalke", newsletter_consent: false, notification_preferences: {}, followed_game_ids: [] };
  answer();
});

afterEach(() => {
  jest.useRealTimers();
});

test("die Spiele aus dem Katalog, ohne archivierte; ein Tipp wählt und speichert nur die Spiele", async () => {
  await renderSettings();
  await waitFor(() => expect(screen.getByTestId("settings-followed-games")).toBeTruthy());
  expect(screen.getByText("Benachrichtige mich bei neuen Turnieren für …")).toBeTruthy();
  expect(screen.queryByTestId("settings-followed-game-alt")).toBeNull();
  expect(screen.getByTestId("settings-followed-games-hint")).toHaveTextContent(/Wähl deine Spiele/);
  await fireEvent.press(screen.getByTestId("settings-followed-game-fc"));
  expect(selected("settings-followed-game-fc")).toBe(true);
  expect(await lastPatch()).toEqual({ followed_game_ids: ["fc"] });
});

test("schon gewählte Spiele sind markiert und lassen sich abwählen - auch ein inzwischen archiviertes", async () => {
  mockUser.value = { ...mockUser.value, followed_game_ids: ["fc", "alt"] };
  await renderSettings();
  await waitFor(() => expect(screen.getByTestId("settings-followed-game-alt")).toBeTruthy());
  expect(selected("settings-followed-game-fc")).toBe(true);
  expect(selected("settings-followed-game-kart")).toBe(false);
  expect(screen.getByTestId("settings-followed-games-hint")).toHaveTextContent(/„Neue Turniere“/);
  await fireEvent.press(screen.getByTestId("settings-followed-game-alt"));
  expect(await lastPatch()).toEqual({ followed_game_ids: ["fc"] });
});

test("ohne Spielekatalog keine Karte", async () => {
  answer([]);
  await renderSettings();
  expect(screen.queryByTestId("settings-followed-games")).toBeNull();
});

test("die Regeln der Auswahl wie im Web", () => {
  expect(followableGames(GAMES, []).map((option) => option.label)).toEqual(["EA FC 26", "Mario Kart World"]);
  expect(followableGames(GAMES, ["alt"]).map((option) => option.label)).toContain("Altes Spiel – archiviert");
  expect(toggleFollowed(["fc"], "kart")).toEqual(["fc", "kart"]);
  expect(toggleFollowed(["fc", "kart"], "fc")).toEqual(["kart"]);
  expect(toggleFollowed(undefined, "fc")).toEqual(["fc"]);
});

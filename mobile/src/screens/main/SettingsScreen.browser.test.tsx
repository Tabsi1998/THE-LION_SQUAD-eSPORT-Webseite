import React from "react";
import { NavigationContext } from "@react-navigation/native";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { LEVEL_TOPIC_KEYS, NOTIFICATION_TOPICS, levelPatch, type NotificationLevel } from "../../lib/notificationLevels";
import { GruppenEinstellungen } from "./SettingsScreen";

// Seit Mein Bereich (#2059) die Gruppe Benachrichtigungen.
function SettingsScreen() {
  return <GruppenEinstellungen gruppe="benachrichtigungen" />;
}

// Kanal „Browser“ (#1163, #2393 Teil 3): wie im Web steht er nur da, wenn der Server Browser-Benachrichtigungen
// eingerichtet hat (GET /web-push/config) - unter „Weitere Wege“ als Hauptschalter, in der älteren Ansicht auch je Thema
// (ohne eigenen Wert gilt Push). Den Browser anmelden geht nur auf der Website.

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

const PUSHED: Record<string, string[]> = {
  all: LEVEL_TOPIC_KEYS,
  important: ["match_reminders", "tournament_updates", "billing_updates", "membership_updates", "community_messages", "helper_shifts"],
  few: ["match_reminders", "billing_updates"],
};
const LEVELS: NotificationLevel[] = [
  { key: "all", label: "Alles", description: "Jedes Thema per Push – nichts verpasst." },
  { key: "important", label: "Wichtiges", description: "Spiele, Turniere, Rechnungen, Mitgliedschaft, Nachrichten an dich und Helferdienste per Push. Der Rest liegt in der Glocke." },
  { key: "few", label: "Wenig", description: "Nur Spiele und Aufrufe sowie Rechnungen per Push. Alles andere liegt in der Glocke." },
].map((level) => ({ ...level, modes: Object.fromEntries(LEVEL_TOPIC_KEYS.map((topic) => [topic, PUSHED[level.key].includes(topic) ? "push" : "app"])) as NotificationLevel["modes"] }));
const EXCEPTIONS = [
  "Aufruf zu deinem Spiel und „Match startet jetzt“",
  "Liga: Check-in offen und Veto – ihr seid am Zug, für dein eigenes Spiel",
  "Für die Turnierleitung: „Braucht Aufmerksamkeit“, solange dein Turnier läuft",
];

function serverAnswer(patch: Record<string, unknown> = {}) {
  return {
    newsletter_consent: true,
    preferences: { email: true, push: true, in_app: true, discord: false, ...levelPatch(LEVELS[0]) },
    level: "all",
    topics: LEVEL_TOPIC_KEYS,
    levels: LEVELS,
    quiet_hours: { enabled: false, start: "22:00", end: "07:00" },
    quiet_hours_suggestion: { start: "22:00", end: "07:00" },
    quiet_hours_exceptions: EXCEPTIONS,
    discord: { linked: false },
    ...patch,
  };
}

function answerWith(data: unknown, webPush: unknown = { enabled: true, public_key: "oeffentlicher-schluessel", subscriptions: 1 }) {
  mockGet.mockImplementation((path: string) => {
    if (path === "/web-push/config") return webPush instanceof Error ? Promise.reject(webPush) : Promise.resolve({ data: webPush });
    return Promise.resolve({ data: path === "/users/me/notification-preferences" ? data : [] });
  });
}

async function renderSettings(ready = "notification-levels") {
  const view = await render(
    <NavigationContext.Provider value={{ navigate: jest.fn() } as never}>
      <SettingsScreen />
    </NavigationContext.Provider>,
  );
  await waitFor(() => expect(screen.getByTestId(ready)).toBeTruthy());
  await act(async () => {});
  return view;
}

/** Wartet den Autosave ab und gibt den letzten PATCH zurück. */
async function lastPatch() {
  await act(async () => { jest.advanceTimersByTime(800); });
  await act(async () => {});
  const call = mockPatch.mock.calls.at(-1) as unknown as [string, Record<string, any>] | undefined;
  return call?.[1];
}

const checked = (id: string) => screen.getByTestId(id).props.accessibilityState?.checked;

beforeEach(() => {
  jest.clearAllMocks();
  jest.useFakeTimers();
  mockUser.value = { id: "u-1", username: "neonfalke", privacy_public_profile: true, dm_privacy: "everyone", newsletter_consent: true, notification_preferences: {} };
  answerWith(serverAnswer());
});

afterEach(() => {
  jest.useRealTimers();
});

test("Server mit Browser-Benachrichtigungen: „Browser“ unter „Weitere Wege“, Abschalten speichert browser: false", async () => {
  await renderSettings();
  expect(mockGet).toHaveBeenCalledWith("/web-push/config");
  await fireEvent.press(screen.getByTestId("notification-more-ways"));
  const row = screen.getByTestId("notification-channel-browser");
  expect(row).toHaveTextContent(/Browser/);
  expect(row).toHaveTextContent(/lionsquad\.at/);
  await fireEvent(within(row).getByLabelText("Browser"), "valueChange", false);
  const payload = await lastPatch();
  expect(payload?.notification_preferences).toEqual(expect.objectContaining({ browser: false }));
});

test("ohne eingerichtete Browser-Benachrichtigungen (oder ohne Antwort) kein Kanal „Browser“", async () => {
  answerWith(serverAnswer(), { enabled: false });
  const first = await renderSettings();
  await fireEvent.press(screen.getByTestId("notification-more-ways"));
  expect(screen.getByTestId("notification-channel-push")).toBeTruthy();
  expect(screen.queryByTestId("notification-channel-browser")).toBeNull();
  await first.unmount();

  // Ein älterer Server kennt /web-push/config nicht: kein Kanal, die Einstellungen laden trotzdem.
  answerWith(serverAnswer(), new Error("404"));
  await renderSettings();
  await fireEvent.press(screen.getByTestId("notification-more-ways"));
  expect(screen.queryByTestId("notification-channel-browser")).toBeNull();
});

test("ältere Ansicht: „Browser“ je Thema folgt ohne eigenen Wert dem Push-Wert", async () => {
  // Ein Server ohne Stufen antwortet nur mit den Schaltern - hier Push je Thema überall aus, nur Erfolge mit eigenem Browser-Wert.
  const pushOff = Object.fromEntries(NOTIFICATION_TOPICS.map((topic) => [`push:${topic.k}`, false]));
  answerWith({ email: true, push: true, in_app: true, browser: true, ...pushOff, "browser:achievements": true });
  await renderSettings("notification-legacy");
  await fireEvent.press(screen.getByTestId("settings-topics-toggle"));
  expect(screen.getByLabelText("Browser").props.value).toBe(true);
  // Die Schalter je Thema: das Feld „Browser“ mit seinem Schalter daneben.
  const perTopic = screen.getAllByText("Browser")
    .map((label) => (label.parent ? within(label.parent).queryAllByRole("switch") : []))
    .filter((switches) => switches.length === 1)
    .map(([node]) => node);
  expect(perTopic.length).toBeGreaterThan(1);
  // Genau ein Thema (Erfolge) hat Browser an, alle anderen folgen Push (aus).
  expect(perTopic.filter((node) => node.props.value === true)).toHaveLength(1);
});

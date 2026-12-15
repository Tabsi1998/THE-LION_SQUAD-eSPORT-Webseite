import React from "react";
import { NavigationContext } from "@react-navigation/native";
import { AppState } from "react-native";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { GUEST_SETTINGS_SECTIONS, GruppenEinstellungen, SETTINGS_SECTIONS, type SettingsGruppe } from "./SettingsScreen";

// Die Einstellungen in Mein Bereich (#2059, #1677, früher eine Seite hinter dem Zahnrad #1146): Benachrichtigungen, Konto &
// Sicherheit und Datenschutz - je Gruppe ihre Abschnitte in fester Reihenfolge wie im Web. Gäste sehen nur Darstellung und
// Über die App. Schalter speichern von selbst. Die Tests legen die drei Gruppen untereinander - jede mit ihrer Warteschlange.
const ALLE: SettingsGruppe[] = ["benachrichtigungen", "datenschutz", "konto"];
function SettingsScreen({ gruppen = ALLE }: { gruppen?: SettingsGruppe[] }) {
  return <>{gruppen.map((gruppe) => <GruppenEinstellungen key={gruppe} gruppe={gruppe} />)}</>;
}

const mockUser: { value: Record<string, unknown> | null } = { value: null };
const mockLogout = jest.fn(async () => undefined);
jest.mock("../../auth/AuthContext", () => ({
  useAuth: () => ({ user: mockUser.value, logout: mockLogout, refreshMe: jest.fn(async () => undefined) }),
}));
jest.mock("../../live", () => ({ isGuestUser: (user: unknown) => !user }));
const mockGet = jest.fn();
// Der Server antwortet mit dem ganzen Konto - wie /users/me.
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
const mockWhatsNew = jest.fn();
jest.mock("../../update/AppUpdateProvider", () => ({ useOptionalAppUpdate: () => ({ openWhatsNew: mockWhatsNew }) }));

const navigate = jest.fn();
const navigation = { navigate } as never;

function renderSettings() {
  return render(
    <NavigationContext.Provider value={navigation}>
      <SettingsScreen />
    </NavigationContext.Provider>,
  );
}

const TEST_IDS: Record<string, string> = {
  Darstellung: "settings-group-appearance",
  Benachrichtigungen: "settings-group-notifications",
  Sicherheit: "settings-group-security",
  Sichtbarkeit: "settings-group-privacy",
  Einwilligungen: "settings-group-consents",
  Kalender: "settings-group-calendar",
  Abmelden: "settings-group-account",
  "Über die App": "settings-group-about",
};

beforeEach(() => {
  jest.clearAllMocks();
  jest.useRealTimers();
  mockUser.value = { id: "u-1", username: "neonfalke", privacy_public_profile: true, dm_privacy: "everyone", notification_preferences: {} };
  mockGet.mockImplementation((path: string) => Promise.resolve({ data: path === "/auth/sessions" ? [] : { preferences: {}, discord: { linked: false } } }));
});

test("angemeldet: je Gruppe ihre Abschnitte in fester Reihenfolge - wie im Web", async () => {
  expect(SETTINGS_SECTIONS).toEqual({
    benachrichtigungen: ["Benachrichtigungen"],
    konto: ["Sicherheit", "Darstellung", "Kalender", "Über die App", "Abmelden"],
    datenschutz: ["Sichtbarkeit", "Einwilligungen", "Daten herunterladen", "Konto löschen"],
  });
  for (const gruppe of ALLE) {
    const view = await render(
      <NavigationContext.Provider value={navigation}>
        <SettingsScreen gruppen={[gruppe]} />
      </NavigationContext.Provider>,
    );
    const shown = screen.getAllByRole("header").map((node) => String(node.props.children));
    expect([gruppe, shown]).toEqual([gruppe, SETTINGS_SECTIONS[gruppe]]);
    await view.unmount();
  }
  await renderSettings();
  for (const id of Object.values(TEST_IDS)) expect(screen.getByTestId(id)).toBeTruthy();
  // Die Deko steht nur hier (Konto & Sicherheit → Darstellung).
  expect(screen.getByTestId("season-deco-setting")).toBeTruthy();
  // Was andere Gruppen tragen, steht nicht mehr hier: Profil bearbeiten (Profil), Mitgliedschaft, Rechnungen.
  expect(screen.queryByTestId("settings-edit-profile")).toBeNull();
});

// Geräteprobe vor 1.4.0: die Überschriften stehen über den Karten - der oberste Schalter einer Karte bekam trotzdem
// seine Trennlinie und stand unter einem leeren Strich. Zwischen zwei Schaltern bleibt die Linie.
test("der oberste Schalter einer Karte hat keine Trennlinie über sich, die folgenden schon", async () => {
  await renderSettings();
  for (const id of ["settings-toggle-newsletter", "settings-toggle-app-lock", "settings-toggle-public-profile"]) {
    expect(screen.getByTestId(id)).toHaveStyle({ borderTopWidth: 0, paddingTop: 0 });
  }
  expect(screen.getByTestId("settings-toggle-achievements-public")).toHaveStyle({ borderTopWidth: 1 });
});

test("Gast: nur Darstellung und Über die App", async () => {
  mockUser.value = null;
  await renderSettings();
  expect(screen.getAllByRole("header").map((node) => String(node.props.children))).toEqual([...GUEST_SETTINGS_SECTIONS]);
  expect(mockGet).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId("more-whats-new"));
  expect(mockWhatsNew).toHaveBeenCalledTimes(1);
  // FAQ (#2449): unter Über die App - auch für Gäste.
  await fireEvent.press(screen.getByTestId("settings-faq"));
  expect(navigate).toHaveBeenCalledWith("Faq");
});

test("Schalter speichern von selbst - nur die Einstellungen, nicht das ganze Profil", async () => {
  jest.useFakeTimers();
  await renderSettings();
  await fireEvent(screen.getByLabelText("Öffentliches Profil"), "valueChange", false);
  await act(async () => {
    jest.advanceTimersByTime(800);
  });
  jest.useRealTimers();
  await waitFor(() => expect(mockPatch).toHaveBeenCalledTimes(1));
  const [path, payload] = mockPatch.mock.calls[0] as unknown as [string, Record<string, unknown>];
  expect(path).toBe("/users/me");
  expect(payload.privacy_public_profile).toBe(false);
  expect(payload).not.toHaveProperty("display_name");
});

// Speicher-Warteschlange (#1061): höchstens ein PATCH gleichzeitig, keine ältere Antwort über einen neueren Stand,
// nichts ins falsche Konto, und ein Fehler lässt die Schalterstellung stehen - mit „Erneut versuchen“.
function deferPatch() {
  const call: { resolve: (data: Record<string, unknown>) => void } = { resolve: () => {} };
  mockPatch.mockImplementationOnce(() => new Promise((resolve) => { call.resolve = (data) => resolve({ data }); }));
  return call;
}

test("ein zweiter Schalter während des Speicherns wartet - nie zwei PATCH gleichzeitig", async () => {
  jest.useFakeTimers();
  const first = deferPatch();
  await renderSettings();
  await fireEvent(screen.getByLabelText("Öffentliches Profil"), "valueChange", false);
  await act(async () => { jest.advanceTimersByTime(800); });
  expect(mockPatch).toHaveBeenCalledTimes(1);
  const [, firstPayload, firstConfig] = mockPatch.mock.calls[0] as unknown as [string, Record<string, unknown>, { headers: Record<string, string> }];
  expect(firstPayload).toEqual({ privacy_public_profile: false });
  expect(firstConfig.headers["X-Expected-User-Id"]).toBe("u-1");

  await fireEvent(screen.getByLabelText("Twitch im Profil anzeigen"), "valueChange", true);
  await act(async () => { jest.advanceTimersByTime(800); });
  expect(mockPatch).toHaveBeenCalledTimes(1);

  // Der Server kennt nach der ersten Anfrage das private Profil.
  mockPatch.mockImplementationOnce(async (_path, body) => ({ data: { ...mockUser.value, privacy_public_profile: false, ...body } }));
  await act(async () => { first.resolve({ ...mockUser.value, privacy_public_profile: false }); });
  await act(async () => { jest.advanceTimersByTime(10); });
  expect(mockPatch).toHaveBeenCalledTimes(2);
  expect((mockPatch.mock.calls[1] as unknown as [string, Record<string, unknown>])[1]).toEqual({ show_twitch_embed: true });
  expect(screen.getByLabelText("Öffentliches Profil").props.value).toBe(false);
  expect(screen.getByLabelText("Twitch im Profil anzeigen").props.value).toBe(true);
  jest.useRealTimers();
});

// Seit #2444 stehen vor der allerersten Antwort Platzhalter statt Schaltern (der Server entscheidet, welche Ansicht gilt). Die späte
// Antwort trifft deshalb nach einem Kontowechsel auf einen umgeschalteten Kanal - die Ansicht des Servers ist da schon bekannt.
test("eine späte Antwort der Benachrichtigungen überschreibt keinen gerade umgeschalteten Kanal", async () => {
  const prefAnswers: Array<(value: unknown) => void> = [];
  mockGet.mockImplementation((path: string) => (path === "/users/me/notification-preferences"
    ? new Promise((resolve) => { prefAnswers.push(resolve); })
    : Promise.resolve({ data: [] })));
  const view = await renderSettings();
  expect(screen.getByTestId("notification-levels-loading")).toBeTruthy();
  expect(screen.queryByLabelText("Push")).toBeNull();
  await act(async () => { prefAnswers[0]({ data: { preferences: {}, discord: { linked: false } } }); });
  mockUser.value = { id: "u-2", username: "zweites", privacy_public_profile: true, dm_privacy: "everyone", notification_preferences: {} };
  await rerenderSettings(view);
  await fireEvent(screen.getByLabelText("Push"), "valueChange", false);
  await act(async () => { prefAnswers[1]({ data: { preferences: { push: true, email: true, in_app: false }, discord: { linked: false } } }); });
  expect(screen.getByLabelText("Push").props.value).toBe(false);
  // Was nicht umgeschaltet war, kommt vom Server.
  expect(screen.getByLabelText("In-App").props.value).toBe(false);
});

test("Kontowechsel: eine offene Änderung wird nicht ins neue Konto geschrieben", async () => {
  jest.useFakeTimers();
  const view = await renderSettings();
  await fireEvent(screen.getByLabelText("Öffentliches Profil"), "valueChange", false);
  mockUser.value = { id: "u-2", username: "zweites", privacy_public_profile: true, dm_privacy: "everyone", notification_preferences: {} };
  await view.rerender(
    <NavigationContext.Provider value={navigation}>
      <SettingsScreen />
    </NavigationContext.Provider>,
  );
  await act(async () => { jest.advanceTimersByTime(800); });
  expect(mockPatch).not.toHaveBeenCalled();
  expect(screen.getByLabelText("Öffentliches Profil").props.value).toBe(true);
  jest.useRealTimers();
});

test("Kontowechsel während des Speicherns: die alte Antwort ändert die Schalter des neuen Kontos nicht", async () => {
  jest.useFakeTimers();
  const first = deferPatch();
  const view = await renderSettings();
  await fireEvent(screen.getByLabelText("Öffentliches Profil"), "valueChange", false);
  await act(async () => { jest.advanceTimersByTime(800); });
  expect(mockPatch).toHaveBeenCalledTimes(1);
  mockUser.value = { id: "u-2", username: "zweites", privacy_public_profile: true, dm_privacy: "everyone", notification_preferences: {} };
  await view.rerender(
    <NavigationContext.Provider value={navigation}>
      <SettingsScreen />
    </NavigationContext.Provider>,
  );
  await act(async () => { first.resolve({ id: "u-1", privacy_public_profile: false }); });
  await act(async () => { jest.advanceTimersByTime(800); });
  expect(screen.getByLabelText("Öffentliches Profil").props.value).toBe(true);
  expect(mockPatch).toHaveBeenCalledTimes(1);
  jest.useRealTimers();
});

test("Fehler: Hinweis mit Erneut versuchen, die Schalterstellung bleibt", async () => {
  jest.useFakeTimers();
  mockPatch.mockImplementationOnce(async () => { throw new Error("offline"); });
  await renderSettings();
  await fireEvent(screen.getByLabelText("Öffentliches Profil"), "valueChange", false);
  await act(async () => { jest.advanceTimersByTime(800); });
  jest.useRealTimers();
  await waitFor(() => expect(screen.getByTestId("settings-message")).toHaveTextContent("Einstellung konnte nicht gespeichert werden."));
  expect(screen.getByLabelText("Öffentliches Profil").props.value).toBe(false);
  await fireEvent.press(screen.getByTestId("settings-retry"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledTimes(2));
  expect((mockPatch.mock.calls[1] as unknown as [string, Record<string, unknown>])[1]).toEqual({ privacy_public_profile: false });
  await waitFor(() => expect(screen.getByTestId("settings-message")).toHaveTextContent("Gespeichert."));
  expect(screen.queryByTestId("settings-retry")).toBeNull();
});

test("Konto & Sicherheit: Kalender-Abo öffnet die eigene Seite, Passwort die Website, Abmelden meldet ab", async () => {
  const { Linking } = jest.requireActual<typeof import("react-native")>("react-native");
  const opened = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  await renderSettings();
  // Passwort, Zwei-Faktor und Google ändert die Website - an der Stelle von Einstellungen → Konto & Sicherheit.
  await fireEvent.press(screen.getByTestId("settings-password-web"));
  await waitFor(() => expect(opened).toHaveBeenCalled());
  expect(String(opened.mock.calls[0][0])).toMatch(/\/mein-bereich\/konto#passwort$/);
  // Daten herunterladen (#2059, früher „Meine Daten“): die Seite der Website.
  await fireEvent.press(screen.getByTestId("settings-data"));
  await waitFor(() => expect(opened).toHaveBeenCalledTimes(2));
  expect(String(opened.mock.calls[1][0])).toMatch(/\/privacy-account$/);
  opened.mockRestore();
  // Mein Kalender-Abo (#1788): der feste Eintrag unter Konto & Sicherheit.
  await fireEvent.press(screen.getByTestId("settings-calendar-subscription"));
  expect(navigate).toHaveBeenCalledWith("CalendarSubscription");
  await fireEvent.press(screen.getByTestId("settings-logout"));
  expect(mockLogout).toHaveBeenCalledTimes(1);
});

// Nach Codex-Prüfung: die Benachrichtigungs-Vorgaben gehören einem Konto. Nach einem Kontowechsel werden sie neu
// geladen, und weder ein alter Stand noch eine späte Antwort des alten Kontos geht ins neue.
function rerenderSettings(view: Awaited<ReturnType<typeof render>>) {
  return view.rerender(
    <NavigationContext.Provider value={navigation}>
      <SettingsScreen />
    </NavigationContext.Provider>,
  );
}

test("Kontowechsel: die Benachrichtigungs-Vorgaben des alten Kontos landen nicht im PATCH des neuen", async () => {
  jest.useFakeTimers();
  const prefAnswers: Array<(value: unknown) => void> = [];
  mockGet.mockImplementation((path: string) => (path === "/users/me/notification-preferences"
    ? new Promise((resolve) => { prefAnswers.push(resolve); })
    : Promise.resolve({ data: [] })));
  const view = await renderSettings();
  await act(async () => { prefAnswers[0]({ data: { preferences: { push: false, email: false }, discord: { linked: false } } }); });
  expect(screen.getByLabelText("Push").props.value).toBe(false);

  mockUser.value = { id: "u-2", username: "zweites", privacy_public_profile: true, dm_privacy: "everyone", notification_preferences: {} };
  await rerenderSettings(view);
  expect(prefAnswers).toHaveLength(2);
  expect(screen.getByLabelText("Push").props.value).toBe(true);
  await fireEvent(screen.getByLabelText("In-App"), "valueChange", false);
  await act(async () => { jest.advanceTimersByTime(800); });
  expect(mockPatch).toHaveBeenCalledTimes(1);
  expect((mockPatch.mock.calls[0] as unknown as [string, Record<string, unknown>])[1]).toEqual({ notification_preferences: { in_app: false } });
  jest.useRealTimers();
});

test("Kontowechsel: eine späte Antwort der Vorgaben des alten Kontos wird verworfen", async () => {
  jest.useFakeTimers();
  const prefAnswers: Array<(value: unknown) => void> = [];
  mockGet.mockImplementation((path: string) => (path === "/users/me/notification-preferences"
    ? new Promise((resolve) => { prefAnswers.push(resolve); })
    : Promise.resolve({ data: [] })));
  const view = await renderSettings();
  mockUser.value = { id: "u-2", username: "zweites", privacy_public_profile: true, dm_privacy: "everyone", notification_preferences: {} };
  await rerenderSettings(view);
  await act(async () => { prefAnswers[0]({ data: { preferences: { push: false, email: false }, discord: { linked: true } } }); });
  expect(screen.getByLabelText("Push").props.value).toBe(true);
  expect(screen.queryByLabelText("Discord")).toBeNull();
  await act(async () => { prefAnswers[1]({ data: { preferences: { push: true, email: true, in_app: true }, discord: { linked: false } } }); });
  await fireEvent(screen.getByLabelText("In-App"), "valueChange", false);
  await act(async () => { jest.advanceTimersByTime(800); });
  expect((mockPatch.mock.calls[0] as unknown as [string, Record<string, unknown>])[1]).toEqual({ notification_preferences: { push: true, email: true, in_app: false } });
  jest.useRealTimers();
});

// Nach Codex-Prüfung: geht die App in den Hintergrund, wartet ein Schalter nicht mehr auf seinen Zeitpunkt.
test("Vereinsinterne Erfolge zeigen (#2516): ohne Feld an, direkt nach Erfolge öffentlich, speichert das Feld", async () => {
  jest.useFakeTimers();
  await renderSettings();
  const toggle = screen.getByTestId("settings-toggle-members-internal");
  expect(screen.getByLabelText("Vereinsinterne Erfolge zeigen").props.value).toBe(true);
  // Wortlaut wie im Web (#2531, PrivacyTab.jsx seit #2521): die Liga-Seasons zählen mit.
  expect(screen.getByText(/Mitglieder sehen auch deine vereinsinternen Turniere, Zeiten, Trophäen und Liga-Seasons\. Öffentlich sind sie nie zu sehen\./)).toBeTruthy();
  const labels = within(screen.getByTestId("settings-group-privacy")).getAllByRole("switch").map((node) => String(node.props.accessibilityLabel));
  expect(labels.indexOf("Vereinsinterne Erfolge zeigen")).toBe(labels.indexOf("Erfolge öffentlich") + 1);
  expect(toggle).toHaveStyle({ borderTopWidth: 1 });
  await fireEvent(screen.getByLabelText("Vereinsinterne Erfolge zeigen"), "valueChange", false);
  await act(async () => {
    jest.advanceTimersByTime(800);
  });
  jest.useRealTimers();
  await waitFor(() => expect(mockPatch).toHaveBeenCalledTimes(1));
  const [, payload] = mockPatch.mock.calls[0] as unknown as [string, Record<string, unknown>];
  expect(payload.privacy_members_see_internal).toBe(false);
});

test("Vereinsinterne Erfolge zeigen: ein gespeichertes Aus bleibt aus", async () => {
  mockUser.value = { ...(mockUser.value || {}), privacy_members_see_internal: false };
  await renderSettings();
  expect(screen.getByLabelText("Vereinsinterne Erfolge zeigen").props.value).toBe(false);
});

test("App geht in den Hintergrund: ein wartender Schalter speichert sofort", async () => {
  jest.useFakeTimers();
  const handlers: Array<(state: string) => void> = [];
  const spy = jest.spyOn(AppState, "addEventListener").mockImplementation(((_type: string, handler: (state: string) => void) => {
    handlers.push(handler);
    return { remove: jest.fn() };
  }) as never);
  await renderSettings();
  await fireEvent(screen.getByLabelText("Öffentliches Profil"), "valueChange", false);
  expect(mockPatch).not.toHaveBeenCalled();
  await act(async () => { handlers.forEach((handler) => handler("background")); });
  expect(mockPatch).toHaveBeenCalledTimes(1);
  expect((mockPatch.mock.calls[0] as unknown as [string, Record<string, unknown>])[1]).toEqual({ privacy_public_profile: false });
  // Der Zeitgeber ist weg - kein zweiter Lauf.
  await act(async () => { jest.advanceTimersByTime(800); });
  expect(mockPatch).toHaveBeenCalledTimes(1);
  spy.mockRestore();
  jest.useRealTimers();
});

// „Fehler melden“ (#2131 KO9, Nachzug #2173): Kontaktformular mit Thema, Bildschirm und Version - auch für Gäste.
test("Fehler melden öffnet das Kontaktformular mit Thema, Bildschirm und Version", async () => {
  mockUser.value = null;
  const { Linking } = jest.requireActual<typeof import("react-native")>("react-native");
  const opened = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  await renderSettings();
  await fireEvent.press(screen.getByTestId("settings-report-bug"));
  await waitFor(() => expect(opened).toHaveBeenCalled());
  const url = new URL(String(opened.mock.calls[0][0]));
  expect(url.pathname).toBe("/contact");
  expect(url.searchParams.get("topic")).toBe("report_bug");
  expect(url.searchParams.get("from")).toBe("/app/einstellungen");
  opened.mockRestore();
});

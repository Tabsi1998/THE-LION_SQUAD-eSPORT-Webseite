import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { Alert } from "react-native";
import { TeamDetailScreen } from "./TeamDetailScreen";
import { expectLateAnswerDiscarded } from "./lateAnswer.testkit";

// Gast zuerst (#918): Team-Chat und Beitritt brauchen ein Konto - als Gast statt eines Fehlers gleich der Weg dorthin.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));
// Ein festes Objekt je Fall: der Screen lädt neu, wenn sich `user` ändert.
const GUEST = jest.requireActual("../../live").liveGuestUser;
const MEMBER = { id: "u-1", username: "paula" };
const mockAuth: { user: Record<string, unknown> } = { user: GUEST };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
const mockOpenSignIn = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: (...args: unknown[]) => mockOpenSignIn(...args) }));
jest.mock("../../seasons/anchors", () => ({ useSeasonOverlay: () => null, SeasonPerch: () => null, SeasonAnchor: ({ children }: { children?: React.ReactNode }) => children ?? null }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const navigate = jest.fn();
const setParams = jest.fn();
const goBack = jest.fn();
const navigation = { navigate, setOptions: jest.fn(), setParams, goBack, canGoBack: () => true } as never;
const route = { key: "team", name: "TeamDetail", params: { id: "t1" } } as never;
const TEAM = { id: "t1", name: "Lions", tag: "TLS", members: [], member_ids: [], is_member: false };

beforeEach(() => {
  jest.clearAllMocks();
  mockGet.mockImplementation((path: string) => Promise.resolve({ data: path.endsWith("/squads") ? [] : TEAM }));
});

test("als Gast: „Anmelden oder registrieren“ statt Team-Chat und Beitritt", async () => {
  mockAuth.user = GUEST;
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-sign-in")).toBeTruthy());
  expect(screen.getByText("Team-Chat und Beitritt gibt es mit einem Konto.")).toBeTruthy();
  expect(screen.queryByText("Team-Chat öffnen")).toBeNull();
  expect(screen.queryByText("Team beitreten")).toBeNull();
  await fireEvent.press(screen.getByTestId("team-sign-in"));
  expect(mockOpenSignIn).toHaveBeenCalledTimes(1);
});

test("mit Konto wie bisher: Team-Chat öffnen und beitreten mit Code", async () => {
  mockAuth.user = MEMBER;
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Team-Chat öffnen")).toBeTruthy());
  expect(screen.getByText("Team beitreten")).toBeTruthy();
  expect(screen.queryByTestId("team-sign-in")).toBeNull();
});

// Team-Seite (#1191): Termine und letzte Spiele aus den Team-Anmeldungen, Einladungs-Link mit QR-Code.
const OVERVIEW = {
  upcoming: [{ registration_id: "r-1", status: "approved", status_label: "Angemeldet", tournament: { id: "tt-1", slug: "rl-herbst", title: "Rocket League Herbst-Cup", start_date: "2026-10-17T14:00:00Z", event_name: "Herbst-LAN" } }],
  recent: [
    { match_id: "m-1", kind: "duel", outcome: "win", score: "3:1", opponent: "Pixelpiraten", round_label: "Finale", tournament: { title: "Liga Herbst" } },
    { match_id: "m-2", kind: "duel", outcome: "loss", score: "1:2", opponent: "Team Kaktus", round_label: "Halbfinale", tournament: { title: "Liga Herbst" } },
  ],
};

function serve(team: Record<string, unknown>, extra: Record<string, unknown> = {}) {
  mockGet.mockImplementation((path: string) => {
    if (path in extra) return Promise.resolve({ data: extra[path] });
    if (path.endsWith("/squads")) return Promise.resolve({ data: [] });
    if (path.endsWith("/overview")) return Promise.resolve({ data: OVERVIEW });
    return Promise.resolve({ data: team });
  });
}

test("Angemeldet für und Letzte Spiele mit Sieg und Niederlage; Tippen öffnet Turnier und Spiel", async () => {
  mockAuth.user = MEMBER;
  serve({ ...TEAM, is_member: true, member_ids: ["u-1"] });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-upcoming")).toBeTruthy());
  expect(screen.getByText("Rocket League Herbst-Cup")).toBeTruthy();
  expect(screen.getByText("3:1 gegen Pixelpiraten")).toBeTruthy();
  expect(screen.getByTestId("team-recent-outcome-m-1")).toHaveTextContent("SIEG");
  expect(screen.getByTestId("team-recent-outcome-m-2")).toHaveTextContent("NIEDERLAGE");
  await fireEvent.press(screen.getByTestId("team-upcoming-r-1"));
  expect(navigate).toHaveBeenCalledWith("TournamentDetail", { id: "rl-herbst" });
  await fireEvent.press(screen.getByTestId("team-recent-m-2"));
  expect(navigate).toHaveBeenCalledWith("MatchDetail", { id: "m-2" });
});

test("Kapitän: Einladen mit QR-Code und Link teilen, Join-Code als Rückfall", async () => {
  mockAuth.user = MEMBER;
  serve({ ...TEAM, is_member: true, can_manage: true, leader_id: "u-1", member_ids: ["u-1"], join_code: "Kx7pQ2" }, {
    "/teams/t1/invite-link": { url: "https://lionsquad.at/teams/t1?einladung=AbC123", token: "AbC123" },
  });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-invite-open")).toBeTruthy());
  expect(screen.queryByTestId("team-invite-qr")).toBeNull();
  await fireEvent.press(screen.getByTestId("team-invite-open"));
  await waitFor(() => expect(screen.getByTestId("team-invite-qr")).toBeTruthy());
  expect(screen.getByText("Kx7pQ2")).toBeTruthy();
  expect(screen.getByTestId("team-invite-share")).toBeTruthy();
});

test("Einladungs-Link: oben „Beitreten“, ein Tipp und man ist drin", async () => {
  mockAuth.user = MEMBER;
  serve(TEAM, { "/teams/t1/invite-link/check": { valid: true, already_member: false, team: { name: "Lions", member_count: 3 } } });
  mockPost.mockResolvedValue({ data: { ok: true } });
  const inviteRoute = { key: "team", name: "TeamDetail", params: { id: "t1", invite: "AbC123" } } as never;
  await render(<TeamDetailScreen navigation={navigation} route={inviteRoute} />);
  await waitFor(() => expect(screen.getByText("Du bist eingeladen: Lions")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-join-invite-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/teams/t1/join-link", { token: "AbC123" }));
  expect(setParams).toHaveBeenCalledWith({ invite: undefined });
});

// Wappen-Kopf (#1347): Band in der Team-Farbe, Logo-Platzhalter mit Kürzel, eine Zeile mit Spiel und Level,
// Gesichter mit Rolle - du mit Ecken-Klammern; die Farbe wählt der Kapitän beim Bearbeiten.
const CREW = {
  ...TEAM,
  tag: "LRK",
  leader_id: "u-cap",
  co_leader_ids: ["u-co"],
  member_ids: ["u-1", "u-co", "u-cap"],
  members: [
    { id: "u-1", username: "paula", display_name: "Paula" },
    { id: "u-co", username: "pixelpanther", display_name: "PixelPanther" },
    { id: "u-cap", username: "neonfalke", display_name: "NeonFalke" },
  ],
  is_member: true,
};

test("Kopf: Name, Kürzel, Spiel und Level; Gesichter Kapitän zuerst, du mit Ecken-Klammern", async () => {
  mockAuth.user = MEMBER;
  serve(CREW, {
    "/teams/t1/overview": { ...OVERVIEW, header: { color: "violet", color_hex: "#6A47B8", color_source: "team", game: { id: "g", name: "Rocket League" } } },
    "/teams/t1/level": { level: 9, crown: "gold" },
  });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-header")).toBeTruthy());
  expect(screen.getByTestId("team-name")).toHaveTextContent("Lions");
  expect(screen.getByTestId("team-header-line")).toHaveTextContent("LRK·Rocket League·Level 9");
  const faces = screen.getAllByTestId(/^team-face-u-/).map((node) => node.props.testID);
  expect(faces).toEqual(["team-face-u-cap", "team-face-u-co", "team-face-u-1"]);
  expect(screen.getByTestId("team-face-role-u-cap")).toHaveTextContent("TEAMLEITUNG");
  expect(screen.getByTestId("team-face-role-u-co")).toHaveTextContent("CO-LEITUNG");
  expect(screen.getByTestId("team-face-role-u-1")).toHaveTextContent("MITGLIED");
  expect(screen.getAllByTestId("team-face-you")).toHaveLength(1);
  // Ecken-Klammern (#1316): Winkel und Etikett „Du“ nur an deinem Gesicht (Paula, u-1), wie im Web (TeamHeader).
  expect(within(screen.getByTestId("team-face-u-1")).getByTestId("team-face-you")).toBeTruthy();
  expect(screen.getAllByTestId(/^team-face-you-tag-/).map((node) => node.props.testID)).toEqual(["team-face-you-tag-u-1"]);
  expect(screen.getByTestId("team-face-you-tag-u-1")).toHaveTextContent("Du");
  expect(screen.getByTestId("team-face-you")).toHaveStyle({ top: -5, left: -5 });
  await fireEvent.press(screen.getByTestId("team-face-u-co"));
  expect(navigate).toHaveBeenCalledWith("PublicProfile", { username: "pixelpanther" });
  expect(screen.queryByTestId("team-manage-members")).toBeNull();
});

test("Kapitän wählt die Team-Farbe beim Bearbeiten", async () => {
  mockAuth.user = { id: "u-cap", username: "neonfalke" };
  const mockPatch = jest.fn().mockResolvedValue({ data: {} });
  const api = jest.requireMock("../../lib/api").api as Record<string, unknown>;
  api.patch = mockPatch;
  serve({ ...CREW, can_manage: true, color: "auto" }, { "/teams/t1/invite-link": { url: "https://lionsquad.at/teams/t1?einladung=x1", token: "x1" } });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-manage-members")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-edit-open"));
  await fireEvent.press(screen.getByTestId("team-color-green"));
  await fireEvent.press(screen.getByText("Team speichern"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/teams/t1", expect.objectContaining({ color: "green" })));
});

// „Löschen“ nicht neben „Bearbeiten“ (#1274): oben Einladen und Bearbeiten, „Team auflösen“ ganz unten beim
// Bearbeiten - erst mit dem richtig eingetippten Teamnamen.
test("Auflösen nur unten beim Bearbeiten und nur mit dem richtigen Teamnamen", async () => {
  mockAuth.user = { id: "u-cap", username: "neonfalke" };
  const mockDelete = jest.fn().mockResolvedValue({ data: { ok: true } });
  const api = jest.requireMock("../../lib/api").api as Record<string, unknown>;
  api.delete = mockDelete;
  serve({ ...CREW, name: "Lions Rocket", can_manage: true }, {
    "/teams/t1/dissolve-preview": { member_count: 3, chat_messages: 2, withdraw: [{ title: "Herbst-Cup" }], blocked: [], can_dissolve: true, restore_days: 30 },
  });
  const alert = jest.spyOn(Alert, "alert").mockImplementation(() => undefined);
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-edit-open")).toBeTruthy());
  expect(screen.queryByTestId("team-dissolve")).toBeNull();
  expect(screen.queryByText("Team bearbeiten")).toBeNull();
  await fireEvent.press(screen.getByTestId("team-edit-open"));
  await waitFor(() => expect(screen.getByTestId("team-dissolve-sentence")).toHaveTextContent(
    "Alle 3 Mitglieder verlieren das Team, der Team-Chat mit 2 Nachrichten ist nicht mehr erreichbar und die Anmeldung für „Herbst-Cup“ wird zurückgezogen. Fertige Turniere und Auszeichnungen bleiben. 30 Tage lang lässt sich das Team wiederherstellen (zurückgezogene Anmeldungen bleiben zurückgezogen), danach ist es endgültig weg.",
  ));
  await fireEvent.changeText(screen.getByTestId("team-dissolve-name"), "Lions");
  await fireEvent.press(screen.getByTestId("team-dissolve-submit"));
  expect(mockDelete).not.toHaveBeenCalled();
  await fireEvent.changeText(screen.getByTestId("team-dissolve-name"), "lions rocket");
  await fireEvent.press(screen.getByTestId("team-dissolve-submit"));
  await waitFor(() => expect(mockDelete).toHaveBeenCalledWith("/teams/t1", { params: { confirm: "lions rocket" } }));
  await waitFor(() => expect(goBack).toHaveBeenCalled());
  expect(alert).toHaveBeenCalledWith("Team aufgelöst", "Lions Rocket ist aufgelöst und lässt sich 30 Tage lang wiederherstellen.");
  alert.mockRestore();
});

test("Co-Kapitän bearbeitet, löst aber nicht auf", async () => {
  mockAuth.user = { id: "u-co", username: "pixelpanther" };
  serve({ ...CREW, can_manage: true });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("team-edit-open"));
  await waitFor(() => expect(screen.getByTestId("team-color-picker")).toBeTruthy());
  expect(screen.queryByTestId("team-dissolve")).toBeNull();
});

// Rollen II (#1350, #1479): was eine Admin-Rolle am fremden Team darf, sagt der Server (`can_manage`,
// `can_remove_members`, `can_dissolve`) - mit denselben Regeln wie die Aktionen, also nur mit bestätigter
// Zwei-Faktor-Anmeldung. Moderatoren moderieren und sehen keine Verwaltungs-Knöpfe; die Turnierleitung bearbeitet das
// Team, Mitglieder entfernt nur die Leitung oder der Club-Admin.
const STRANGER_TEAM = {
  ...TEAM, leader_id: "u-lead", co_leader_ids: [], member_ids: ["u-lead", "u-2"],
  members: [{ id: "u-lead", username: "leitung", display_name: "Leitung" }, { id: "u-2", username: "erika", display_name: "Erika Beispiel" }],
};

test("Moderator auf einer fremden Team-Seite: keine Verwaltungs-Knöpfe", async () => {
  mockAuth.user = { id: "u-mod", username: "mod", role: "moderator" };
  serve(STRANGER_TEAM);
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-header")).toBeTruthy());
  expect(screen.queryByTestId("team-edit-open")).toBeNull();
  expect(screen.queryByTestId("team-manage-members")).toBeNull();
  expect(screen.queryByText("Verwaltung aktiv")).toBeNull();
  expect(screen.queryByText("Entfernen")).toBeNull();
});

test("Turnierleitung mit Zwei-Faktor bearbeitet das Team, entfernt aber keine Mitglieder und löst nicht auf", async () => {
  mockAuth.user = { id: "u-ta", username: "turnier", role: "tournament_admin" };
  serve({ ...STRANGER_TEAM, can_manage: true, can_remove_members: false, can_dissolve: false });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-edit-open")).toBeTruthy());
  expect(screen.queryByText("Entfernen")).toBeNull();
  await fireEvent.press(screen.getByTestId("team-edit-open"));
  await waitFor(() => expect(screen.getByTestId("team-color-picker")).toBeTruthy());
  expect(screen.queryByTestId("team-dissolve")).toBeNull();
  expect(screen.queryByTestId("team-mfa-setup")).toBeNull();
});

test("Club-Admin mit Zwei-Faktor darf Mitglieder entfernen und auflösen", async () => {
  mockAuth.user = { id: "u-ca", username: "clubadmin", role: "club_admin" };
  serve({ ...STRANGER_TEAM, can_manage: true, can_remove_members: true, can_dissolve: true }, {
    "/teams/t1/dissolve-preview": { member_count: 2, chat_messages: 0, withdraw: [], blocked: [], can_dissolve: true },
  });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-edit-open")).toBeTruthy());
  expect(screen.getAllByText("Entfernen")).toHaveLength(1);
  await fireEvent.press(screen.getByTestId("team-edit-open"));
  await waitFor(() => expect(screen.getByTestId("team-dissolve")).toBeTruthy());
});

// Ohne bestätigte Zwei-Faktor-Anmeldung (#1479): die Rolle allein öffnet nichts - statt der Knöpfe „2FA einrichten“.
test.each([
  ["Club-Admin", { id: "u-ca", username: "clubadmin", role: "club_admin" }],
  ["Turnierleitung", { id: "u-ta", username: "turnier", role: "tournament_admin" }],
])("%s ohne Zwei-Faktor: keine Verwaltungs-Knöpfe, dafür „2FA einrichten“", async (_label, who) => {
  mockAuth.user = who;
  const Linking = jest.requireActual("react-native").Linking;
  const openURL = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  serve({ ...STRANGER_TEAM, can_manage: false, can_remove_members: false, can_dissolve: false, admin_needs_second_factor: true });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-mfa-setup")).toBeTruthy());
  expect(screen.queryByTestId("team-edit-open")).toBeNull();
  expect(screen.queryByTestId("team-invite-open")).toBeNull();
  expect(screen.queryByTestId("team-manage-members")).toBeNull();
  expect(screen.queryByText("Entfernen")).toBeNull();
  expect(screen.queryByText("Verwaltung aktiv")).toBeNull();
  await fireEvent.press(screen.getByTestId("team-mfa-setup"));
  expect(openURL).toHaveBeenCalledWith(expect.stringMatching(/\/mein-bereich\/konto\?mfa=required&next=%2Fteams%2Ft1$/));
  openURL.mockRestore();
});

test("Logo und Banner vom Handy: nur Kapitän und Co-Kapitän sehen die Bildauswahl, URL-Felder gibt es nicht mehr (#1153)", async () => {
  mockAuth.user = { id: "u-cap", username: "neonfalke" };
  serve({ ...CREW, can_manage: true }, { "/teams/t1/invite-link": { url: "https://lionsquad.at/teams/t1?einladung=x1", token: "x1" } });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-edit-open")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-edit-open"));
  expect(screen.getByTestId("team-logo-open")).toBeTruthy();
  expect(screen.getByTestId("team-banner-open")).toBeTruthy();
  expect(screen.queryByText("Logo URL")).toBeNull();
  expect(screen.queryByText("Banner URL")).toBeNull();
  await screen.unmount();

  mockAuth.user = { id: "u-gast", username: "kiwikomet" };
  serve({ ...CREW, can_manage: false, is_member: false });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText(CREW.name)).toBeTruthy());
  expect(screen.queryByTestId("team-edit-open")).toBeNull();
  expect(screen.queryByTestId("team-logo-open")).toBeNull();
});

test("eine verspätete Antwort für das vorige Team wird verworfen (#1000)", async () => {
  await expectLateAnswerDiscarded({
    mockGet,
    renderFor: (id) => <TeamDetailScreen navigation={navigation} route={{ key: "team", name: "TeamDetail", params: { id } } as never} />,
    newId: "t1",
    oldPrefix: "/teams/alt",
    oldAnswer: (path) => (path.endsWith("/squads") ? [] : { ...TEAM, id: "alt", name: "Altes Team" }),
    newText: "Lions",
    oldText: "Altes Team",
  });
});

test("Squads, Termine oder Level kommen nicht: die Seite sagt es, statt „keine Squads“ vorzutäuschen (#1000)", async () => {
  const offline = () => Object.assign(new Error("Network Error"), { isAxiosError: true });
  mockGet.mockImplementation((path: string) => (
    /\/(squads|overview|level)$/.test(path) ? Promise.reject(offline()) : Promise.resolve({ data: TEAM })
  ));
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-partial-load")).toBeTruthy());
  expect(screen.getAllByText("Lions").length).toBeGreaterThan(0);
  // Nochmal: jetzt kommt alles - der Hinweis geht.
  mockGet.mockImplementation((path: string) => Promise.resolve({ data: path.endsWith("/squads") ? [] : path.endsWith("/overview") || path.endsWith("/level") ? null : TEAM }));
  await fireEvent.press(screen.getByTestId("team-partial-load-retry"));
  await waitFor(() => expect(screen.queryByTestId("team-partial-load")).toBeNull());
});

test("Squads beim Nachladen nicht da: die bisherigen bleiben stehen (#1000)", async () => {
  const squad = { id: "s1", name: "Rocket Squad", member_ids: [], status: "active" };
  mockGet.mockImplementation((path: string) => Promise.resolve({ data: path.endsWith("/squads") ? [squad] : path.endsWith("/overview") || path.endsWith("/level") ? null : TEAM }));
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getAllByText("Rocket Squad").length).toBeGreaterThan(0));
  mockGet.mockImplementation((path: string) => (path.endsWith("/squads")
    ? Promise.reject(Object.assign(new Error("boom"), { isAxiosError: true, response: { status: 500, data: {} } }))
    : Promise.resolve({ data: path.endsWith("/overview") || path.endsWith("/level") ? null : TEAM })));
  const [scroll] = screen.container.queryAll((node) => Boolean(node.props.refreshControl));
  await act(async () => {
    await scroll.props.refreshControl.props.onRefresh();
  });
  await waitFor(() => expect(screen.getByTestId("team-partial-load")).toBeTruthy());
  expect(screen.getAllByText("Rocket Squad").length).toBeGreaterThan(0);
});

// Team-Grenzen (#2128 TM11, Nachzug #2173): Name 2-60, Kürzel 2-8 wie im Server - der Knopf geht erst, wenn beides passt.
test("Team bearbeiten: Kürzel unter 2 Zeichen sperrt Speichern mit Satz, gültig geht es raus", async () => {
  mockAuth.user = { id: "u-cap", username: "neonfalke" };
  const mockPatch = jest.fn().mockResolvedValue({ data: {} });
  const api = jest.requireMock("../../lib/api").api as Record<string, unknown>;
  api.patch = mockPatch;
  serve({ ...CREW, can_manage: true });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-edit-open")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-edit-open"));
  await fireEvent.changeText(screen.getByTestId("team-tag-input"), "l");
  expect(screen.getByTestId("team-fields-problem")).toHaveTextContent("Kürzel: 2 bis 8 Zeichen.");
  await fireEvent.press(screen.getByText("Team speichern"));
  expect(mockPatch).not.toHaveBeenCalled();
  await fireEvent.changeText(screen.getByTestId("team-name-input"), "L");
  expect(screen.getByTestId("team-fields-problem")).toHaveTextContent("Name: 2 bis 60 Zeichen.");
  await fireEvent.changeText(screen.getByTestId("team-name-input"), "Lions Rakete");
  await fireEvent.changeText(screen.getByTestId("team-tag-input"), "lrk2");
  expect(screen.queryByTestId("team-fields-problem")).toBeNull();
  await fireEvent.press(screen.getByText("Team speichern"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/teams/t1", expect.objectContaining({ name: "Lions Rakete", tag: "LRK2" })));
});

// Spiel im Co-Team (#2128 TM3, Nachzug #2173): Auswahl aus /games statt Freitext; ein alter Freitext wird nicht als Kennung geschickt.
test("Co-Team: Spiel aus /games antippen, archivierte fehlen, der alte Freitext geht nicht als Kennung raus", async () => {
  mockAuth.user = { id: "u-cap", username: "neonfalke" };
  const mockPatch = jest.fn().mockResolvedValue({ data: {} });
  const api = jest.requireMock("../../lib/api").api as Record<string, unknown>;
  api.patch = mockPatch;
  serve({ ...CREW, can_manage: true }, {
    "/teams/t1/squads": [{ id: "s1", name: "Rocket Crew", game: "Rocket League (alt)", member_ids: [], status: "active" }],
    "/games": [{ id: "g-rl", name: "Rocket League" }, { id: "g-old", name: "Altspiel", status: "archived" }],
  });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getAllByText("Rocket Crew").length).toBeGreaterThan(0));
  await fireEvent.press(screen.getByTestId("team-squad-edit-s1"));
  await waitFor(() => expect(screen.getByTestId("team-squad-game-g-rl")).toBeTruthy());
  expect(screen.queryByTestId("team-squad-game-g-old")).toBeNull();
  expect(screen.getByTestId("team-squad-game-hint")).toHaveTextContent("Hauptspiel oder Version: In der Liga zählen beide als dasselbe Spiel.");
  await fireEvent.press(screen.getByText("Co-Team speichern"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/teams/t1/squads/s1", expect.objectContaining({ game_id: null })));
  await fireEvent.press(screen.getByTestId("team-squad-edit-s1"));
  await waitFor(() => expect(screen.getByTestId("team-squad-game-g-rl")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-squad-game-g-rl"));
  await fireEvent.press(screen.getByText("Co-Team speichern"));
  await waitFor(() => expect(mockPatch).toHaveBeenLastCalledWith("/teams/t1/squads/s1", expect.objectContaining({ game_id: "g-rl" })));
});

// Muss-Punkt der Prüfung (#2173): Ein Team mit älterem 1-Zeichen-Kürzel kann weiter Beschreibung, Farbe oder Discord speichern.
test("Team mit älterem Kürzel unter der Grenze: unverändert speichert es, ein neues zu kurzes nicht", async () => {
  mockAuth.user = { id: "u-cap", username: "neonfalke" };
  const mockPatch = jest.fn().mockResolvedValue({ data: {} });
  const api = jest.requireMock("../../lib/api").api as Record<string, unknown>;
  api.patch = mockPatch;
  serve({ ...CREW, tag: "L", can_manage: true });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-edit-open")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-edit-open"));
  expect(screen.queryByTestId("team-fields-problem")).toBeNull();
  await fireEvent.changeText(screen.getByTestId("team-tag-input"), "M");
  expect(screen.getByTestId("team-fields-problem")).toHaveTextContent("Kürzel: 2 bis 8 Zeichen.");
  await fireEvent.changeText(screen.getByTestId("team-tag-input"), "L");
  expect(screen.queryByTestId("team-fields-problem")).toBeNull();
  await fireEvent.press(screen.getByTestId("team-color-green"));
  await fireEvent.press(screen.getByText("Team speichern"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/teams/t1", expect.objectContaining({ tag: "L", color: "green" })));
});

// Saisonende-Moment (#2584, docs/LIGA.md F.8): Hinweis „Saisonende“ an der Teamseite (Feld `league_moments`), „Moment ansehen“ für Mitglieder.
test("Saisonende an der Teamseite: Mitglieder sehen „Moment ansehen“, Besucher nur den Hinweis", async () => {
  const row = { id: "lm1", outcome: "champion", title: "CoD-Liga · Season 2", url: "/liga/cod/season-2", badge_to: { level: 1, champion: true },
    texts: { label: "Meister", summary: "Lions ist Meister in Liga 1." } };
  mockAuth.user = MEMBER;
  serve({ ...TEAM, is_member: true, member_ids: ["u-1"], league_moments: [row] });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-league-moments")).toBeTruthy());
  expect(screen.getByText("Lions ist Meister in Liga 1.")).toBeTruthy();
  expect(screen.getByTestId("team-league-moments-lm1-replay")).toBeTruthy();
  mockAuth.user = { id: "u-gast", username: "gast" };
  serve({ ...TEAM, league_moments: [row] });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-league-moments")).toBeTruthy());
  expect(screen.queryByTestId("team-league-moments-lm1-replay")).toBeNull();
});

// Liga an der Teamseite (#2590, Web TeamLeague): die Co-Teams in laufenden Staffeln aus `league` der Übersicht - für alle sichtbar.
test("Teamseite: „Liga“ zeigt die laufenden Staffeln der Co-Teams aus der Übersicht", async () => {
  const league = [{ registration_id: "lr1", squad_name: "Lions Rot", league: { name: "CoD-Liga" }, season: { name: "Season 2" }, division_label: "Liga 2",
    staffel: "B", badge: { level: 2 }, link: "/liga/cod/season-2#staffel-b", rank: 1, of: 6, zone: "promotion", zone_label: "Aufstieg", next_match: null }];
  mockAuth.user = { id: "u-gast", username: "gast" };
  serve(TEAM, { "/teams/t1/overview": { ...OVERVIEW, league } });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-league")).toBeTruthy());
  expect(screen.getByTestId("team-league-lr1-label")).toHaveTextContent("Liga 2 · Staffel B");
  expect(screen.getByTestId("team-league-lr1-place")).toHaveTextContent("Platz 1 von 6");
  // Ältere Server ohne das Feld: kein leerer Block.
  serve(TEAM);
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-upcoming")).toBeTruthy());
  expect(screen.queryByTestId("team-league")).toBeNull();
});

// Saisonverlauf (#2590, Web #1630): je Co-Team eine Linie aus der Season-Historie - wer gerade spielt (`league` der Übersicht), zuerst.
test("Teamseite: Saisonverlauf je Co-Team, das gerade spielende zuerst", async () => {
  const history = (name: string, number: number, level: number, rank: number) => ({ season_id: `s${number}`, season_name: `Season ${number}`,
    league_name: "CoD-Liga", closed_at: `2026-0${number}-01`, rank, of: 6, badge: { level }, display_name: name });
  serve({ ...TEAM, league_history: [history("Lions A", 1, 1, 1), history("Lions A", 2, 1, 1), history("Lions B", 1, 3, 2), history("Lions B", 2, 3, 2)] },
    { "/teams/t1/overview": { ...OVERVIEW, league: [{ registration_id: "x", display_name: "Lions B" }] } });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-season-line")).toBeTruthy());
  expect(screen.getByTestId("team-season-line-legend")).toHaveTextContent("Lions BLions A");
});

// Offene Anmeldungen (#2590): Die App hat keine Ligaseite - Mitglieder sehen an der Teamseite Seasons mit offenem Fenster, in die ein
// Co-Team dieses Teams sich anmelden kann; „Mit Co-Team anmelden“ öffnet die Schritte.
test("Teamseite: „Offene Anmeldungen“ für Mitglieder führt zu den Schritten", async () => {
  const season = { id: "s3", title: "CoD-Liga · Season 3", apply_url: "/liga/cod/season-3/anmelden", application: { state: "open", closes_at: "2027-01-19T22:59:00Z" } };
  const view = { application: { state: "open" }, season_problems: [], squads: [{ squad_id: "s1", team_id: "t1", can_apply: true, state: "none" }] };
  mockAuth.user = MEMBER;
  serve({ ...TEAM, is_member: true, member_ids: ["u-1"] }, {
    "/teams/t1/squads": [{ id: "s1", name: "Lions Rot", member_ids: [], status: "active" }],
    "/home": { leagues: [season] },
    "/leagues/cod/season-3/application": view,
  });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-open-applications")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-open-applications-apply-s3"));
  expect(navigate).toHaveBeenCalledWith("LeagueApply", { league: "cod", season: "season-3" });
  // Besucher (nicht im Team): kein Abruf, kein Block.
  mockGet.mockClear();
  mockAuth.user = { id: "u-gast", username: "gast" };
  serve(TEAM, { "/teams/t1/squads": [{ id: "s1", name: "Lions Rot", member_ids: [], status: "active" }], "/home": { leagues: [season] } });
  await render(<TeamDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("team-upcoming")).toBeTruthy());
  expect(mockGet).not.toHaveBeenCalledWith("/home");
  expect(screen.queryByTestId("team-open-applications")).toBeNull();
});

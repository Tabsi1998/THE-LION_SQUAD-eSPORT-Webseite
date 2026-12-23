import React from "react";
import { NavigationContext } from "@react-navigation/native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { ProfileScreen } from "./ProfileScreen";
import { PublicProfileScreen, clubProfileHint, profileStats, profileTabs } from "./PublicProfileScreen";
import { expectLateAnswerDiscarded } from "./lateAnswer.testkit";
import { useTestClock } from "../../testClock";

useTestClock();

// Ein Profil, ein Aufbau (#1149): eigenes und fremdes Profil haben dieselben Reiter in derselben Reihenfolge. Was nur dich
// angeht, steht im Kasten „Nur für dich“ (Rechnungen, Gewinne, was noch fehlt); der Schalter „So sehen dich andere“
// blendet ihn aus und zeigt nur, was die Privatsphäre allen zeigt. Seit Mein Bereich (#2059) eine Seite über dem Tab - die
// Einstellungen (früher das Zahnrad, #1146) wohnen in den Gruppen von Mein Bereich.

const me = { id: "u-neon", username: "neonfalke", display_name: "NeonFalke", role: "player", is_club_member: true, created_at: "2023-03-01T10:00:00Z" };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: me, refreshMe: jest.fn(async () => undefined) }) }));
jest.mock("../../live", () => ({ isGuestUser: (user: unknown) => !user }));
const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: jest.fn(async () => ({ data: {} })), delete: jest.fn(async () => ({ data: {} })) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  resolveMediaUrl: (value: string) => value,
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("../../components/FriendButton", () => ({ FriendButton: () => null }));
jest.mock("../../components/ReportSheet", () => ({ ReportSheet: () => null }));
jest.mock("../../components/Honours", () => {
  const { Text } = jest.requireActual("react-native");
  return { HonoursCard: () => <Text>Meine Ehrungen mit Schalter</Text>, HonourList: () => null };
});
jest.mock("../../seasons/SeasonFinds", () => ({ PublicSeasonFindsCard: () => null }));
jest.mock("../../seasons/SeasonStage", () => ({ SeasonBackdropSlot: () => null, appNamesSeason: () => true }));
jest.mock("../../seasons/anchors", () => ({ SeasonPerch: () => null }));
jest.mock("../../achievements/profile/AchievementsTab", () => {
  const { Text } = jest.requireActual("react-native");
  return { AchievementsTab: () => <Text>Eigene Erfolge mit Fortschritt</Text> };
});
jest.mock("../../achievements/profile/PublicAchievements", () => {
  const { Text } = jest.requireActual("react-native");
  return { PinnedAwardsCard: () => null, PublicAchievementsTab: () => <Text>Öffentliche Erfolge</Text> };
});
jest.mock("../../navigation/rootNavigation", () => ({ openTab: jest.fn(), openDetail: jest.fn(), navigateToUrl: () => false, targetFromUrl: () => null }));

const publicNeon = {
  ...me, bio: "Rocket League und FC 26.", city: "Innsbruck", privacy_public_profile: true,
  stats: { points: 3420, wins: 7, top3: 12, tournaments: 31, fast_laps: 9 },
  achievement_level: { level: 12, title: "Level 12", points: 3420 },
  teams: [{ id: "t-public", name: "Lions Public" }], references: { items: [], stats: {} }, awards: [], honours: [], relationship: { status: "self" },
};
const asOthers = { ...publicNeon, city: null, relationship: undefined };

function answer(path: string, config?: { params?: Record<string, string> }) {
  const responses: Record<string, unknown> = {
    "/achievements/me": { groups: [], awards: [] },
    "/users/me/profile-completeness": { score: 80, missing: ["banner_url", "main_platform"] },
    "/mobile/profile/references": { items: [], stats: { total: 0, tournaments: 0, fastlaps: 0, wins: 0, podiums: 0 } },
    "/me/awards": { awards: [] },
    "/prizes/me": [{ id: "p1", status: "ready" }],
    "/moderation/me/standing": null,
    "/account/invoices": { summary: { open_count: 1, open_total: 12, overdue_count: 0 }, currency: "EUR" },
    "/account/documents": { available: true, reason: null, documents: [{ id: "dolibarr-22", title: "Beitrittsbestätigung", personal: true, created_at: "2026-03-02T10:00:00+00:00" }] },
    "/teams/my": [{ id: "t-1", name: "Lions Rocket", tag: "LR" }],
    "/streams/live": [],
    "/achievements/user/u-neon": { awards: [{ id: "aw-1" }], groups: [], pinned: [] },
    "/achievements/user/u-kiwi": { awards: [], groups: [], pinned: [] },
  };
  if (path === "/users/public/neonfalke") return mockPublic.private ? Promise.reject(notFound()) : Promise.resolve({ data: config?.params?.view_as === "public" ? asOthers : publicNeon });
  // Alter Benutzername von vor der Namensregel (#2173 Teil 2): kodiert als ein Pfadteil, wie im Web.
  if (path === "/users/public/ac%2Fdc%3F") return Promise.resolve({ data: { id: "u-old", username: "ac/dc?", display_name: "AC DC", is_club_member: false, stats: {}, relationship: { status: "none" }, teams: [], awards: [], references: { items: [] } } });
  if (path === "/users/public/kiwikomet") return mockPublic.kiwiHidden ? Promise.reject(notFound()) : Promise.resolve({ data: { id: "u-kiwi", username: "kiwikomet", display_name: "KiwiKomet", is_club_member: false, stats: { wins: 2 }, can_message: true, relationship: { status: "none" }, teams: [], awards: [], references: { items: [] }, ...mockPublic.kiwiExtra } });
  return path in responses ? Promise.resolve({ data: responses[path] }) : Promise.reject(new Error(`unerwartet ${path}`));
}
const mockPublic: { private: boolean; kiwiHidden: boolean; kiwiExtra: Record<string, unknown> } = { private: false, kiwiHidden: false, kiwiExtra: {} };
/** Ein 404 des Servers, wie ihn axios liefert (#1152: „nicht gefunden“ ist etwas anderes als „ohne Netz“). */
function notFound() {
  return Object.assign(new Error("404"), { isAxiosError: true, response: { status: 404, data: { detail: "Nicht gefunden." } } });
}

const navigate = jest.fn();
const navigation = { navigate, isFocused: () => true, addListener: () => () => {}, getParent: () => undefined, getState: () => undefined } as never;

function renderOwn() {
  return render(
    <NavigationContext.Provider value={navigation}>
      <ProfileScreen />
    </NavigationContext.Provider>,
  );
}

beforeEach(() => {
  jest.clearAllMocks();
  mockPublic.private = false;
  mockPublic.kiwiExtra = {};
  mockPublic.kiwiHidden = false;
  mockGet.mockImplementation(answer);
});

test("dieselben Reiter in derselben Reihenfolge - Mitglieder zusätzlich Ehrungen", () => {
  expect(profileTabs({ own: true }).map((tab) => tab.label)).toEqual(["Übersicht", "Erfolge", "Trophäen", "Referenzen", "Teams"]);
  expect(profileTabs({ own: true, clubMember: true }).map((tab) => tab.label)).toEqual(["Übersicht", "Erfolge", "Trophäen", "Referenzen", "Teams", "Ehrungen"]);
  const full = { achievements: 3, awards: 1, references: 2, teams: 1, honours: 1 };
  expect(profileTabs({ own: false, ...full }).map((tab) => tab.label)).toEqual(["Übersicht", "Erfolge", "Trophäen", "Referenzen", "Teams", "Ehrungen"]);
});

// Profile ohne Nullen (#1916, App-Teil von #1268): Kennzahlen nur über null, leere Reiter sehen andere nicht.
test("leere Reiter sehen andere nicht - kein Reiter trägt eine Null", () => {
  expect(profileTabs({ own: false }).map((tab) => tab.key)).toEqual(["overview"]);
  expect(profileTabs({ own: false, clubMember: true, teams: 2 }).map((tab) => tab.key)).toEqual(["overview", "teams"]);
  expect(profileTabs({ own: false, references: 1, honours: 0 }).map((tab) => tab.key)).toEqual(["overview", "references"]);
  for (const tab of profileTabs({ own: true, clubMember: true })) expect(tab.label).not.toMatch(/\d/);
});

test("Zahlenleiste: nur Kennzahlen über null", () => {
  expect(profileStats({ stats: { points: 0, wins: 2, top3: 0, tournaments: 0, fast_laps: 0 } }).map((stat) => stat.key)).toEqual(["wins"]);
  expect(profileStats({ stats: {} })).toEqual([]);
  expect(profileStats({ stats: { top3: 3 }, achievement_level: { points: 120 }, tournaments: [{}], f1_bests: [] }).map((stat) => [stat.key, stat.value])).toEqual([
    ["points", 120], ["top3", 3], ["tournaments", 1],
  ]);
});

test("eigenes Profil: Kopf mit Zahlen, Kasten „Nur für dich“ - Tipps führen zu Rechnungen, Gewinnen, Bearbeiten; kein Zahnrad", async () => {
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-private-box")).toBeTruthy());
  // Die Kopfzeile der Seite trägt den Titel „Mein Profil“ (Navigator) - kein zweiter Kopf, kein Zahnrad.
  expect(screen.queryByTestId("profile-header-title")).toBeNull();
  expect(screen.queryByTestId("profile-settings")).toBeNull();
  expect(within(screen.getByTestId("profile-stats")).getByText("3.420")).toBeTruthy();
  expect(screen.getByText("LVL 12")).toBeTruthy();
  await waitFor(() => expect(screen.getByText(/^1 offen · € 12,00/)).toBeTruthy());
  expect(screen.getByText("1 bereit zum Abholen")).toBeTruthy();
  expect(screen.getByText("Profil zu 80 % fertig")).toBeTruthy();

  await fireEvent.press(screen.getByTestId("profile-private-invoices"));
  expect(navigate).toHaveBeenLastCalledWith("MyInvoices", undefined);
  // Deine Unterlagen (#1255): Anzahl und neuestes Datum, der Tipp öffnet die Liste.
  expect(screen.getByTestId("profile-private-documents")).toHaveTextContent(/1 Dokument · neuestes vom Mo 2\. März/);
  await fireEvent.press(screen.getByTestId("profile-private-documents"));
  expect(navigate).toHaveBeenLastCalledWith("MyDocuments", undefined);
  await fireEvent.press(screen.getByTestId("profile-private-prizes"));
  expect(navigate).toHaveBeenLastCalledWith("MyPrizes", undefined);
  await fireEvent.press(screen.getByTestId("profile-private-completeness"));
  expect(navigate).toHaveBeenLastCalledWith("ProfileEdit", undefined);
});

test("eigenes Profil: eigene Teams (auch nicht öffentliche), eigene Erfolge, Ehrungen mit Schalter", async () => {
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-private-box")).toBeTruthy());
  await fireEvent.press(screen.getByText("Teams"));
  await waitFor(() => expect(screen.getByText("Lions Rocket")).toBeTruthy());
  expect(screen.queryByText("Lions Public")).toBeNull();
  await fireEvent.press(screen.getByText("Erfolge"));
  expect(screen.getByText("Eigene Erfolge mit Fortschritt")).toBeTruthy();
  await fireEvent.press(screen.getByText("Ehrungen"));
  expect(screen.getByText("Meine Ehrungen mit Schalter")).toBeTruthy();
});

test("„So sehen dich andere“: Kasten weg, nur was die Privatsphäre allen zeigt", async () => {
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-private-box")).toBeTruthy());
  await fireEvent(screen.getByTestId("profile-as-others-switch"), "valueChange", true);
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/users/public/neonfalke", { params: { view_as: "public" } }));
  await waitFor(() => expect(screen.queryByTestId("profile-private-box")).toBeNull());
  await fireEvent.press(screen.getByText("Erfolge"));
  expect(screen.getByText("Öffentliche Erfolge")).toBeTruthy();
  await fireEvent.press(screen.getByText("Teams"));
  expect(screen.getByText("Lions Public")).toBeTruthy();
});

test("privates Profil: du siehst deins mit dem Kasten; „So sehen dich andere“ sagt, dass es privat ist", async () => {
  mockPublic.private = true;
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-private-box")).toBeTruthy());
  expect(screen.getByText("NeonFalke")).toBeTruthy();
  await fireEvent(screen.getByTestId("profile-as-others-switch"), "valueChange", true);
  await waitFor(() => expect(screen.getByText("Dein Profil ist privat")).toBeTruthy());
  expect(screen.queryByTestId("profile-private-box")).toBeNull();
});

test("fremdes Profil: nur Reiter mit Inhalt und Zahlen über null, kein Kasten, kein Schalter - Nachricht öffnet den Chat", async () => {
  await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
  await waitFor(() => expect(screen.getByText("KiwiKomet")).toBeTruthy());
  expect(screen.getByText("Übersicht")).toBeTruthy();
  // Kiwi hat nichts in Erfolgen, Trophäen, Referenzen, Teams und Ehrungen (#1916): diese Reiter fehlen.
  for (const label of ["Erfolge", "Trophäen", "Referenzen", "Teams", "Ehrungen"]) expect(screen.queryByText(label)).toBeNull();
  // Zahlenleiste ohne Nullen: nur die zwei Siege.
  expect(screen.getByTestId("profile-stat-wins")).toHaveTextContent(/^2\s*Siege$/);
  for (const key of ["points", "top3", "tournaments", "fastlaps"]) expect(screen.queryByTestId(`profile-stat-${key}`)).toBeNull();
  expect(screen.queryByTestId("profile-private-box")).toBeNull();
  expect(screen.queryByTestId("profile-as-others")).toBeNull();
  await fireEvent.press(screen.getByText("Nachricht"));
  expect(navigate).toHaveBeenLastCalledWith("DirectThread", { userId: "u-kiwi", title: "KiwiKomet" });
});

test("eigenes Profil ohne Referenzen: Satz mit Weg zu den Turnieren, keine Null-Zahlen (#1916)", async () => {
  const { openTab } = require("../../navigation/rootNavigation");
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-private-box")).toBeTruthy());
  await fireEvent.press(screen.getByText("Referenzen"));
  await waitFor(() => expect(screen.getByTestId("profile-references-empty")).toBeTruthy());
  expect(screen.queryByTestId("profile-reference-stats")).toBeNull();
  await fireEvent.press(screen.getByTestId("profile-references-discover"));
  expect(openTab).toHaveBeenLastCalledWith("TournamentList", { filter: "tournaments" });
});

test("alter Benutzername mit / und ? (#2173 Teil 2): das Profil öffnet, statt „nicht gefunden“", async () => {
  await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "ac/dc?" } } as never} />);
  await waitFor(() => expect(screen.getByText("AC DC")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/users/public/ac%2Fdc%3F", undefined);
});

test("fremdes privates Profil: nur der Hinweis", async () => {
  mockPublic.kiwiHidden = true;
  await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
  await waitFor(() => expect(screen.getByText("Profil nicht sichtbar")).toBeTruthy());
});

test("erst auswerten, dann die Erfolge laden - einmal je Öffnen, die anderen Abrufe laufen daneben (#1296)", async () => {
  const { api } = require("../../lib/api");
  const order: string[] = [];
  (api.post as jest.Mock).mockImplementation(async (path: string) => {
    order.push(`post ${path}`);
    return { data: { newly_awarded: 4 } };
  });
  mockGet.mockImplementation((path: string, config?: { params?: Record<string, string> }) => {
    order.push(`get ${path}`);
    return answer(path, config);
  });
  await renderOwn();
  await waitFor(() => expect(order).toContain("get /achievements/me"));
  expect(order.indexOf("post /achievements/evaluate")).toBeGreaterThanOrEqual(0);
  expect(order.indexOf("post /achievements/evaluate")).toBeLessThan(order.indexOf("get /achievements/me"));
  expect(order.filter((entry) => entry === "post /achievements/evaluate")).toHaveLength(1);
});

test("eigenes Profil ohne Netz: Teams, Referenzen und Trophäen sagen „nicht geladen“, nicht „noch keine“ (#1001)", async () => {
  const offline = () => Object.assign(new Error("Network Error"), { isAxiosError: true });
  mockGet.mockImplementation((path: string, config?: { params?: Record<string, string> }) => (
    ["/teams/my", "/mobile/profile/references", "/me/awards"].includes(path) ? Promise.reject(offline()) : answer(path, config)
  ));
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-partial-load")).toBeTruthy());
  await fireEvent.press(screen.getByText("Teams"));
  await waitFor(() => expect(screen.getByTestId("profile-teams-error")).toBeTruthy());
  expect(screen.queryByText("Noch kein Team")).toBeNull();
  await fireEvent.press(screen.getByText("Referenzen"));
  await waitFor(() => expect(screen.getByTestId("profile-references-error")).toBeTruthy());
  expect(screen.queryByText("Noch keine Referenzen")).toBeNull();
  await fireEvent.press(screen.getByText("Trophäen"));
  await waitFor(() => expect(screen.getByTestId("profile-awards-error")).toBeTruthy());
  expect(screen.queryByTestId("profile-trophies-empty")).toBeNull();
  // Nochmal versuchen: jetzt klappt es - und leer ist wirklich leer.
  mockGet.mockImplementation(answer);
  await fireEvent.press(screen.getByTestId("profile-awards-error-retry"));
  await waitFor(() => expect(screen.getByTestId("profile-trophies-empty")).toBeTruthy());
  expect(screen.queryByTestId("profile-partial-load")).toBeNull();
});

test("eigenes Profil: wirklich keine Teams heißt „Noch kein Team“ (#1001)", async () => {
  mockGet.mockImplementation((path: string, config?: { params?: Record<string, string> }) => (path === "/teams/my" ? Promise.resolve({ data: [] }) : answer(path, config)));
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-private-box")).toBeTruthy());
  await fireEvent.press(screen.getByText("Teams"));
  await waitFor(() => expect(screen.getByText("Noch kein Team")).toBeTruthy());
  expect(screen.queryByTestId("profile-teams-error")).toBeNull();
});

test("eine verspätete Antwort für das vorige Profil wird verworfen (#1000)", async () => {
  await expectLateAnswerDiscarded({
    mockGet,
    renderFor: (username) => <PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username } } as never} />,
    newId: "kiwikomet",
    oldPrefix: "/users/public/alt",
    oldAnswer: () => ({ id: "u-alt", username: "alt", display_name: "Altes Profil", stats: {}, teams: [], awards: [], references: { items: [] } }),
    newText: "KiwiKomet",
    oldText: "Altes Profil",
  });
});

test("Reiter Erfolge: ein neuer Erfolg lädt nur den Erfolge-Stand nach - keine zweite Auswertung, keine Schleife", async () => {
  const { api } = require("../../lib/api");
  const { announceAchievementUnlocked } = require("../../lib/achievements");
  const order: string[] = [];
  (api.post as jest.Mock).mockImplementation(async (path: string) => {
    order.push(`post ${path}`);
    return { data: { newly_awarded: 1 } };
  });
  mockGet.mockImplementation((path: string, config?: { params?: Record<string, string> }) => {
    order.push(`get ${path}`);
    return answer(path, config);
  });
  await renderOwn();
  await waitFor(() => expect(order).toContain("get /achievements/me"));
  await fireEvent.press(screen.getByText("Erfolge"));
  // Die Benachrichtigung zum neu vergebenen Erfolg meldet sich (wie nach der Auswertung beim Öffnen).
  announceAchievementUnlocked();
  await waitFor(() => expect(order.filter((entry) => entry === "get /achievements/me")).toHaveLength(2));
  await new Promise((resolve) => { setTimeout(resolve, 500); });
  expect(screen.getByText("Eigene Erfolge mit Fortschritt")).toBeTruthy();
  expect(order.filter((entry) => entry === "post /achievements/evaluate")).toHaveLength(1);
  expect(order.filter((entry) => entry === "get /achievements/me")).toHaveLength(2);
});

// Reiter „Referenzen“ im neuen Design (#1945): Vereinsplatzierungen aus dem Vereinsprofil stehen mit den eigenen Turnieren
// in einer Chronik je Jahr, mit Kopf ohne Nullen; eine Saison öffnet ihre Seite in der App. Erfundene Namen.
const CLUB_REFERENCE = {
  id: "r-liga", display_title: "Probe-Liga · Division 2", start_date: "2025-06-18T18:00:00Z", best_placement: 3, game: { name: "Rocket League" },
  member_profile_ids: ["mp-neon"], entries: [{ id: "e1", kind: "team", team_name: "Lions Probe", placement: 3, team_count: 8, lineup_members: [{ profile_id: "mp-neon", display_name: "NeonFalke" }, { profile_id: "mp-kai", display_name: "Kai Funke" }] }],
};
const CLUB_LINEAGES = { items: [{ lineage: { slug: "probe-liga", title: "Probe-Liga", kind: "team_league" }, seasons: [{ season: "2025", tier: "Division 2", status: "completed", season_slug: "2025", reference_ids: ["r-liga"] }] }] };

test("eigenes Profil, Vereinsmitglied: Vereinsplatzierungen im Reiter Referenzen - Saison öffnet in der App", async () => {
  mockGet.mockImplementation((path: string, config?: { params?: Record<string, string> }) => {
    if (path === "/membership/me/directory") return Promise.resolve({ data: { listed: true, slug: "neonfalke" } });
    if (path === "/membership/profiles/neonfalke") return Promise.resolve({ data: { id: "mp-neon", references: [CLUB_REFERENCE] } });
    if (path === "/reference-series/public/lineages") return Promise.resolve({ data: CLUB_LINEAGES });
    return answer(path, config);
  });
  await renderOwn();
  await waitFor(() => expect(screen.getByTestId("profile-private-box")).toBeTruthy());
  await fireEvent.press(screen.getByText("Referenzen"));
  await waitFor(() => expect(screen.getByTestId("profile-reference-club:r-liga")).toBeTruthy());
  expect(within(screen.getByTestId("profile-references-head")).getByText("Bronze")).toBeTruthy();
  expect(screen.queryByTestId("profile-references-empty")).toBeNull();
  await fireEvent.press(screen.getByTestId("profile-reference-club:r-liga"));
  expect(screen.getByTestId("lineup-me").props.accessibilityLabel).toBe("NeonFalke, du");
  await fireEvent.press(screen.getByText("Saison ansehen"));
  expect(navigate).toHaveBeenLastCalledWith("ReferenceSeason", { lineage: "probe-liga", season: "2025" });
});

test("fremdes Profil eines Vereinsmitglieds: der Reiter Referenzen erscheint mit seinen Vereinsplatzierungen", async () => {
  mockGet.mockImplementation((path: string, config?: { params?: Record<string, string> }) => {
    if (path === "/users/public/kaifunke") return Promise.resolve({ data: { id: "u-kai", username: "kaifunke", display_name: "Kai Funke", is_club_member: true, privacy_public_profile: true, stats: {}, teams: [], awards: [], references: { items: [] } } });
    if (path === "/membership/profiles") return Promise.resolve({ data: [{ id: "mp-kai", slug: "kai-funke", linked_account: { username: "KaiFunke" } }] });
    if (path === "/membership/profiles/kai-funke") return Promise.resolve({ data: { id: "mp-kai", references: [CLUB_REFERENCE] } });
    if (path === "/reference-series/public/lineages") return Promise.resolve({ data: CLUB_LINEAGES });
    if (path === "/achievements/user/u-kai") return Promise.resolve({ data: { awards: [], groups: [], pinned: [] } });
    return answer(path, config);
  });
  await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kaifunke" } } as never} />);
  await waitFor(() => expect(screen.getByText("Referenzen")).toBeTruthy());
  await fireEvent.press(screen.getByText("Referenzen"));
  await waitFor(() => expect(screen.getByTestId("profile-reference-club:r-liga")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("profile-reference-club:r-liga"));
  expect(screen.getByTestId("lineup-me").props.accessibilityLabel).toBe("Kai Funke, du");
});

// Vereinsprofil (#1267): „Vereinsmitglied · Funktion“ mit dem Weg zur Vereinsseite, nur mit den Feldern vom Server.
describe("Vereinsprofil im Profil", () => {
  test("Schild aus Adresse und Funktion; „Mitglied“ steht nicht doppelt; ohne Adresse nichts", () => {
    expect(clubProfileHint({ club_profile_slug: "kiwi-komet", club_role_title: "Kassier" })).toEqual({ label: "Vereinsmitglied · Kassier", path: "/members/kiwi-komet" });
    expect(clubProfileHint({ club_profile_slug: "kiwi-komet", club_role_title: "Mitglied" })?.label).toBe("Vereinsmitglied");
    expect(clubProfileHint({ club_profile_slug: "ä b", club_role_title: null })?.path).toBe("/members/%C3%A4%20b");
    expect(clubProfileHint({ club_profile_slug: null, club_role_title: "Kassier" })).toBeNull();
    expect(clubProfileHint({})).toBeNull();
  });

  test("mit verbundenem Vereinsprofil steht das Schild im Kopf und öffnet die Vereinsseite", async () => {
    const { Linking } = require("react-native");
    const open = jest.spyOn(Linking, "openURL").mockImplementation(async () => true);
    mockPublic.kiwiExtra = { is_club_member: true, club_profile_slug: "kiwi-komet", club_role_title: "Kassier" };
    await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
    await waitFor(() => expect(screen.getByTestId("profile-club-hint")).toBeTruthy());
    expect(screen.getByTestId("profile-club-hint")).toHaveTextContent("Vereinsmitglied · Kassier");
    await fireEvent.press(screen.getByTestId("profile-club-hint"));
    expect(open).toHaveBeenCalledWith(expect.stringMatching(/\/members\/kiwi-komet$/));
    open.mockRestore();
  });

  test("älterer Server ohne die Felder: kein Schild, wie bisher", async () => {
    await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
    await waitFor(() => expect(screen.getByText("KiwiKomet")).toBeTruthy());
    expect(screen.queryByTestId("profile-club-hint")).toBeNull();
    expect(screen.getByText("Community")).toBeTruthy();
  });
});

// Vereinsintern im fremden Profil (#2531, Web #2521): Teilnahmen und Fast-Lap-Bestzeiten, die Gäste nicht sehen, tragen das Etikett -
// nur die Einträge mit `internal: true`, mit Screenreader-Text. Die Leertexte stimmen auch für Mitglieder (kein „öffentlich“).
describe("Vereinsintern im fremden Profil (#2531)", () => {
  const openReferences = async () => {
    await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
    await waitFor(() => expect(screen.getByText("Referenzen")).toBeTruthy());
    await fireEvent.press(screen.getByText("Referenzen"));
  };

  test("Etikett nur an internen Teilnahmen und Bestzeiten", async () => {
    mockPublic.kiwiExtra = {
      tournaments: [
        { id: "t-intern", title: "Vereinscup", status: "completed", internal: true },
        { id: "t-offen", title: "Open Cup", status: "completed", internal: false },
        { id: "t-alt", title: "Alter Server", status: "completed" },
      ],
      f1_bests: [
        { challenge: { id: "c-intern", title: "Hot Lap intern" }, track: { id: "tr1", name: "Monza" }, time_str: "1:20.000", internal: true },
        { challenge: { id: "c-offen", title: "Hot Lap offen" }, track: { id: "tr2", name: "Spa" }, time_str: "1:45.000", internal: false },
      ],
    };
    await openReferences();
    await waitFor(() => expect(screen.getByText("Vereinscup")).toBeTruthy());
    expect(screen.getByTestId("internal-tag-tournament-t-intern")).toHaveTextContent("Vereinsintern");
    expect(screen.queryByTestId("internal-tag-tournament-t-offen")).toBeNull();
    expect(screen.queryByTestId("internal-tag-tournament-t-alt")).toBeNull();
    expect(screen.getByTestId("internal-tag-fastlap-c-intern")).toHaveTextContent("Vereinsintern");
    expect(screen.queryByTestId("internal-tag-fastlap-c-offen")).toBeNull();
    expect(screen.getAllByLabelText(/vereinsintern/i)).toHaveLength(2);
  });

  test("Leertext ohne „öffentlich“ - er stimmt auch für Vereinsmitglieder", async () => {
    mockPublic.kiwiExtra = {
      tournaments: [],
      f1_bests: [{ challenge: { id: "c1", title: "Hot Lap" }, track: { id: "tr1", name: "Monza" }, time_str: "1:20.000", internal: true }],
    };
    await openReferences();
    await waitFor(() => expect(screen.getByText("Keine Turniere")).toBeTruthy());
    expect(screen.getByText("Keine Turnierhistorie sichtbar.")).toBeTruthy();
    expect(screen.queryByText(/Keine öffentliche Turnierhistorie/)).toBeNull();
  });
});

// Nachzug aus #2125/#2126 (#2173): die bevorzugte Rolle steht im Setup wie im Web, die alte Konto-Rolle als Schild nicht mehr.
test("fremdes Profil: bevorzugte Rolle im Gaming Setup, keine Konto-Rolle als Schild", async () => {
  mockPublic.kiwiExtra = { role: "moderator", preferred_role: "Support" };
  await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
  await waitFor(() => expect(screen.getByText("KiwiKomet")).toBeTruthy());
  expect(screen.getByText("Support")).toBeTruthy();
  expect(screen.queryByText("Moderator")).toBeNull();
});

// Aktuelle Ligen (#2590, Web #1630): laufende Staffeln im Profil aus `league_current` - ältere Server ohne das Feld zeigen nichts.
test("fremdes Profil: „Aktuelle Ligen“ mit Liga N, Platz und Name der Person", async () => {
  mockPublic.kiwiExtra = { league_current: [{ registration_id: "kr1", squad_name: "Lions Blau", display_name: "KiwiKomet", league: { name: "CoD-Liga" },
    season: { name: "Season 2" }, division_label: "Liga 1", staffel: "A", badge: { level: 1 }, link: "/liga/cod/season-2#staffel-a", rank: 3, of: 8 }] };
  await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
  await waitFor(() => expect(screen.getByTestId("profile-league-current")).toBeTruthy());
  expect(screen.getByText("Aktuelle Ligen")).toBeTruthy();
  expect(screen.getByTestId("profile-league-current-kr1-name")).toHaveTextContent("KiwiKomet");
  expect(screen.getByTestId("profile-league-current-kr1-place")).toHaveTextContent("Platz 3 von 8");
});

// Saisonverlauf (#2590, Web #1630): eine Linie für die Person aus `league_history` - unter zwei Seasons nichts.
test("fremdes Profil: Saisonverlauf als Linie aus der Season-Historie", async () => {
  const history = (number: number, level: number, rank: number) => ({ season_id: `s${number}`, season_name: `Season ${number}`, league_name: "CoD-Liga",
    closed_at: `2026-0${number}-01`, rank, of: 8, badge: { level }, display_name: "Lions A" });
  mockPublic.kiwiExtra = { league_history: [history(1, 2, 1), history(2, 1, 4)] };
  await render(<PublicProfileScreen navigation={navigation} route={{ key: "p", name: "PublicProfile", params: { username: "kiwikomet" } } as never} />);
  await waitFor(() => expect(screen.getByTestId("profile-season-line")).toBeTruthy());
  expect(screen.getByTestId("profile-season-line-chart").props.accessibilityLabel).toBe("Saisonverlauf: Season 1: Liga 2, Platz 1 von 8; Season 2: Liga 1, Platz 4 von 8");
});

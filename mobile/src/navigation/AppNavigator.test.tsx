import React from "react";
import { Text } from "react-native";
import { act, fireEvent, render, screen } from "@testing-library/react-native";
import { AppNavigator, detailRouteId } from "./AppNavigator";
import { currentTab, navigateToNotification, navigateToUrl, navigationRef, openDetail, openSignIn, openTab } from "./rootNavigation";
import type { LooseNavigation } from "./types";

// Das native Tastatur-Modul gibt es nur auf dem Gerät (#1021).
jest.mock("react-native-keyboard-controller", () => {
  const { View } = jest.requireActual("react-native");
  return { KeyboardAvoidingView: View };
});

const nav = navigationRef as unknown as LooseNavigation;

// Die Tabs (#1143) und wohin Seiten sich legen (#1144) - mit dem echten, verschachtelten Navigator der App, nur die Screens
// selbst sind Platzhalter. Fünf Tabs für alle; was man öffnet, legt sich über den Tab, in dem man ist, und „Zurück“ führt
// dorthin; Benachrichtigungen öffnen über dem offenen Tab; ein Tipp auf den aktiven Tab bringt zur Übersicht.

jest.mock("./screenRegistry", () => {
  const { Text: RNText } = jest.requireActual("react-native");
  const page = (name: string) => function Page() {
    return <RNText>{`Seite ${name}`}</RNText>;
  };
  const names = (keys: string[]) => Object.fromEntries(keys.map((key) => [key, page(key)]));
  return {
    TAB_ROOT_SCREENS: names(["Dashboard", "TournamentList", "CommunityHub", "VereinHub", "MeinBereich"]),
    DETAIL_SCREENS: names(["TournamentDetail", "EventDetail", "EventDuty", "FastLapDetail", "MatchDetail", "TournamentChat", "TeamDetail", "TeamChat", "PublicProfile",
      "DirectThread", "NewsList", "NewsDetail", "Gallery", "GalleryAlbum", "GalleryViewer", "Notifications", "Search", "SeasonPass", "AchievementShowcase",
      "AdventCalendar", "EasterHunt", "MyInvoices", "MyPrizes", "MyMembership", "MemberDocuments", "MemberMeetings", "MemberHelperShifts", "MemberCard",
      "Admission", "InfoCenter", "ReferenceSeason", "ReferenceRound", "ClubAbout", "YearReview", "OwnProfile", "MeinBereichGruppe", "ProfileEdit", "CalendarSubscription", "Faq"]),
  };
});
const mockAuth = { user: { id: "u-1", username: "neonfalke", display_name: "NeonFalke", role: "player" } as Record<string, unknown> | null, loading: false };
jest.mock("../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
jest.mock("../live", () => ({ isGuestUser: (user: { id?: string } | null) => !user || user.id === "guest" }));
jest.mock("../lock/AppLockProvider", () => ({ useAppLock: () => ({ locked: false, ready: true }) }));
const mockUnread = { value: 3 };
jest.mock("../chats/ChatsContext", () => ({ useUnreadChats: () => mockUnread.value }));
jest.mock("../seasons/SeasonStage", () => ({ SeasonStage: () => null, useSeasonTabIcon: () => null, SeasonBackdropSlot: () => null }));
jest.mock("../components/SiteBannerTicker", () => ({ SiteBannerTicker: () => null }));
jest.mock("../components/AchievementCatchUpOverlay", () => ({ AchievementCatchUpOverlay: () => null }));
jest.mock("../components/BallotPopupOverlay", () => ({ BallotPopupOverlay: () => null }));
jest.mock("../components/calendar/CalendarHintHost", () => ({ CalendarHintHost: () => null }));
jest.mock("../components/PasskeyInvite", () => ({ PasskeyInvite: () => null }));
jest.mock("../components/SignInNudge", () => ({ SignInNudge: () => null, markSignInNudgeSeen: jest.fn(async () => undefined) }));
jest.mock("../components/TabHeader", () => ({ HeaderBell: () => null }));
jest.mock("../lib/appLinks", () => ({ listenForAppLinks: () => () => {}, flushPendingLink: () => false }));
jest.mock("../screens/BootScreen", () => ({ BootScreen: () => null }));
jest.mock("../screens/LockScreen", () => ({ LockScreen: () => null }));
jest.mock("../screens/auth/LoginScreen", () => ({ LoginScreen: () => null }));
jest.mock("../screens/auth/RegisterScreen", () => ({ RegisterScreen: () => null }));
jest.mock("../screens/auth/ConsentScreen", () => ({ ConsentScreen: () => null }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const current = () => navigationRef.getCurrentRoute()?.name;

async function settle() {
  // Der Stapel reagiert auf den Tipp aufs Tab erst im nächsten Bild (requestAnimationFrame).
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 30));
  });
}

async function renderApp() {
  await render(<AppNavigator />);
  await settle();
}

beforeEach(() => {
  mockAuth.user = { id: "u-1", username: "neonfalke", display_name: "NeonFalke", role: "player" };
  mockUnread.value = 3;
});

test("fünf Tabs in dieser Reihenfolge: Home · Events · Community · Verein · Einstellungen - die Zahl an Community zählt ungelesene Chats", async () => {
  await renderApp();
  // Die Namen stehen in Großbuchstaben im Text selbst (#1296: so misst Android richtig, kein „COMMUNI…“).
  const labels = ["HOME", "EVENTS", "COMMUNITY", "VEREIN", "EINSTELLUNGEN"];
  for (const label of labels) expect(screen.getByText(label)).toBeTruthy();
  for (const id of ["tab-home", "tab-events", "tab-community", "tab-verein", "tab-profile"]) expect(screen.getByTestId(id)).toBeTruthy();
  expect(screen.queryByText("Mehr")).toBeNull();
  expect(screen.queryByText("Teams")).toBeNull();
  expect(screen.getByText("3")).toBeTruthy();
  expect(current()).toBe("Dashboard");
});

test("als Gast dieselben fünf Tabs - ohne Zahl", async () => {
  mockAuth.user = null;
  mockUnread.value = 0;
  await renderApp();
  for (const label of ["HOME", "EVENTS", "COMMUNITY", "VEREIN", "EINSTELLUNGEN"]) expect(screen.getByText(label)).toBeTruthy();
  expect(screen.queryByText("3")).toBeNull();
});

test("Home → News → Zurück: die News legt sich über Home, der Tab springt nicht", async () => {
  await renderApp();
  await act(async () => {
    nav.navigate("NewsDetail", { id: "herbst-lan" });
  });
  expect(current()).toBe("NewsDetail");
  expect(currentTab()).toBe("HomeTab");
  // Auch ein Turnier und ein Spielerprofil aus Home bleiben in Home.
  await act(async () => {
    nav.navigate("TournamentDetail", { id: "fc26" });
  });
  await act(async () => {
    nav.navigate("PublicProfile", { username: "kiwikomet" });
  });
  expect(currentTab()).toBe("HomeTab");
  await act(async () => {
    navigationRef.goBack();
    navigationRef.goBack();
    navigationRef.goBack();
  });
  expect(current()).toBe("Dashboard");
});

test("Benachrichtigung bei offenem Tab Events: öffnet über Events; zweimal auf den Tab: zur Übersicht", async () => {
  await renderApp();
  await fireEvent.press(screen.getByTestId("tab-events"));
  await settle();
  expect(current()).toBe("TournamentList");

  await act(async () => {
    navigateToNotification({ id: "n1", kind: "team_chat_message", meta: { team_id: "t-1" }, title: "Neue Teamnachricht", read: false } as never);
  });
  expect(current()).toBe("TeamChat");
  expect(currentTab()).toBe("EventsTab");
  await act(async () => {
    navigateToUrl("/news/herbst-lan");
  });
  expect(current()).toBe("NewsDetail");
  expect(currentTab()).toBe("EventsTab");
  // Dienstplan (#2635 Stufe 3): „Dein Dienstplan“ öffnet „Mein Dienst“ - nicht mehr die Glocke.
  await act(async () => {
    expect(navigateToNotification({ id: "n2", kind: "duty_roster", meta: { event_id: "e-1", category: "duty_roster" }, url: "/dienst/winterfest", title: "Winterfest: Dein Dienstplan", read: false } as never)).toBe(true);
  });
  expect(navigationRef.getCurrentRoute()).toMatchObject({ name: "EventDuty", params: { id: "winterfest" } });
  expect(currentTab()).toBe("EventsTab");

  // Erster Tipp auf den aktiven Tab: zurück zur Übersicht (der zweite rollt die Liste nach oben).
  await fireEvent.press(screen.getByTestId("tab-events"));
  await settle();
  expect(current()).toBe("TournamentList");
  expect(currentTab()).toBe("EventsTab");
});

test("#994, #2059: in Mein Bereich öffnen Freundesprofile im Tab; „Erfolg freigeschaltet“ legt das eigene Profil über den Tab", async () => {
  await renderApp();
  // Der fünfte Tab heißt seit #2753 „Einstellungen“ (vorher „Mein Bereich“, #2059) - seine Kennung bleibt.
  expect(screen.getByTestId("tab-profile")).toHaveTextContent("EINSTELLUNGEN");
  await fireEvent.press(screen.getByTestId("tab-profile"));
  await settle();
  expect(current()).toBe("MeinBereich");
  await act(async () => {
    nav.navigate("PublicProfile", { username: "kiwikomet" });
  });
  expect(current()).toBe("PublicProfile");
  expect(currentTab()).toBe("ProfileTab");
  await act(async () => {
    navigationRef.goBack();
  });
  expect(current()).toBe("MeinBereich");

  await fireEvent.press(screen.getByTestId("tab-events"));
  await settle();
  await act(async () => {
    openDetail("OwnProfile", { tab: "achievements" });
  });
  // Über dem Tab, in dem man gerade ist - „Zurück“ führt dorthin.
  expect(currentTab()).toBe("EventsTab");
  expect(navigationRef.getCurrentRoute()).toMatchObject({ name: "OwnProfile", params: { tab: "achievements" } });
  await act(async () => {
    navigationRef.goBack();
  });
  expect(current()).toBe("TournamentList");
  await act(async () => {
    openTab("MeinBereich");
  });
  expect([currentTab(), current()]).toEqual(["ProfileTab", "MeinBereich"]);
});

test("#2059: jede Gruppe von Mein Bereich ist eine eigene Seite - ein neuer Anker bleibt auf ihr", async () => {
  await renderApp();
  await fireEvent.press(screen.getByTestId("tab-profile"));
  await settle();
  await act(async () => {
    expect(navigateToUrl("/mein-bereich/konto")).toBe(true);
  });
  expect(navigationRef.getCurrentRoute()).toMatchObject({ name: "MeinBereichGruppe", params: { gruppe: "konto" } });
  await act(async () => {
    expect(navigateToUrl("/mein-bereich/datenschutz?tab=loeschung")).toBe(true);
  });
  expect(navigationRef.getCurrentRoute()).toMatchObject({ name: "MeinBereichGruppe", params: { gruppe: "datenschutz", ziel: "loeschung" } });
  await act(async () => {
    navigationRef.goBack();
  });
  expect(navigationRef.getCurrentRoute()).toMatchObject({ name: "MeinBereichGruppe", params: { gruppe: "konto" } });
  expect(detailRouteId("MeinBereichGruppe", { gruppe: "konto", ziel: "passwort" })).toBe("konto");
});

test("alte Adressen öffnen den neuen Tab: /verein, /messages, /teams, /fastlap", async () => {
  await renderApp();
  const cases: Array<[string, string, string]> = [
    ["/verein", "VereinTab", "VereinHub"],
    ["/messages", "CommunityTab", "CommunityHub"],
    ["/teams", "CommunityTab", "CommunityHub"],
    ["/fastlap", "EventsTab", "TournamentList"],
    ["/mein-bereich", "ProfileTab", "MeinBereich"],
    ["/", "HomeTab", "Dashboard"],
  ];
  for (const [url, tabName, screenName] of cases) {
    await act(async () => {
      expect(navigateToUrl(url)).toBe(true);
    });
    expect([url, currentTab(), current()]).toEqual([url, tabName, screenName]);
  }
  expect(navigationRef.getCurrentRoute()?.params).toBeUndefined();
  await act(async () => {
    navigateToUrl("/teams");
  });
  expect(navigationRef.getCurrentRoute()).toMatchObject({ name: "CommunityHub", params: { section: "teams" } });
  expect(screen.getAllByText(/^Seite /).length).toBeGreaterThan(0);
  expect(Text).toBeTruthy();
});

test("über Anmelden: ein Link geht zurück in die Tabs - keine zweite Ebene darunter", async () => {
  await renderApp();
  await act(async () => {
    openSignIn();
  });
  expect(current()).toBe("Login");
  await act(async () => {
    navigateToUrl("/news/herbst-lan");
  });
  expect(current()).toBe("NewsDetail");
  expect(navigationRef.getRootState()?.routes.map((route) => route.name)).toEqual(["Main"]);
  await act(async () => {
    openSignIn();
  });
  await act(async () => {
    navigateToUrl("/verein");
  });
  expect([currentTab(), current()]).toEqual(["VereinTab", "VereinHub"]);
  expect(navigationRef.getRootState()?.routes.map((route) => route.name)).toEqual(["Main"]);
});

test("News A → News B legt B als eigene Seite darüber, Zurück führt zu A - kein Inhalt von A unter B (#1000)", async () => {
  await renderApp();
  const params = () => navigationRef.getCurrentRoute()?.params as { id?: string; username?: string } | undefined;
  const key = () => navigationRef.getCurrentRoute()?.key;
  await act(async () => {
    nav.navigate("NewsDetail", { id: "a" });
  });
  const keyA = key();
  await act(async () => {
    nav.navigate("NewsDetail", { id: "b" });
  });
  expect(params()?.id).toBe("b");
  expect(key()).not.toBe(keyA);
  // Dieselbe Kennung noch einmal: keine zweite Seite.
  await act(async () => {
    nav.navigate("NewsDetail", { id: "b" });
  });
  await act(async () => {
    navigationRef.goBack();
  });
  expect(params()?.id).toBe("a");
  expect(key()).toBe(keyA);
  // Ebenso Profile - und jeder andere Detail-Screen mit Kennung (siehe unten).
  await act(async () => {
    nav.navigate("PublicProfile", { username: "kiwikomet" });
  });
  const profileKey = key();
  await act(async () => {
    nav.navigate("PublicProfile", { username: "neonfalke" });
  });
  expect(key()).not.toBe(profileKey);
  await act(async () => {
    navigationRef.goBack();
  });
  expect(params()?.username).toBe("kiwikomet");
});

test("jeder Detail-Screen mit Kennung hat eine eigene Seite je Kennung (#1000)", () => {
  expect(detailRouteId("NewsDetail", { id: "a" })).toBe("a");
  expect(detailRouteId("EventDetail", { id: "e-1", returnTournament: "t" })).toBe("e-1");
  expect(detailRouteId("TournamentLead", { id: "t-1", spiel: "m-2" })).toBe("t-1");
  expect(detailRouteId("PublicProfile", { username: "kiwi" })).toBe("kiwi");
  expect(detailRouteId("DirectThread", { userId: "u-9" })).toBe("u-9");
  expect(detailRouteId("GalleryViewer", { albumId: "al-1", index: 3 })).toBe("al-1");
  // Saison einer Serie (#1945): Spur und Saison zusammen sind die Kennung.
  expect(detailRouteId("ReferenceSeason", { lineage: "prl", season: "2026" })).toBe("prl/2026");
  // Runde (#1974): Runde 3 und Runde 4 sind zwei Seiten - der Lauf ist nur ein Reiter derselben Seite.
  expect(detailRouteId("ReferenceRound", { lineage: "prl", season: "2026", round: 3 })).toBe("prl/2026/3");
  expect(detailRouteId("ReferenceRound", { lineage: "prl", season: "2026", round: 3, session: "sprint" })).toBe("prl/2026/3");
  // Gesamtwertung (#2173): Liga und Season sind die Kennung, die Liga N ist ein Reiter derselben Seite.
  expect(detailRouteId("LeagueOverall", { league: "cod", season: "season-2", level: 2 })).toBe("cod/season-2");
  expect(detailRouteId("OwnProfile", undefined)).toBeUndefined();
  expect(detailRouteId("NewsDetail", undefined)).toBeUndefined();
});

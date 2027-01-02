import React from "react";
import { AccessibilityInfo, Animated } from "react-native";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { breaksInsideWord, DashboardScreen, HeroTitle } from "./DashboardScreen";

// Gestaffelte Listen (#1085) auf „Start“: die Karten jedes Abschnitts blenden beim ersten Erscheinen nacheinander ein
// (70 ms je Stelle, höchstens acht Stufen) - nicht noch einmal, wenn der Screen neu lädt (Fokus, Live-Änderung,
// Ziehen), und mit „Bewegung reduzieren“ gar nicht.

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  responseFromCache: () => false,
}));
const mockAuth = { user: { id: "u1", username: "anna", display_name: "Anna" }, refreshMe: jest.fn(async () => undefined) };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
const mockLive: { refresh: () => unknown } = { refresh: () => undefined };
jest.mock("../../realtime/LiveChangesProvider", () => ({
  useLiveRefresh: (callback: () => unknown) => {
    mockLive.refresh = callback;
  },
}));
jest.mock("@react-navigation/native", () => {
  const { useEffect } = jest.requireActual("react");
  return {
    ...jest.requireActual("@react-navigation/native"),
    useFocusEffect: (effect: () => void) => useEffect(() => effect(), [effect]),
    useIsFocused: () => true,
  };
});
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
// Das Bild zeichnet nichts; ohne Adresse steht sein Rückfall (die Spiel-Plakette, #1317). Die Adressen merkt sich der Test.
const mockImageUris: Array<string | null | undefined> = [];
jest.mock("../../components/MediaImage", () => ({
  MediaImage: ({ uri, fallback }: { uri?: string | null; fallback?: unknown }) => {
    mockImageUris.push(uri);
    return uri ? null : fallback;
  },
}));
jest.mock("../../seasons/anchors", () => ({ SeasonPerch: () => null, useSeasonOverlay: () => null }));
jest.mock("../../seasons/SeasonStage", () => ({ SeasonBackdropSlot: () => null, SeasonEdgeSlot: () => null, SeasonWidgetSlot: () => null }));
jest.mock("../../advent/entry", () => ({ AdventHint: () => null }));
jest.mock("../../components/YearReviewCard", () => ({ YearReviewCard: () => null }));
jest.mock("../../components/league/MyNextMatchCard", () => ({ MyNextMatchCard: () => null }));
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: jest.fn() }));
jest.mock("../../lib/openLink", () => ({ openLink: jest.fn() }));
// Die Frage nach Benachrichtigungen (#1208): die Startseite meldet ihre Anmeldungen (eigene und die des Teams).
const mockAfterDashboard = jest.fn(async (..._args: unknown[]) => false);
jest.mock("../../notifications/pushPrompt", () => ({
  ...jest.requireActual("../../notifications/pushPrompt"),
  afterDashboard: (...args: unknown[]) => mockAfterDashboard(...args),
}));

const navigation = { navigate: jest.fn() } as never;
const route = { key: "dashboard", name: "Dashboard" } as never;

const actions = Array.from({ length: 10 }, (_, index) => ({ id: `a${index}`, type: "checkin", label: `Aktion ${index}`, target_type: "tournament", target_id: `t${index}` }));
const tournaments = [0, 1].map((index) => ({ id: `t${index}`, title: `Cup ${index}`, start_date: `2030-03-0${index + 1}T18:00:00Z`, status: "registration_open" }));
const post = (index: number) => ({ id: `n${index}`, title: `Beitrag ${index}`, published_at: "2030-01-01T10:00:00Z" });

let dashboard: Record<string, unknown> = {};
let timing: jest.SpyInstance;

/** Versätze der Listen-Einblendungen (240 ms auf volle Deckkraft) in der Reihenfolge, in der die Karten starten. */
function fadeDelays() {
  return timing.mock.calls.map(([, config]) => config).filter((config) => config.duration === 240 && config.toValue === 1).map((config) => config.delay);
}

/** Die Hülle, die eine Karte einblendet: der nächste Vorfahr mit eigener Deckkraft. */
function fadeStyle(text: string) {
  let node = screen.getByText(text).parent;
  while (node && !(node.props.style && !Array.isArray(node.props.style) && "opacity" in node.props.style)) node = node.parent;
  return node?.props.style;
}

function answer(path: string) {
  if (path === "/mobile/dashboard") return { data: dashboard };
  return { data: { open: false } };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockImageUris.length = 0;
  jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(false);
  timing = jest.spyOn(Animated, "timing");
  dashboard = { me: { tournaments, events: [], matches: [], staff_matches: [], actions }, public: { tournaments: [], events: [] }, news: [post(1), post(2)], streams: [] };
  mockGet.mockImplementation(async (path: string) => answer(path));
});
afterEach(() => timing.mockRestore());

test("jeder Abschnitt baut sich nacheinander auf - Neuladen startet nichts neu", async () => {
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Beitrag 2")).toBeTruthy());
  // Offene Aktionen (zehn, ab der neunten ohne weiteren Versatz), dann die nächsten Termine, dann die News.
  expect(fadeDelays()).toEqual([0, 70, 140, 210, 280, 350, 420, 490, 560, 560, 0, 70, 0, 70]);
  expect(fadeStyle("Aktion 0")).toEqual({ opacity: 0, transform: [{ translateY: 8 }] });

  // Live-Änderung oder Fokus: dieselben Karten, nichts beginnt von vorn.
  timing.mockClear();
  await act(async () => {
    await mockLive.refresh();
  });
  expect(fadeDelays()).toEqual([]);

  // Ein neuer Beitrag steht oben: nur er blendet ein.
  dashboard = { ...dashboard, news: [post(3), post(1), post(2)] };
  await act(async () => {
    await mockLive.refresh();
  });
  expect(screen.getByText("Beitrag 3")).toBeTruthy();
  expect(fadeDelays()).toEqual([0]);
});

test("mit „Bewegung reduzieren“ stehen die Karten sofort da", async () => {
  jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(true);
  let release = () => {};
  const loaded = new Promise<void>((resolve) => {
    release = resolve;
  });
  mockGet.mockImplementation(async (path: string) => {
    await loaded;
    return answer(path);
  });
  await render(<DashboardScreen navigation={navigation} route={route} />);
  // Die Antwort des Handys liegt vor, das Dashboard kommt danach.
  await act(async () => {
    release();
  });
  await waitFor(() => expect(screen.getByText("Beitrag 2")).toBeTruthy());
  expect(fadeDelays()).toEqual([]);
  expect(fadeStyle("Aktion 9")).toEqual({ opacity: 1, transform: [{ translateY: 0 }] });
  expect(fadeStyle("Cup 1")).toEqual({ opacity: 1, transform: [{ translateY: 0 }] });
  expect(fadeStyle("Beitrag 1")).toEqual({ opacity: 1, transform: [{ translateY: 0 }] });
});

// Geräteprobe vor 1.4.0: im Advent nimmt der Kranz neben „Gast“ so viel Platz, dass Android „Willkommen“ als
// „Willkomm|en“ umbrach. Der Titel wird kleiner, solange ein Wort zerrissen ist - Umbrüche an Leerzeichen bleiben.
test("breaksInsideWord erkennt zerrissene Wörter, nicht Umbrüche an Leerzeichen", () => {
  expect(breaksInsideWord([{ text: "Willkomm" }, { text: "en" }])).toBe(true);
  expect(breaksInsideWord([{ text: "Leon " }, { text: "King" }])).toBe(false);
  expect(breaksInsideWord([{ text: "Jürgen Österreic" }, { text: "her" }])).toBe(true);
  expect(breaksInsideWord([{ text: "Willkommen" }])).toBe(false);
  expect(breaksInsideWord([])).toBe(false);
});

test("der Titel der Begrüßungskarte wird kleiner, bis kein Wort mehr zerrissen ist - neuer Text beginnt groß", async () => {
  const view = await render(<HeroTitle text="Willkommen" />);
  const title = () => screen.getByTestId("dashboard-hero-title");
  expect(title()).toHaveStyle({ fontSize: 30 });
  const layout = (lines: string[]) => fireEvent(title(), "textLayout", { nativeEvent: { lines: lines.map((text) => ({ text })) } });

  await layout(["Willkomm", "en"]);
  expect(title()).toHaveStyle({ fontSize: 29 });
  await layout(["Willkomm", "en"]);
  await layout(["Willkomm", "en"]);
  expect(title()).toHaveStyle({ fontSize: 26 });
  // Passt es in eine Zeile, bleibt die Größe.
  await layout(["Willkommen"]);
  expect(title()).toHaveStyle({ fontSize: 26 });
  // Nie kleiner als 55 %.
  for (let step = 0; step < 20; step += 1) await layout(["Willkomm", "en"]);
  expect(title()).toHaveStyle({ fontSize: 17 });

  // Ein Name mit Leerzeichen darf zweizeilig bleiben; neuer Text beginnt wieder bei voller Größe.
  await view.rerender(<HeroTitle text="Leon King" />);
  expect(title()).toHaveStyle({ fontSize: 30 });
  await layout(["Leon ", "King"]);
  expect(title()).toHaveStyle({ fontSize: 30 });
});

// Auf dem Gerät kommt der Adventkranz erst nach dem Laden der Saisons dazu: die Spalte wird schmaler, Android meldet
// die zerrissenen Zeilen und die neue Breite im selben Durchgang - das Verkleinern darf dabei nicht verloren gehen.
test("wird die Spalte schmaler, bleibt das Verkleinern - wird sie breiter, beginnt der Titel wieder groß", async () => {
  await render(<HeroTitle text="Willkommen" />);
  const title = () => screen.getByTestId("dashboard-hero-title");
  const width = (value: number) => fireEvent(title(), "layout", { nativeEvent: { layout: { x: 0, y: 0, width: value, height: 40 } } });
  const layout = (lines: string[]) => fireEvent(title(), "textLayout", { nativeEvent: { lines: lines.map((text) => ({ text })) } });

  await width(205);
  await layout(["Willkommen"]);
  expect(title()).toHaveStyle({ fontSize: 30 });
  // Der Kranz erscheint: erst die Zeilen, dann die Breite (Reihenfolge wie auf dem Gerät möglich).
  await layout(["Willkomm", "en"]);
  await width(116);
  expect(title()).toHaveStyle({ fontSize: 29 });
  // Der Kranz verschwindet wieder: mehr Platz, volle Größe.
  await width(205);
  expect(title()).toHaveStyle({ fontSize: 30 });
});

// Rückmeldung (#1196): „Wie war …?“ steht unter den offenen Aktionen und öffnet das Bewerten.
test("die Frage nach dem Turnier öffnet das Bewerten", async () => {
  jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(true);
  dashboard = {
    me: { tournaments: [], events: [], matches: [], staff_matches: [], actions: [{ id: "feedback-tournament-t-old", type: "feedback", label: "Wie war der Herbst-Cup?", detail: "Kurz bewerten – das sieht nur der Verein", target_type: "feedback", target_id: "tournament:t-old" }] },
    public: { tournaments: [], events: [] }, news: [], streams: [], season: null, stats: { open_actions: 1 },
  };
  mockGet.mockImplementation((path: string) => Promise.resolve({ data: path === "/feedback/open"
    ? { items: [{ kind: "tournament", target_id: "t-old", title: "Herbst-Cup", question: "Wie war der Herbst-Cup?", day: "2026-10-17" }], tags: ["Ablauf"], text_max: 280 }
    : path === "/mobile/dashboard" ? dashboard : {} }));
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Wie war der Herbst-Cup?")).toBeTruthy());
  expect(screen.queryByTestId("feedback-sheet")).toBeNull();
  await fireEvent.press(screen.getByText("Wie war der Herbst-Cup?"));
  await waitFor(() => expect(screen.getByTestId("feedback-sheet")).toBeTruthy());
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/feedback/open"));
});

// In Klärung (#1134): ein Spiel mit Dispute bleibt unter „Meine aktiven Matches“ - und steht bei der Turnierleitung
// rot mit „Dispute prüfen“.
test("Spiele in Klärung bleiben sichtbar - beim Spieler und bei der Turnierleitung", async () => {
  const disputed = { id: "m-own", status: "disputed", disputed: true, needs_result: true, tournament_title: "Mario Kart Cup" };
  const staffRow = { id: "m-staff", status: "disputed", disputed: true, needs_result: true, can_submit_result: true, tournament_title: "Smash Cup" };
  dashboard = { ...dashboard, me: { tournaments: [], events: [], matches: [disputed], staff_matches: [staffRow], actions: [] } };
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-disputed-m-own")).toBeTruthy());
  expect(screen.getByText("Wartet auf Entscheidung")).toBeTruthy();
  expect(screen.getAllByText("In Klärung").length).toBe(2);
  expect(screen.getByTestId("match-disputed-m-staff")).toBeTruthy();
  expect(screen.getByText("Dispute prüfen")).toBeTruthy();
});

// Kleinigkeiten (#1139): die Match-Karte zeigt Datum und Uhrzeit, die Station im Klartext.
test("Match-Karte mit Datum und Uhrzeit und Station im Klartext", async () => {
  const match = { id: "m-when", status: "scheduled", scheduled_at: "2030-03-02T17:00:00Z", tournament_title: "Mario Kart Cup",
    opponent_name: "LunaByte", station_text: "Station 3 · Switch 2", station_label: "3 - switch2" };
  dashboard = { ...dashboard, me: { tournaments: [], events: [], matches: [match], staff_matches: [], actions: [] } };
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-when-m-when")).toBeTruthy());
  expect(screen.getByTestId("match-when-m-when")).toHaveTextContent("Sa 2. März 2030 · 18:00");
  expect(screen.getByText("LunaByte · Station 3 · Switch 2")).toBeTruthy();
});

// Turniertag (#1169): Das Dashboard sagt der Bühne, ob ein eigenes Spiel aufgerufen ist - dann pausiert die Deko überall.
test("ein aufgerufenes eigenes Spiel pausiert die Saison-Deko, ein geplantes nicht", async () => {
  const { clearOwnMatches, ownMatchesPaused } = require("../../seasons/matchPause");
  clearOwnMatches();
  const called = { id: "m-call", status: "ready", live_state: "called", tournament_title: "Mario Kart Cup", station_text: "Station 3 · Switch 2" };
  dashboard = { ...dashboard, me: { tournaments: [], events: [], matches: [called], staff_matches: [], actions: [] } };
  const first = await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(ownMatchesPaused()).toBe(true));
  await first.unmount();
  dashboard = { ...dashboard, me: { tournaments: [], events: [], matches: [{ ...called, live_state: null, status: "scheduled" }], staff_matches: [], actions: [] } };
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(ownMatchesPaused()).toBe(false));
  clearOwnMatches();
});

// Das Event als Klammer (#1182): auf „Start“ ist die LAN mit ihren Turnieren eine Karte, nicht drei.
test("ein Event mit seinen Turnieren ist auf „Start“ eine Karte", async () => {
  const lan = { id: "e-lan", slug: "herbst-lan", title: "Herbst-LAN", name: "Herbst-LAN", start_date: "2030-03-10T08:00:00Z", status: "registration_open" };
  const rocket = { id: "t-rocket", slug: "rocket-cup", title: "Rocket Cup", start_date: "2030-03-11T12:00:00Z", status: "registration_open", event: { id: "e-lan", name: "Herbst-LAN" } };
  const kart = { id: "t-kart", slug: "kart-cup", title: "Kart Cup", start_date: "2030-03-10T10:00:00Z", status: "registration_open", event_id: "e-lan" };
  dashboard = { ...dashboard, me: { tournaments: [...tournaments, rocket, kart], events: [lan], matches: [], staff_matches: [], actions: [] } };
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Herbst-LAN")).toBeTruthy());
  expect(screen.queryByText("Rocket Cup")).toBeNull();
  expect(screen.queryByText("Kart Cup")).toBeNull();
  expect(screen.getByText(/2 Turniere: Kart Cup, Rocket Cup/)).toBeTruthy();
  expect(screen.getByText("Cup 0")).toBeTruthy();
});

test("Benachrichtigungen (#1208): die Startseite meldet ihre Anmeldungen - ein neu angemeldetes Team ist der Anlass zu fragen", async () => {
  dashboard = { ...dashboard, me: { tournaments, events: [{ id: "e-lan", title: "Herbst-LAN", start_date: "2030-03-10T08:00:00Z" }], matches: [], staff_matches: [], actions: [] } };
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(mockAfterDashboard).toHaveBeenCalledWith("u1", expect.objectContaining({
    tournaments: expect.arrayContaining([expect.objectContaining({ id: "t0" }), expect.objectContaining({ id: "t1" })]),
    events: [expect.objectContaining({ id: "e-lan" })],
  })));
});

// Spiel-Plakette (#1317): die nächsten Termine zeigen das Spiel als Kürzel auf seiner Farbe - nicht das Cover als Bild.
test("ein Turnier unter den nächsten Terminen trägt die Plakette statt des Covers", async () => {
  const game = { id: "mk8", name: "Mario Kart 8", short_name: "MK8", plaque_color: "#E60012", cover_url: "/uploads/mk8-cover.jpg", logo_url: "/uploads/mk8-logo.png" };
  dashboard = { ...dashboard, me: { ...(dashboard.me as object), tournaments: [{ ...tournaments[0], game }] } };
  await render(<DashboardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Cup 0")).toBeTruthy());
  expect(screen.getByTestId("content-game-plaque", { includeHiddenElements: true })).toBeTruthy();
  expect(screen.getByText("MK8", { includeHiddenElements: true })).toBeTruthy();
  expect(mockImageUris).not.toContain("/uploads/mk8-cover.jpg");
  expect(mockImageUris).not.toContain("/uploads/mk8-logo.png");
});

// Datums-Kachel (#1318): zwei Event-Tage unter 24 Stunden (Fr 18:00 bis Sa 16:00) sind ein Zeitraum wie im Web. Am Samstag
// ist `date` der nächste Tag - die Karte nennt dann nicht „Fr 8“ mit der Uhrzeit des Samstags, sondern den ganzen Zeitraum.
test("ein Event über zwei Tage unter 24 Stunden zeigt auf „Start“ den Zeitraum und keine Uhrzeit eines anderen Tages", async () => {
  const night = {
    id: "e-night", slug: "nacht-lan", title: "Nacht-LAN", name: "Nacht-LAN", start_date: "2030-03-08T17:00:00Z", end_date: "2030-03-09T15:00:00Z", status: "registration_open",
    schedule: { multi_day: true, count: 2, label: "2 Tage · Fr – Sa", range_label: "", next_at: "2030-03-09T09:00:00Z", now: { state: "before", text: "" }, days: [
      { index: 1, date: "2030-03-08", start_at: "2030-03-08T17:00:00Z", end_at: "2030-03-08T22:00:00Z", state: "done" },
      { index: 2, date: "2030-03-09", start_at: "2030-03-09T09:00:00Z", end_at: "2030-03-09T15:00:00Z", state: "upcoming" },
    ] },
  };
  dashboard = { ...dashboard, me: { tournaments: [], events: [night], matches: [], staff_matches: [], actions: [] } };
  await render(<DashboardScreen navigation={navigation} route={route} />);
  const card = await screen.findByLabelText(/^Event, Nacht-LAN, Freitag, 8\. März 2030 bis Samstag, 9\. März 2030/);
  expect(within(card).getByTestId("content-date-tile", { includeHiddenElements: true })).toHaveTextContent(/8\.–9\.Mär$/);
  expect(within(card).queryByTestId("content-clock")).toBeNull();
  expect(within(card).queryByText("10:00")).toBeNull();
});

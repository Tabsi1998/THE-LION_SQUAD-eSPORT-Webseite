import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { TournamentDetailScreen } from "./TournamentDetailScreen";
import { expectLateAnswerDiscarded } from "./lateAnswer.testkit";

// Turnier nur mit Event-Anmeldung (#875): wer einzeln antritt und nicht beim Event angemeldet ist, bekommt statt
// „Zum Turnier anmelden“ den Weg zum Event; angemeldet geht es normal weiter. Teams sehen, wie viele beim Event sein
// müssen - geprüft wird das Team beim Anmelden auf dem Server.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args), delete: jest.fn() },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
// Ein festes Objekt: der Screen lädt neu, wenn sich `user` ändert - ein neues Objekt je Render wäre eine Endlosschleife.
const mockAuth = { user: { id: "u-1", username: "paula" } };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
const mockGuest = { value: false };
jest.mock("../../live", () => ({ isGuestUser: () => mockGuest.value }));
const mockOpenSignIn = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: (...args: unknown[]) => mockOpenSignIn(...args) }));
jest.mock("../../realtime/LiveChangesProvider", () => ({ useLiveRefresh: () => {} }));
jest.mock("../../seasons/anchors", () => ({ useSeasonOverlay: () => null, SeasonAnchor: ({ children }: { children?: React.ReactNode }) => children ?? null }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
// Die Frage nach Benachrichtigungen (#1208): hier nur, wann die Seite sie anstößt.
const mockAfterOwn = jest.fn();
jest.mock("../../notifications/pushPrompt", () => ({
  ...jest.requireActual("../../notifications/pushPrompt"),
  afterOwnRegistration: (...args: unknown[]) => mockAfterOwn(...args),
}));
// Der Kalender-Knopf als Marke: da, wenn die Seite ihm einen Termin gibt (#1221).
jest.mock("../../components/AddToCalendarButton", () => ({
  AddToCalendarButton: ({ item, items }: { item?: unknown; items?: unknown[] | null }) => {
    const { createElement } = jest.requireActual("react");
    const { Text } = jest.requireActual("react-native");
    return item || items?.length ? createElement(Text, { testID: "add-to-calendar" }, "In meinen Kalender") : null;
  },
}));

const navigate = jest.fn();
const navigation = { navigate, setOptions: jest.fn(), getParent: () => ({ navigate }) } as never;
const route = { key: "t", name: "TournamentDetail", params: { id: "cup" } } as never;

const GATE = { required: true, event: { id: "e1", name: "Vereins-LAN", slug: "vereins-lan" }, registered: false, team_need: 1 };
const TOURNAMENT = {
  id: "t1", slug: "cup", title: "LAN-Cup", status: "registration_open", registration_enabled: true, team_mode: "solo", team_size: 1,
  max_participants: 16, participant_count: 0, public_phase: { state: "registration_open", label: "Anmeldung offen" }, event_gate: GATE,
};

function answer(tournament: Record<string, unknown>) {
  mockGet.mockImplementation((path: string) => {
    if (path === "/tournaments/cup") return Promise.resolve({ data: tournament });
    if (path.endsWith("/bracket")) return Promise.resolve({ data: {} });
    return Promise.resolve({ data: [] });
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  mockGuest.value = false;
});

// Gast zuerst (#918): statt „bitte einloggen“ gleich der Weg zum Konto - danach geht es zurück zu diesem Turnier.
test("als Gast: „Anmelden oder registrieren“ statt der Anmeldung, kein Turnier-Chat", async () => {
  mockGuest.value = true;
  answer({ ...TOURNAMENT, event_gate: null, show_chat: true });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-sign-in")).toBeTruthy());
  expect(screen.getByText("Teilnehmen kannst du mit einem Konto.")).toBeTruthy();
  expect(screen.queryByText("Zum Turnier anmelden")).toBeNull();
  expect(screen.queryByText("Turnier-Chat öffnen")).toBeNull();
  await fireEvent.press(screen.getByTestId("tournament-sign-in"));
  expect(mockOpenSignIn).toHaveBeenCalledTimes(1);
});

test("ohne Event-Anmeldung: der Hinweis und „Zuerst beim Event anmelden“ führen zum Event", async () => {
  answer(TOURNAMENT);
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-event-gate")).toBeTruthy());
  expect(screen.getByTestId("tournament-event-gate")).toHaveTextContent("Anmeldung nur mit Event-Anmeldung: Melde dich zuerst beim Event „Vereins-LAN“ an.");
  expect(screen.queryByText("Zum Turnier anmelden")).toBeNull();
  await fireEvent.press(screen.getByTestId("tournament-event-first"));
  // Mit returnTournament geht es nach der Event-Anmeldung hierher zurück (#1184).
  expect(navigate).toHaveBeenCalledWith("EventDetail", { id: "vereins-lan", returnTournament: "cup" });
});

test("beim Event angemeldet: die Turnieranmeldung ist frei", async () => {
  answer({ ...TOURNAMENT, event_gate: { ...GATE, registered: true } });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Zum Turnier anmelden")).toBeTruthy());
  expect(screen.getByTestId("tournament-event-gate")).toHaveTextContent("Du bist beim Event „Vereins-LAN“ angemeldet – die Turnieranmeldung ist frei.");
  expect(screen.queryByTestId("tournament-event-first")).toBeNull();
});

test("Map-Pool (#1616): mit Spiel der Pool des Turniers und einer Phase mit eigenem Pool; ohne Spiel keine Anfrage", async () => {
  mockGet.mockImplementation((path: string) => {
    if (path === "/tournaments/cup") return Promise.resolve({ data: { ...TOURNAMENT, event_gate: null, game_id: "bo7" } });
    if (path === "/map-pools/tournaments/cup") {
      return Promise.resolve({ data: {
        game_id: "bo7",
        tournament: { modes: [{ mode: "snd", label: "Suchen & Zerstören", maps: [{ map_id: "hafen", name: "Hafenkante", image_url: null }] }] },
        stages: [{ stage_id: "s2", name: "Finale", pool: { origin: "stage", modes: [{ mode: "snd", label: "Suchen & Zerstören", maps: [{ map_id: "glut", name: "Glutsenke" }] }] } }],
      } });
    }
    if (path.endsWith("/bracket")) return Promise.resolve({ data: {} });
    return Promise.resolve({ data: [] });
  });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-map-pools")).toBeTruthy());
  expect(screen.getByText("Map-Pool")).toBeTruthy();
  expect(screen.getByText("Map-Pool · Finale")).toBeTruthy();
  expect(screen.getByLabelText("Hafenkante")).toBeTruthy();
  expect(screen.getByLabelText("Glutsenke")).toBeTruthy();

  mockGet.mockClear();
  answer({ ...TOURNAMENT, event_gate: null });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Zum Turnier anmelden")).toBeTruthy());
  expect(mockGet).not.toHaveBeenCalledWith("/map-pools/tournaments/cup");
  expect(screen.queryByTestId("tournament-map-pools")).toBeNull();
});

test("Teams sehen, wie viele beim Event sein müssen; ohne Schalter kein Hinweis", async () => {
  answer({ ...TOURNAMENT, team_mode: "team", team_size: 5, event_gate: { ...GATE, team_need: 5 } });
  const view = await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-event-gate")).toBeTruthy());
  expect(screen.getByTestId("tournament-event-gate")).toHaveTextContent("Anmeldung nur mit Event-Anmeldung: Mindestens 5 Spieler deines Teams müssen beim Event „Vereins-LAN“ angemeldet sein.");
  await view.unmount();
  answer({ ...TOURNAMENT, event_gate: null });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Zum Turnier anmelden")).toBeTruthy());
  expect(screen.queryByTestId("tournament-event-gate")).toBeNull();
});

// Nach dem Ende (#1221): ein beendetes Turnier hat keinen Kalender-Knopf mehr.
test("Kalender-Knopf nur, solange das Turnier nicht vorbei ist", async () => {
  answer({ ...TOURNAMENT, event_gate: null, start_date: "2099-11-14T13:00:00Z" });
  const view = await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("add-to-calendar")).toBeTruthy());
  await view.unmount();
  answer({ ...TOURNAMENT, event_gate: null, start_date: "2026-05-23T19:00:00Z", status: "results_published", public_phase: { state: "results_published", label: "Ergebnisse veröffentlicht" } });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("LAN-Cup")).toBeTruthy());
  expect(screen.queryByTestId("add-to-calendar")).toBeNull();
});

// Vor-Ort-Turniere (#1135): die Turnierleitung checkt ein - kein „Jetzt einchecken“, sondern der Hinweis wie im Web.
test("vor Ort: kein Check-in-Knopf, sondern „Check-in vor Ort bei der Turnierleitung“ mit Zeitfenster; online der Knopf", async () => {
  const checkIn = {
    ...TOURNAMENT, event_gate: null, status: "check_in", public_phase: { state: "check_in", label: "Check-in offen" },
    check_in_from: "2026-11-14T17:00:00Z", check_in_until: "2026-11-14T17:45:00Z",
    my_registration: { id: "reg-1", status: "approved", user_id: "u-1" },
  };
  // Die Uhr steht vor der eingestellten Öffnung (#2173): Der Test hing am echten Datum und wurde nach dem 14.11.2026 rot.
  jest.useFakeTimers({ now: new Date("2026-11-14T16:30:00Z"), advanceTimers: true });
  answer({ ...checkIn, event_mode: "local" });
  const view = await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-checkin-local")).toBeTruthy());
  // Wirksame Zeiten (#1938): der Check-in läuft schon, die eingestellte Öffnung liegt noch vor uns - dann kein „ab …“.
  expect(screen.getByTestId("tournament-checkin-local")).toHaveTextContent(
    "Check-in vor Ort bei der Turnierleitung · bis 14.11.2026, 18:45",
  );
  expect(screen.queryByText("Jetzt einchecken")).toBeNull();
  await view.unmount();

  answer({ ...checkIn, event_mode: "online" });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-checkin")).toBeTruthy());
  expect(screen.queryByTestId("tournament-checkin-local")).toBeNull();
  jest.useRealTimers();
});

// „Jetzt einchecken“ aus der Benachrichtigung (#1165): die Seite checkt nach dem Öffnen einmal ein, nie vor Ort.
describe("Check-in aus der Benachrichtigung (#1165)", () => {
  const open = {
    ...TOURNAMENT, event_gate: null, status: "check_in", public_phase: { state: "check_in", label: "Check-in offen" },
    check_in_from: "2026-11-14T17:00:00Z", check_in_until: "2026-11-14T17:45:00Z",
    my_registration: { id: "reg-1", status: "approved", user_id: "u-1" },
  };
  const fromNotification = (stamp: number) => ({ key: "t", name: "TournamentDetail", params: { id: "cup", checkinAt: stamp } }) as never;

  beforeEach(() => jest.useFakeTimers({ now: new Date("2026-11-14T17:10:00Z"), advanceTimers: true }));
  afterEach(() => jest.useRealTimers());

  test("online checkt die Seite einmal ein, auch wenn sie neu zeichnet", async () => {
    answer({ ...open, event_mode: "online" });
    mockPost.mockResolvedValue({ data: { ok: true, idempotent_replay: false } });
    const view = await render(<TournamentDetailScreen navigation={navigation} route={fromNotification(1)} />);
    await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/tournaments/t1/checkin"));
    await view.rerender(<TournamentDetailScreen navigation={navigation} route={fromNotification(1)} />);
    await waitFor(() => expect(screen.getByTestId("tournament-checkin")).toBeTruthy());
    expect(mockPost).toHaveBeenCalledTimes(1);
  });

  test("schon eingecheckt (Co-Kapitän war schneller): kein zweiter Aufruf, die Seite sagt „Eingecheckt“", async () => {
    answer({ ...open, event_mode: "online", my_registration: { ...open.my_registration, status: "checked_in" } });
    await render(<TournamentDetailScreen navigation={navigation} route={fromNotification(2)} />);
    await waitFor(() => expect(screen.getByText("Du bist angemeldet: Eingecheckt")).toBeTruthy());
    expect(mockPost).not.toHaveBeenCalled();
  });

  test("Fehler: die Seite nennt den Grund", async () => {
    answer({ ...open, event_mode: "online" });
    mockPost.mockRejectedValue(new Error("Der Check-in ist beendet."));
    await render(<TournamentDetailScreen navigation={navigation} route={fromNotification(3)} />);
    await waitFor(() => expect(screen.getByText("Der Check-in ist beendet.")).toBeTruthy());
    expect(mockPost).toHaveBeenCalledTimes(1);
  });

  test("vor Ort checkt die Seite nicht ein", async () => {
    answer({ ...open, event_mode: "local" });
    await render(<TournamentDetailScreen navigation={navigation} route={fromNotification(4)} />);
    await waitFor(() => expect(screen.getByTestId("tournament-checkin-local")).toBeTruthy());
    expect(mockPost).not.toHaveBeenCalled();
  });
});

// Kleinigkeiten (#1139): keine Kennzahl „Engine“, „Vom Turnier abmelden“ als leiser Link.
test("keine „Engine“-Kennzahl; abmelden ist ein leiser Link", async () => {
  answer({ ...TOURNAMENT, event_gate: null, my_registration: { id: "reg-1", status: "approved", user_id: "u-1" } });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-unregister")).toBeTruthy());
  expect(screen.queryByText("Engine")).toBeNull();
  expect(screen.getByTestId("tournament-unregister")).toHaveTextContent("Vom Turnier abmelden");
  expect(screen.queryByText("Abmeldung ist für diese Anmeldung aktuell nicht möglich.")).toBeNull();
});

// Klartext statt Kürzel (#1140): ein leerer Platz zeigt „Sieger aus A“ statt „W:A:1“, ein Setzplatz vor dem Start
// „noch offen“ statt der nackten Zahl, und statt „Zeit noch offen“ steht „geplant ca. 15:20 · 30 Minuten“.
test("leere Plätze im Klartext, geplante Zeit mit Dauer", async () => {
  jest.useFakeTimers({ now: new Date("2026-10-10T08:00:00Z"), doNotFake: ["nextTick", "setImmediate"] });
  try {
    const matches = [
      { id: "m-a", match_key: "A", stage_id: "s1", status: "completed", slots: [{ slot: 1 }, { slot: 2 }], settings: { match_size: 2, qualifiers_per_match: 1 } },
      { id: "m-f", match_key: "F", stage_id: "s1", status: "scheduled", scheduled_at: "2026-10-10T13:20:00Z", duration_minutes: 30,
        slots: [{ slot: 1, status: "pending", source: { raw: "W:A:1" } }, { slot: 2, status: "preview", source: { type: "seed", seed: 7, raw: "7" } }] },
    ];
    mockGet.mockImplementation((path: string) => {
      if (path === "/tournaments/cup") return Promise.resolve({ data: { ...TOURNAMENT, event_gate: null, status: "live" } });
      if (path.endsWith("/bracket")) return Promise.resolve({ data: { matches_v2: matches, registrations: [] } });
      return Promise.resolve({ data: [] });
    });
    await render(<TournamentDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-card-m-f")).toBeTruthy());
    const card = screen.getByTestId("match-card-m-f");
    expect(card).toHaveTextContent(/Sieger aus A/);
    expect(card).toHaveTextContent(/noch offen/);
    expect(card).toHaveTextContent(/geplant ca\. 15:20 · 30 Minuten/);
    expect(card).not.toHaveTextContent(/W:A:1/);
    expect(screen.queryByText("7")).toBeNull();
    expect(screen.queryByText("Zeit noch offen")).toBeNull();
  } finally {
    jest.useRealTimers();
  }
});

// Zurück vom Event (#1184): nach Event-Anmeldung und „Spielst du auch mit?“ lädt die Turnierseite frisch - der Weg zum
// Event wird zur Turnieranmeldung (bzw. zum eigenen Stand).
test("zurück vom Event: die Seite lädt neu und zeigt die freie Anmeldung", async () => {
  const handlers: Record<string, () => void> = {};
  const listening = { ...(navigation as object), addListener: (name: string, handler: () => void) => { handlers[name] = handler; return () => undefined; } } as never;
  answer(TOURNAMENT);
  await render(<TournamentDetailScreen navigation={listening} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-event-first")).toBeTruthy());
  handlers.focus();
  expect(mockGet.mock.calls.filter(([path]) => path === "/tournaments/cup")).toHaveLength(1);
  answer({ ...TOURNAMENT, event_gate: { ...GATE, registered: true } });
  handlers.blur();
  handlers.focus();
  await waitFor(() => expect(screen.queryByTestId("tournament-event-first")).toBeNull());
  expect(screen.getByText("Zum Turnier anmelden")).toBeTruthy();
});

test("eine verspätete Antwort für das vorige Turnier wird verworfen (#1000)", async () => {
  answer({ ...TOURNAMENT, event_gate: null });
  await expectLateAnswerDiscarded({
    mockGet,
    renderFor: (id) => <TournamentDetailScreen navigation={navigation} route={{ key: "t", name: "TournamentDetail", params: { id } } as never} />,
    newId: "cup",
    oldPrefix: "/tournaments/alt",
    oldAnswer: (path) => (path === "/tournaments/alt" ? { ...TOURNAMENT, event_gate: null, id: "t0", slug: "alt", title: "Altes Turnier" } : path.endsWith("/bracket") ? {} : []),
    newText: "LAN-Cup",
    oldText: "Altes Turnier",
  });
});

test("Bracket oder Tabelle kommen nicht: das Turnier steht, die Seite sagt es (#1000)", async () => {
  mockGet.mockImplementation((path: string) => {
    if (path === "/tournaments/cup") return Promise.resolve({ data: { ...TOURNAMENT, event_gate: null } });
    if (path.endsWith("/bracket") || path.endsWith("/standings")) return Promise.reject(Object.assign(new Error("Network Error"), { isAxiosError: true }));
    return Promise.resolve({ data: [] });
  });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-partial-load")).toBeTruthy());
  expect(screen.getAllByText("LAN-Cup").length).toBeGreaterThan(0);
});

test("eigene Teams kommen nicht: das Turnier steht, die Seite sagt es statt still „keine Teams“ (#1512)", async () => {
  mockGet.mockImplementation((path: string) => {
    if (path === "/tournaments/cup") return Promise.resolve({ data: { ...TOURNAMENT, event_gate: null } });
    if (path === "/teams/my") return Promise.reject(Object.assign(new Error("Network Error"), { isAxiosError: true }));
    if (path.endsWith("/bracket")) return Promise.resolve({ data: {} });
    return Promise.resolve({ data: [] });
  });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("tournament-partial-load")).toBeTruthy());
  expect(screen.getAllByText("LAN-Cup").length).toBeGreaterThan(0);
});

// Anmelden mit kurzem Bestätigungs-Blatt (#1904, App-Teil von #1261): auch ein Einzelturnier ohne Startgeld und ohne
// Kennungen meldet nicht mehr mit einem Tipp an. Erst das Blatt mit Start, Check-in, Ort und den Regeln in drei Sätzen,
// dann „Verbindlich anmelden“; Abbrechen meldet nicht an.
describe("Bestätigungs-Blatt", () => {
  const SOLO = {
    ...TOURNAMENT,
    event_gate: null,
    start_date: "2026-05-23T18:00:00Z",
    check_in_from: "2026-05-23T17:00:00Z",
    check_in_until: "2026-05-23T17:45:00Z",
    event_mode: "local",
    location: "Vereinsheim",
    rules: "Fair Play gilt immer. Ergebnisse meldet der Sieger. Zu spät heißt verloren. Der vierte Satz bleibt im Ganzen.",
  };

  beforeEach(() => {
    mockPost.mockResolvedValue({ data: {} });
    // Feste Uhr im selben Jahr wie das Turnier: Ab 2027 schreibt das Blatt das Jahr dazu („Sa 23. Mai 2026“) - richtig, aber
    // nicht das, was hier geprüft wird.
    jest.useFakeTimers({ now: new Date("2026-11-15T12:00:00Z"), advanceTimers: true });
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  async function openSheet(tournament: Record<string, unknown>) {
    answer(tournament);
    await render(<TournamentDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByText("Zum Turnier anmelden")).toBeTruthy());
    await fireEvent.press(screen.getByText("Zum Turnier anmelden"));
  }

  test("Einzelturnier ohne Startgeld: der Tipp öffnet das Blatt und meldet nicht sofort an", async () => {
    await openSheet(SOLO);
    expect(mockPost).not.toHaveBeenCalled();
    expect(screen.getByTestId("register-sheet")).toBeTruthy();
    expect(screen.getByTestId("register-sheet-start")).toHaveTextContent(/Sa 23\. Mai · 20:00/);
    expect(screen.getByTestId("register-sheet-checkin")).toHaveTextContent(/19:00–19:45/);
    expect(screen.getByTestId("register-sheet-place")).toHaveTextContent("Vor Ort · Vereinsheim");
    expect(screen.getByTestId("register-sheet-rules")).toHaveTextContent(/Fair Play gilt immer. Ergebnisse meldet der Sieger. Zu spät heißt verloren./);
    expect(screen.getByTestId("register-sheet-rules")).not.toHaveTextContent(/vierte Satz/);
    expect(screen.getByTestId("register-sheet-consent")).toHaveTextContent(/akzeptierst du die Turnierregeln und den Datenschutz/);
    // „Alle Regeln“ zeigt den Rest.
    await fireEvent.press(screen.getByTestId("register-sheet-rules-all"));
    expect(screen.getByTestId("register-sheet-rules-full")).toHaveTextContent(/vierte Satz/);
  });

  test("Abbrechen meldet nicht an", async () => {
    await openSheet(SOLO);
    await fireEvent.press(screen.getByTestId("register-sheet-cancel"));
    expect(mockPost).not.toHaveBeenCalled();
    expect(screen.queryByTestId("register-sheet")).toBeNull();
  });

  test("erst „Verbindlich anmelden“ meldet an - genau einmal", async () => {
    await openSheet(SOLO);
    expect(screen.getByTestId("tournament-register-submit")).toHaveTextContent("Verbindlich anmelden");
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
    expect(mockPost).toHaveBeenCalledWith("/tournaments/t1/register", expect.objectContaining({ accept_rules: true, accept_privacy: true }));
    // Erst nach der geklappten Anmeldung der Anlass für die Frage nach Benachrichtigungen (#1208).
    await waitFor(() => expect(mockAfterOwn).toHaveBeenCalledWith("u-1", "t:t1", expect.any(Promise)));
  });

  test("Abbrechen fragt auch nicht nach Benachrichtigungen (#1208)", async () => {
    await openSheet(SOLO);
    await fireEvent.press(screen.getByTestId("register-sheet-cancel"));
    expect(mockAfterOwn).not.toHaveBeenCalled();
  });

  // Voller Cup (#1941, App-Teil): Kopfzeile und Knopf sagen „Warteliste“ - wie im Web.
  test("voller Cup: die Kopfzeile nennt die Warteliste mit Platz, der Knopf heißt „Auf die Warteliste“", async () => {
    await openSheet({ ...SOLO, max_participants: 16, participant_count: 16, waitlist_count: 2 });
    expect(screen.getByTestId("register-sheet")).toHaveTextContent(/Der Cup ist voll – du kommst auf die Warteliste \(Platz 3\)\./);
    expect(screen.getByTestId("tournament-register-submit")).toHaveTextContent("Auf die Warteliste");
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
  });

  test("voller Cup bei altem Server ohne Länge der Warteliste: ohne Platz, kein Absturz", async () => {
    await openSheet({ ...SOLO, max_participants: 16, participant_count: 16 });
    expect(screen.getByTestId("register-sheet")).toHaveTextContent(/Der Cup ist voll – du kommst auf die Warteliste\./);
    expect(screen.getByTestId("tournament-register-submit")).toHaveTextContent("Auf die Warteliste");
  });

  test("ohne eigene Regeln sagt das Blatt, was gilt", async () => {
    await openSheet({ ...SOLO, rules: "" });
    expect(screen.getByTestId("register-sheet-rules")).toHaveTextContent(/keine eigenen Regeln hinterlegt/);
    expect(screen.queryByTestId("register-sheet-rules-all")).toBeNull();
  });

  test("Startgeld steht in der Zusammenfassung, angemeldet wird erst mit der Kostenübernahme", async () => {
    const offer = { enabled: true, currency: "EUR", positions: [{ key: "fee", label: "Startgeld", amount_cents: 500, basis: "per_registration", optional: false }] };
    await openSheet({ ...SOLO, offer });
    expect(screen.getByTestId("register-sheet-fee")).toHaveTextContent(/5,00/);
    expect(screen.getByTestId("tournament-register-submit")).toHaveTextContent(/Verbindlich anmelden · 5,00/);
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    expect(mockPost).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId("tournament-accept-costs"));
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
  });

  // Startgeld vor Ort (#2869, App #2881): Hinweis und Haken folgen der Zahlweise, bei „wählbar“ entscheidet die Wahl im Blatt.
  const feeOffer = (payment_mode: "invoice" | "onsite" | "choice") => ({ enabled: true, currency: "EUR", payment_mode,
    positions: [{ key: "fee", label: "Startgeld", amount_cents: 500, basis: "per_registration", optional: false }] });
  const sentBody = () => mockPost.mock.calls.find(([path]) => path === "/tournaments/t1/register")?.[1] as Record<string, unknown>;

  test("Rechnung vorab: kein Hinweis, keine Wahl, kein pay_onsite", async () => {
    await openSheet({ ...SOLO, offer: feeOffer("invoice") });
    expect(screen.queryByTestId("tournament-onsite-notice")).toBeNull();
    expect(screen.queryByTestId("tournament-pay-choice")).toBeNull();
    expect(screen.getByTestId("tournament-accept-costs")).toHaveTextContent(/Rechnung an mich/);
    await fireEvent.press(screen.getByTestId("tournament-accept-costs"));
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
    expect(sentBody()).not.toHaveProperty("pay_onsite");
  });

  test("vor Ort: Hinweis auf den Check-in statt „Rechnung an mich“", async () => {
    await openSheet({ ...SOLO, offer: feeOffer("onsite") });
    expect(screen.getByTestId("tournament-onsite-notice")).toHaveTextContent(/beim Check-in – bar oder mit Karte/);
    expect(screen.queryByTestId("tournament-pay-choice")).toBeNull();
    expect(screen.getByTestId("tournament-accept-costs")).toHaveTextContent(/Ich zahle das Startgeld vor Ort/);
    expect(screen.getByTestId("tournament-accept-costs")).not.toHaveTextContent(/Rechnung an mich/);
    await fireEvent.press(screen.getByTestId("tournament-accept-costs"));
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
    expect(sentBody()).not.toHaveProperty("pay_onsite");
  });

  test("wählbar: vor Ort ist vorgewählt und geht als pay_onsite mit", async () => {
    await openSheet({ ...SOLO, offer: feeOffer("choice") });
    expect(screen.getByTestId("tournament-pay-onsite")).toHaveProp("accessibilityState", expect.objectContaining({ checked: true }));
    expect(screen.getByTestId("tournament-accept-costs")).toHaveTextContent(/vor Ort/);
    await fireEvent.press(screen.getByTestId("tournament-accept-costs"));
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
    expect(sentBody()).toEqual(expect.objectContaining({ pay_onsite: true, accept_costs: true }));
  });

  test("wählbar: „Rechnung vorab“ schickt pay_onsite false", async () => {
    await openSheet({ ...SOLO, offer: feeOffer("choice") });
    await fireEvent.press(screen.getByTestId("tournament-pay-invoice"));
    expect(screen.getByTestId("tournament-pay-invoice")).toHaveProp("accessibilityState", expect.objectContaining({ checked: true }));
    expect(screen.getByTestId("tournament-accept-costs")).toHaveTextContent(/Rechnung an mich/);
    await fireEvent.press(screen.getByTestId("tournament-accept-costs"));
    await fireEvent.press(screen.getByTestId("tournament-register-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
    expect(sentBody()).toEqual(expect.objectContaining({ pay_onsite: false }));
  });
});

// Hinweis der Turnierleitung (#1166, #2393): das Banner steht oben, lädt mit der Seite - und fehlt es, bleibt die Seite.
test("Hinweis der Turnierleitung oben auf der Turnierseite", async () => {
  mockGet.mockImplementation((path: string) => {
    if (path === "/tournaments/cup") return Promise.resolve({ data: { ...TOURNAMENT, event_gate: null } });
    if (path === "/tournaments/cup/notices") {
      return Promise.resolve({ data: { items: [{ id: "n1", text: "Finale an PC 1", created_at: new Date(Date.now() - 60000).toISOString(), expires_at: new Date(Date.now() + 3600000).toISOString(), target: "tournament" }] } });
    }
    if (path.endsWith("/bracket")) return Promise.resolve({ data: {} });
    return Promise.resolve({ data: [] });
  });
  const view = await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("notice-n1")).toBeTruthy());
  expect(screen.getByTestId("notice-text")).toHaveTextContent("Finale an PC 1");
  expect(screen.queryByTestId("tournament-partial-load")).toBeNull();
  await view.unmount();

  mockGet.mockImplementation((path: string) => {
    if (path === "/tournaments/cup") return Promise.resolve({ data: { ...TOURNAMENT, event_gate: null } });
    if (path.endsWith("/notices")) return Promise.reject(new Error("weg"));
    if (path.endsWith("/bracket")) return Promise.resolve({ data: {} });
    return Promise.resolve({ data: [] });
  });
  await render(<TournamentDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("LAN-Cup")).toBeTruthy());
  expect(screen.queryByTestId("notice-banner")).toBeNull();
  expect(screen.queryByTestId("tournament-partial-load")).toBeNull();
});

describe("Liga-Staffel im Entwurf (Folge #2453)", () => {
  const STAFFEL = {
    ...TOURNAMENT, event_gate: null, status: "draft", registration_enabled: false, public_phase: { state: "draft", label: "Entwurf" },
    league_context: { season_id: "s1" }, league_links: { league_name: "Tiroler Liga", season_name: "Season 1", staffel: "A" },
  };
  const day = 24 * 60 * 60 * 1000;
  const badge = () => screen.getAllByTestId("status-badge-text")[0];

  test("mit Liga-Recht: der Stand der Season statt „Entwurf“", async () => {
    const season = {
      id: "s1", status: "draft", visibility: "public",
      application_opens_at: new Date(Date.now() - day).toISOString(), application_closes_at: new Date(Date.now() + 3 * day).toISOString(),
      start_date: new Date(Date.now() + 10 * day).toISOString(),
    };
    answer({ ...STAFFEL, league_season: season });
    await render(<TournamentDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByText("LAN-Cup")).toBeTruthy());
    expect(badge()).toHaveTextContent(/^Anmeldung offen bis \d\d\.\d\d\., \d\d:\d\d$/);
    expect(screen.queryByText(/ENTWURF/)).toBeNull();
  });

  test("ohne Liga-Recht (älterer Server oder keine Season-Angaben): neutral „Vor dem Start“", async () => {
    answer(STAFFEL);
    await render(<TournamentDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByText("LAN-Cup")).toBeTruthy());
    expect(badge()).toHaveTextContent("Vor dem Start");
    expect(screen.queryByText(/ENTWURF/)).toBeNull();
  });
});

// ---------------------------------------------------------------- Sieger-Moment (#1180)

describe("Sieger-Moment", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { ceremonyQueue } = require("../../achievements/ceremony/queue");
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const placement = require("../../lib/placementMoment");
  const DONE = { ...TOURNAMENT, event_gate: null, status: "results_published", my_registration: { id: "r2", status: "checked_in" } };
  const STANDINGS = [
    { registration_id: "r1", display_name: "Neonfalke", rank: 1 },
    { registration_id: "r2", display_name: "Paula", rank: 2 },
  ];
  function finished(tournament: Record<string, unknown>) {
    mockGet.mockImplementation((path: string) => {
      if (path === "/tournaments/cup" || path === "/tournaments/cup-fertig") return Promise.resolve({ data: tournament });
      if (path.endsWith("/bracket")) return Promise.resolve({ data: {} });
      if (path.endsWith("/standings")) return Promise.resolve({ data: STANDINGS });
      return Promise.resolve({ data: [] });
    });
  }
  let enqueue: jest.SpyInstance;
  beforeEach(async () => {
    placement.resetPlacementSession();
    await jest.requireMock("expo-secure-store").deleteItemAsync(placement.placementSeenKey({ key: "t1:r2" }));
    enqueue = jest.spyOn(ceremonyQueue, "enqueue").mockImplementation(() => null);
  });
  afterEach(() => enqueue.mockRestore());

  test("Platz 2 nach „Ergebnisse veröffentlicht“: einmal in die Warteschlange, und im Gerät gemerkt", async () => {
    finished(DONE);
    await render(<TournamentDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(enqueue).toHaveBeenCalledTimes(1));
    expect(enqueue.mock.calls[0][0]).toMatchObject({ id: "placement-t1:r2", placement: { rank: 2, metal: "silver", name: "Paula" } });
    // Beim nächsten Öffnen (auch nach einem Neustart) gilt er als gezeigt.
    placement.resetPlacementSession();
    expect(await placement.placementShown(enqueue.mock.calls[0][0].placement)).toBe(true);
  });

  test("schon gezeigt: kein zweites Mal", async () => {
    await jest.requireMock("expo-secure-store").setItemAsync(placement.placementSeenKey({ key: "t1:r2" }), "1");
    finished(DONE);
    await render(<TournamentDetailScreen navigation={navigation} route={{ key: "t3", name: "TournamentDetail", params: { id: "cup-fertig" } } as never} />);
    await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/tournaments/cup-fertig/standings"));
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 20)); });
    expect(enqueue).not.toHaveBeenCalled();
  });

  test("nur „Beendet“ (noch nicht veröffentlicht): kein Moment", async () => {
    finished({ ...DONE, status: "completed" });
    // Eigene Kennung: die Seite merkt sich den Stand je Turnier - ein frisches Turnier lädt frisch.
    await render(<TournamentDetailScreen navigation={navigation} route={{ key: "t2", name: "TournamentDetail", params: { id: "cup-fertig" } } as never} />);
    await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/tournaments/cup-fertig/standings"));
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 20)); });
    expect(enqueue).not.toHaveBeenCalled();
  });

  test("als Gast: kein Moment, auch wenn die Zeile als eigene markiert ist", async () => {
    mockGuest.value = true;
    mockGet.mockImplementation((path: string) => {
      if (path === "/tournaments/cup-gast") return Promise.resolve({ data: { ...DONE, my_registration: null } });
      if (path.endsWith("/bracket")) return Promise.resolve({ data: {} });
      if (path.endsWith("/standings")) return Promise.resolve({ data: STANDINGS.map((row) => ({ ...row, is_mine: row.registration_id === "r2" })) });
      return Promise.resolve({ data: [] });
    });
    await render(<TournamentDetailScreen navigation={navigation} route={{ key: "t4", name: "TournamentDetail", params: { id: "cup-gast" } } as never} />);
    await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/tournaments/cup-gast/standings"));
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 20)); });
    expect(enqueue).not.toHaveBeenCalled();
  });
});
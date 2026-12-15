import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventDetailScreen } from "./EventDetailScreen";
import { expectLateAnswerDiscarded } from "./lateAnswer.testkit";

// Kostenpflichtige Events (#396) und Teilnehmer für die Verwaltung (#397): Preis vor dem Absenden,
// Kostenhaken als Pflicht, eigener Betrag; die Liste und der Check-in kommen mit den Rechten vom
// Server (`participant_view`, `can_check_in`), nicht aus der Rolle im Client.

const mockGet = jest.fn();
const mockPost = jest.fn();
const mockPatch = jest.fn();
jest.mock("../../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
    patch: (...args: unknown[]) => mockPatch(...args),
  },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1", username: "paula" } }) }));
const mockGuest = { value: false };
jest.mock("../../live", () => ({ isGuestUser: () => mockGuest.value }));
const mockOpenSignIn = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: (...args: unknown[]) => mockOpenSignIn(...args) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
// Der Abo-Hinweis nach der Anmeldung (#1788): ob er kommt, entscheidet der Server - hier nur, dass gefragt wird.
const mockOfferCalendar = jest.fn();
jest.mock("../../lib/calendarHint", () => ({ offerCalendarHint: () => mockOfferCalendar() }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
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
jest.mock("../../components/RichText", () => ({ RichText: () => null }));

const navigate = jest.fn();
const navigation = { navigate, getParent: () => ({ navigate }) } as never;
const route = { key: "e", name: "EventDetail", params: { id: "vereinsabend" } } as never;

const OFFER = {
  enabled: true,
  currency: "EUR",
  positions: [
    { key: "beitrag", label: "Kostenbeitrag", amount_cents: 2000, basis: "per_person", optional: false },
    { key: "shirt", label: "Event-Shirt", amount_cents: 1500, basis: "per_registration", optional: true },
  ],
};

const EVENT = {
  id: "e1",
  slug: "vereinsabend",
  name: "Vereinsabend",
  status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" },
  visibility: "members",
  start_date: "2099-10-05T18:00:00Z",
  has_registration: true,
  allow_companions: true,
  max_companions_per_registration: 2,
  offer: OFFER,
  registration_summary: { registered_count: 1, reserved_seats: 2, companion_count: 1, waitlist_count: 1 },
  own_registration: null,
  registrations: [],
  participant_view: "none",
  can_check_in: false,
};

beforeEach(() => {
  jest.clearAllMocks();
  mockGuest.value = false;
  mockPost.mockResolvedValue({ data: {} });
  mockPatch.mockResolvedValue({ data: {} });
});

// Gast zuerst (#918): statt „bitte einloggen“ gleich der Weg zum Konto - danach geht es zurück zu diesem Event.
test("als Gast: „Anmelden oder registrieren“ statt der Anmeldung zum Event", async () => {
  mockGuest.value = true;
  mockGet.mockResolvedValue({ data: { ...EVENT, visibility: "public" } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-sign-in")).toBeTruthy());
  expect(screen.getByText("Teilnehmen kannst du mit einem Konto.")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("event-sign-in"));
  expect(mockOpenSignIn).toHaveBeenCalledTimes(1);
});

test("Kosten vor dem Absenden: Zusatz per Haken, Summe live, ohne Kostenhaken kein Absenden", async () => {
  mockGet.mockResolvedValue({ data: EVENT });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-offer")).toBeTruthy());

  expect(within(screen.getByTestId("event-offer")).getByText("20,00 € je Person")).toBeTruthy();
  // Derselbe Preis steht oben im Fakten-Kasten als Eintritt (#1346).
  expect(within(screen.getByTestId("event-facts-entry")).getByText("20,00 € je Person")).toBeTruthy();
  expect(screen.getByText("Vereinsintern")).toBeTruthy();
  expect(screen.getByText("20,00 €")).toBeTruthy();

  await fireEvent.press(screen.getByTestId("event-offer-option-shirt"));
  expect(screen.getByText("35,00 €")).toBeTruthy();

  await fireEvent.press(screen.getByTestId("event-register-submit"));
  expect(mockPost).not.toHaveBeenCalled();

  await fireEvent.press(screen.getByTestId("event-accept-costs"));
  expect(screen.getByText("Verbindlich anmelden · 35,00 €")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/events/e1/registrations", { companion_count: 0, companions: [], note: null, selected_positions: ["shirt"] }));
  await waitFor(() => expect(mockOfferCalendar).toHaveBeenCalledTimes(1));
});

test("eigener Betrag an der Anmeldung; die Verwaltung klappt die Teilnehmer aus und checkt ein", async () => {
  mockGet.mockResolvedValue({
    data: {
      ...EVENT,
      own_registration: { id: "r1", status: "registered", seat_count: 2, companion_count: 1, price: { total_cents: 4000, billing_status: "pending" } },
      registrations: [
        { id: "r1", display_name: "Paula B.", status: "registered", companion_count: 1, seat_count: 2, note: "komme später", email: "paula@lionsquad-test.at" },
        { id: "r2", display_name: "Max M.", status: "waitlist", companion_count: 0, seat_count: 1 },
      ],
      participant_view: "staff",
      can_check_in: true,
    },
  });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-own-price")).toBeTruthy());

  expect(screen.getByText(/Dein Kostenbeitrag: 40,00 €/)).toBeTruthy();
  expect(screen.getByText(/abmelden und neu anmelden/)).toBeTruthy();
  // Gesichter für alle (#2676): Paula unter „Angemeldet“, Max auf der Warteliste für sich; die Verwaltung klappt darunter aus.
  expect(screen.getByTestId("event-participant-r1")).toHaveTextContent(/Paula B\./);
  expect(screen.getByTestId("event-waitlist-r2")).toHaveTextContent(/Max M\./);
  expect(screen.getByText("Anmeldungen & Einlass")).toBeTruthy();
  expect(screen.queryByText("Hinweis: komme später")).toBeNull();

  await fireEvent.press(screen.getByTestId("event-participants-toggle"));
  expect(screen.getByTestId("event-staff-row-r2")).toHaveTextContent(/Max M\./);
  expect(screen.getByText("Hinweis: komme später")).toBeTruthy();
  expect(screen.getByText(/paula@lionsquad-test.at/)).toBeTruthy();
  expect(screen.queryByTestId("event-checkin-r2")).toBeNull();

  await fireEvent.press(screen.getByTestId("event-checkin-r1"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/events/e1/registrations/r1", { status: "checked_in" }));
  // Neu geladen wird das Event (die Abfrage „Freunde beim Event“, #1188, zählt hier nicht mit).
  expect(mockGet.mock.calls.filter(([url]) => url === "/events/vereinsabend")).toHaveLength(2);
});

test("ohne Rechte nur die öffentliche Liste mit Namen - kein Check-in, keine Notizen", async () => {
  mockGet.mockResolvedValue({
    data: {
      ...EVENT,
      offer: null,
      registrations: [{ id: "r1", display_name: "Paula B.", status: "registered", seat_count: 2 }],
      participant_view: "public",
    },
  });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-participants")).toBeTruthy());

  expect(screen.getByText("Angemeldet")).toBeTruthy();
  expect(screen.getByText("Paula B.")).toBeTruthy();
  expect(screen.queryByTestId("event-participants-toggle")).toBeNull();
  expect(screen.queryByTestId("event-checkin-r1")).toBeNull();
  expect(screen.queryByTestId("event-offer")).toBeNull();
  expect(screen.getByText("Zum Event anmelden")).toBeTruthy();
});

// Teilnehmer als Gesichter (#2676): die Kopfzeile ist die eine Stelle für die Zahlen - auch ohne öffentliche Liste; die
// Anmeldung oben nennt keine Zahlen mehr. Beim Einlass zählt sie Personen, beim externen Anmeldelink gibt es keine.
test("Kopfzeile statt Zahlen an der Anmeldung - auch ohne öffentliche Liste", async () => {
  mockGet.mockResolvedValue({ data: { ...EVENT, offer: null, max_participants: 30, registration_summary: { registered_count: 6, reserved_seats: 8, spots_left: 22, waitlist_count: 1 } } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-participants-summary")).toBeTruthy());
  expect(screen.getByTestId("event-participants-summary")).toHaveTextContent("6 Anmeldungen · 8 Plätze belegt · 22 frei · 1 auf der Warteliste");
  expect(screen.queryByText(/reserviert/)).toBeNull();
  expect(screen.queryByTestId("event-participants-grid")).toBeNull();
});

test("Einlass: „6 von 8 Personen da · 2 fehlen noch“, Häkchen und „Fehlt noch“, „Du“ an der eigenen Kachel", async () => {
  mockGet.mockResolvedValue({
    data: {
      ...EVENT, offer: null, status: "live", public_phase: { state: "live" }, participant_view: "public",
      own_registration: { id: "r1", status: "checked_in", seat_count: 6 },
      registration_summary: { registered_count: 2, reserved_seats: 8, checked_in_seats: 6, admission_active: true },
      registrations: [
        { id: "r1", user_id: "u-1", display_name: "Paula B.", status: "checked_in", seat_count: 6, companion_count: 5 },
        { id: "r2", user_id: "u-2", display_name: "Max M.", status: "registered", seat_count: 2, companion_count: 1, avatar_url: "/uploads/max.webp" },
      ],
      waitlist_registrations: [{ id: "r3", display_name: "Lea W.", status: "waitlist", seat_count: 1 }],
    },
  });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-participants-summary")).toBeTruthy());
  expect(screen.getByTestId("event-participants-summary")).toHaveTextContent("6 von 8 Personen da · 2 fehlen noch");
  expect(screen.getByTestId("event-participant-check-r1")).toBeTruthy();
  expect(screen.getByTestId("event-participant-me-r1")).toHaveTextContent("Du");
  expect(screen.getByTestId("event-participant-missing-r2")).toHaveTextContent("FEHLT NOCH");
  expect(screen.getByTestId("event-participant-plus-r2")).toHaveTextContent("+1 Begleitung");
  expect(within(screen.getByTestId("event-waitlist")).getByText("Lea W.")).toBeTruthy();
});

test("externer Anmeldelink: keine Kopfzeile, keine Zahlen", async () => {
  mockGet.mockResolvedValue({ data: { ...EVENT, offer: null, registration_url: "https://example.org/anmelden" } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Extern anmelden")).toBeTruthy());
  expect(screen.queryByTestId("event-participants-summary")).toBeNull();
  expect(screen.queryByText(/reserviert/)).toBeNull();
});

// Mehrtägig (#884): Kopfzeile mit Zeitraum und Jetzt-Satz, Karte „Die Tage“ mit Stand je Tag.
test("mehrtägig: Zeitraum im Kopf und je Tag ein Eintrag mit Stand", async () => {
  const schedule = {
    multi_day: true, count: 3, label: "3 Tage · Fr 16.10. – So 18.10.", range_label: "Fr 16.10. – So 18.10.", next_at: "2026-10-18T08:00:00+00:00",
    now: { state: "running", day_index: 2, text: "Heute 10:00–22:00" },
    days: [
      { index: 1, date: "2026-10-16", label: "Fr 16.10.", time_label: "18:00–23:00", start: "18:00", end: "23:00", door: "17:00", title: "Warm-up", start_at: "2026-10-16T16:00:00+00:00", end_at: "2026-10-16T21:00:00+00:00", state: "past" },
      { index: 2, date: "2026-10-17", label: "Sa 17.10.", time_label: "10:00–22:00", start: "10:00", end: "22:00", location_name: "Vereinsheim", start_at: "2026-10-17T08:00:00+00:00", end_at: "2026-10-17T20:00:00+00:00", state: "running" },
      { index: 3, date: "2026-10-18", label: "So 18.10.", time_label: "10:00–16:00", start: "10:00", end: "16:00", title: "Finaltag", start_at: "2026-10-18T08:00:00+00:00", end_at: "2026-10-18T14:00:00+00:00", state: "next" },
    ],
  };
  mockGet.mockResolvedValue({ data: { ...EVENT, visibility: "public", has_registration: false, status: "live", public_phase: { state: "live", label: "Tag 2/3 läuft" }, schedule } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-days")).toBeTruthy());
  expect(screen.getByTestId("event-when")).toHaveTextContent("3 Tage · Fr 16.10. – So 18.10. · Heute 10:00–22:00");
  expect(screen.getByTestId("event-days-now")).toHaveTextContent("Heute 10:00–22:00");
  expect(screen.getByTestId("event-day-1")).toHaveTextContent(/Tag 1\/3.*Vorbei.*Fr 16\.10\. · 18:00–23:00.*Einlass 17:00.*Warm-up/s);
  expect(screen.getByTestId("event-day-2")).toHaveTextContent(/Läuft.*Vereinsheim/s);
  expect(screen.getByTestId("event-day-3")).toHaveTextContent(/Als Nächstes.*Finaltag/s);
});

// Nach dem Ende (#1221): kein Kalender-Knopf an einem Event, dessen letzter Tag vorbei ist.
test("Kalender-Knopf nur vor dem Ende des Events", async () => {
  mockGet.mockResolvedValue({ data: { ...EVENT, visibility: "public" } });
  const view = await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("add-to-calendar")).toBeTruthy());
  await view.unmount();
  mockGet.mockResolvedValue({ data: { ...EVENT, visibility: "public", status: "scheduled", start_date: "2026-06-20T08:00:00Z", end_date: "2026-06-21T18:00:00Z" } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Vereinsabend")).toBeTruthy());
  expect(screen.queryByTestId("add-to-calendar")).toBeNull();
});

// Abmelden (#1223): nur, solange der Server es erlaubt (`can_cancel`) - nach dem Beginn oder dem Check-in nicht mehr.
// Plätze in Einzahl und Mehrzahl.
test("„Vom Event abmelden“ nur mit can_cancel", async () => {
  const own = { id: "r1", status: "registered", seat_count: 2, companion_count: 1 };
  mockGet.mockResolvedValue({ data: { ...EVENT, offer: null, own_registration: { ...own, can_cancel: true } } });
  const view = await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-unregister")).toBeTruthy());
  expect(screen.getByTestId("event-own-seats")).toHaveTextContent("Angemeldet · 2 Plätze, davon 1 Begleitperson");
  await view.unmount();

  mockGet.mockResolvedValue({ data: { ...EVENT, offer: null, own_registration: { ...own, status: "checked_in", seat_count: 1, companion_count: 0, can_cancel: false } } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-own-seats")).toBeTruthy());
  expect(screen.getByTestId("event-own-seats")).toHaveTextContent("Eingecheckt · 1 Platz");
  expect(screen.queryByTestId("event-unregister")).toBeNull();
  expect(screen.queryByText("Vom Event abmelden")).toBeNull();
});


// Event-Seite als Startpunkt (#1183), Kopf (#1273), Fakten-Kasten (#1346): dieselbe Reihenfolge wie im Web, Zeilen mit
// eigenem Stand, Fakten oben, Logo auf der Fläche, Highlights ohne Emoji-Zwischentitel.
test("Reihenfolge, Fakten und „Was läuft“ wie im Web", async () => {
  mockGet.mockResolvedValue({ data: {
    ...EVENT, visibility: "public", offer: null, start_date: "2099-10-24T16:00:00Z", end_date: "2099-10-24T21:00:00Z", location: "Vereinsheim",
    map_query: "Bahnhofstraße 1, Telfs", bring_along: ["eigener Controller"], highlights: [{ icon: "vr", text: "VR-Ecke" }],
    description: "## Herbst-LAN\nDrei Stunden zocken.",
    banner: { url: "/api/static/uploads/logo.png", kind: "logo" },
    news: [{ id: "n1", slug: "plan", title: "Der Plan" }],
    tournaments: [
      { id: "t1", slug: "mk", title: "Mario Kart", team_mode: "solo", start_date: "2099-10-24T17:00:00Z", status: "registration_open", public_phase: { state: "registration_open" } },
      { id: "t2", slug: "rl", title: "Rocket League", team_mode: "team", start_date: "2099-10-24T18:00:00Z", status: "registration_open", public_phase: { state: "registration_open" },
        my_status: { state: "approved", label: "Du bist dabei", team_name: "Lions Rocket" } },
    ],
  } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
  expect(screen.getByTestId("event-banner-logo")).toBeTruthy();
  expect(within(screen.getByTestId("event-facts-entry")).getByText("frei")).toBeTruthy();
  expect(within(screen.getByTestId("event-facts-bring")).getByText("eigener Controller")).toBeTruthy();
  expect(screen.getByTestId("event-facts-route")).toBeTruthy();
  expect(within(screen.getByTestId("event-row-tournament-t1")).getByTestId("event-row-register")).toBeTruthy();
  expect(within(screen.getByTestId("event-row-tournament-t2")).getByTestId("event-row-mine")).toHaveTextContent("Du bist dabei · Lions Rocket");
  expect(screen.getByTestId("event-highlights")).toBeTruthy();
  const ids = ["event-facts", "event-yours", "event-whatson", "event-live", "event-infos"];
  const found: string[] = [];
  const walk = (node: unknown) => {
    if (!node || typeof node !== "object") return;
    if (Array.isArray(node)) { node.forEach(walk); return; }
    const entry = node as { props?: { testID?: string }; children?: unknown };
    if (entry.props?.testID && ids.includes(entry.props.testID) && !found.includes(entry.props.testID)) found.push(entry.props.testID);
    walk(entry.children);
  };
  walk(screen.toJSON());
  const tree = found.map((id) => `"testID":"${id}"`).join("|");
  const positions = ids.map((id) => tree.indexOf(`"testID":"${id}"`));
  expect(positions.every((position) => position >= 0)).toBe(true);
  expect([...positions].sort((a, b) => a - b)).toEqual(positions);
  fireEvent.press(screen.getByTestId("event-row-tournament-t2"));
  expect(navigate).toHaveBeenCalledWith("TournamentDetail", { id: "rl" });
});

// Fotos gehören zum Event (#1185): eine Album-Kachel öffnet das Album.
test("Album-Kacheln öffnen das Album", async () => {
  mockGet.mockResolvedValue({ data: { ...EVENT, visibility: "public", offer: null, albums: [{ id: "a1", slug: "herbst-lan-fotos", title: "Herbst-LAN Fotos" }, { id: "a2", title: "Ohne Slug" }] } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-album-a1")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-album-a1"));
  expect(navigate).toHaveBeenCalledWith("GalleryAlbum", { id: "herbst-lan-fotos" });
  await fireEvent.press(screen.getByTestId("event-album-a2"));
  expect(navigate).toHaveBeenCalledWith("GalleryAlbum", { id: "a2" });
});

// „Spielst du auch mit?“ (#1184): nach der Event-Anmeldung kommt der zweite Schritt - nur mit Turnieren oder Fast Laps.
// Kam man vom Turnier mit Event-Pflicht (#875), geht es danach dorthin zurück.
const PLAY_ALONG = { show: true, entries: [{ kind: "tournament", id: "t1", slug: "lan-cup", title: "LAN-Cup", start_date: "2099-10-05T20:00:00Z", mode: "Einzel",
  team: false, fee: null, spots_left: 7, full: false, selectable: true, reason: null, captain: false, my_status: null }] };

function mockEventWith(extra: Record<string, unknown>) {
  mockGet.mockImplementation(async (url: string) => (url.endsWith("/play-along") ? { data: PLAY_ALONG } : { data: { ...EVENT, offer: null, ...extra } }));
}

test("Spielst du auch mit? nach der Anmeldung - „Nein danke“ schließt, ohne Turniere kein zweiter Schritt", async () => {
  mockEventWith({ tournaments: [{ id: "t1", slug: "lan-cup", title: "LAN-Cup", team_mode: "solo", status: "registration_open" }] });
  const { unmount } = await render(<EventDetailScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("event-register-submit"));
  expect(await screen.findByTestId("play-along-check-t1")).toBeTruthy();
  expect(mockGet).toHaveBeenCalledWith("/events/e1/play-along");
  await fireEvent.press(screen.getByTestId("play-along-skip"));
  await waitFor(() => expect(screen.queryByTestId("play-along-check-t1")).toBeNull());
  expect(navigate).not.toHaveBeenCalled();
  await unmount();

  jest.clearAllMocks();
  mockPost.mockResolvedValue({ data: {} });
  mockEventWith({ tournaments: [], f1_challenges: [] });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/events/e1/registrations", expect.anything()));
  // Ohne Freunde und ohne das Banner der Turnierleitung (#1166, lädt einmal mit der Seite): genau zwei Abfragen des Events.
  await waitFor(() => expect(mockGet.mock.calls.filter(([url]) => !String(url).includes("friends") && !String(url).endsWith("/notices"))).toHaveLength(2));
  expect(mockGet.mock.calls.some(([url]) => String(url).endsWith("/play-along"))).toBe(false);
  expect(screen.queryByTestId("play-along-sheet")).toBeNull();
});

test("vom Turnier mit Event-Pflicht gekommen: vorausgewählt, danach zurück zum Turnier", async () => {
  mockEventWith({ tournaments: [{ id: "t1", slug: "lan-cup", title: "LAN-Cup", team_mode: "solo", status: "registration_open" }] });
  const goBack = jest.fn();
  const back = { navigate, goBack, canGoBack: () => true, getParent: () => ({ navigate }) } as never;
  const fromTournament = { key: "e", name: "EventDetail", params: { id: "vereinsabend", returnTournament: "lan-cup" } } as never;
  await render(<EventDetailScreen navigation={back} route={fromTournament} />);
  await fireEvent.press(await screen.findByTestId("event-register-submit"));
  expect((await screen.findByTestId("play-along-check-t1")).props.accessibilityState).toEqual({ checked: true });
  await fireEvent.press(screen.getByTestId("play-along-skip"));
  expect(goBack).toHaveBeenCalledTimes(1);
});

test("eine verspätete Antwort für das vorige Event wird verworfen (#1000)", async () => {
  mockGet.mockResolvedValue({ data: EVENT });
  await expectLateAnswerDiscarded({
    mockGet,
    renderFor: (id) => <EventDetailScreen navigation={navigation} route={{ key: "e", name: "EventDetail", params: { id } } as never} />,
    newId: "vereinsabend",
    oldPrefix: "/events/alt",
    oldAnswer: () => ({ ...EVENT, id: "e0", slug: "alt", name: "Altes Event" }),
    newText: "Vereinsabend",
    oldText: "Altes Event",
  });
});

test("Nachladen gescheitert: das Event bleibt, ausdrücklich als letzter Stand (#1000)", async () => {
  mockGet.mockResolvedValue({ data: EVENT });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getAllByText("Vereinsabend").length).toBeGreaterThan(0));
  mockGet.mockRejectedValue(Object.assign(new Error("Network Error"), { isAxiosError: true }));
  const [scroll] = screen.container.queryAll((node) => Boolean(node.props.refreshControl));
  await act(async () => {
    await scroll.props.refreshControl.props.onRefresh();
  });
  await waitFor(() => expect(screen.getByTestId("event-stale")).toBeTruthy());
  expect(screen.getAllByText("Vereinsabend").length).toBeGreaterThan(0);
});

// Hinweis der Turnierleitung an das ganze Event (#1166, #2393): oben auf der Event-Seite.
test("Hinweis der Turnierleitung oben auf der Event-Seite", async () => {
  mockGet.mockImplementation(async (url: string) => {
    if (url === "/events/vereinsabend/notices") {
      return { data: { items: [{ id: "n2", text: "Pause bis 14:30", created_at: new Date(Date.now() - 60000).toISOString(), expires_at: new Date(Date.now() + 3600000).toISOString(), target: "event" }] } };
    }
    return { data: { ...EVENT, visibility: "public" } };
  });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("notice-n2")).toBeTruthy());
  expect(screen.getByTestId("notice-text")).toHaveTextContent("Pause bis 14:30");
});

test("Benachrichtigungen (#1208): die Frage kommt nach der Anmeldung - mit Turnieren erst, wenn „Spielst du auch mit?“ zu ist", async () => {
  mockEventWith({ tournaments: [{ id: "t1", slug: "lan-cup", title: "LAN-Cup", team_mode: "solo", status: "registration_open" }] });
  const { unmount } = await render(<EventDetailScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("event-register-submit"));
  expect(await screen.findByTestId("play-along-check-t1")).toBeTruthy();
  expect(mockAfterOwn).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId("play-along-skip"));
  await waitFor(() => expect(mockAfterOwn).toHaveBeenCalledTimes(1));
  expect(mockAfterOwn).toHaveBeenCalledWith("u-1", "e:e1", expect.any(Promise));
  await unmount();

  jest.clearAllMocks();
  mockPost.mockResolvedValue({ data: {} });
  mockEventWith({ tournaments: [], f1_challenges: [] });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("event-register-submit"));
  await waitFor(() => expect(mockAfterOwn).toHaveBeenCalledWith("u-1", "e:e1", expect.any(Promise)));
});

// Ecken-Klammern (#1316, Web: EventDetailPage): dein Turnier bzw. deine Fast Lap im Event trägt Winkel und Fläche - „Du“
// steht nur, wenn der eigene Stand es nicht schon sagt („Du bist dabei“).
test("Was läuft beim Event: Ecken nur an deinen Zeilen, „Du“ nur ohne „Du …“ im Stand", async () => {
  mockGet.mockResolvedValue({ data: {
    ...EVENT, visibility: "public", offer: null, start_date: "2099-10-24T16:00:00Z", end_date: "2099-10-24T21:00:00Z",
    tournaments: [
      { id: "t1", slug: "mk", title: "Mario Kart", team_mode: "solo", start_date: "2099-10-24T17:00:00Z", status: "registration_open", public_phase: { state: "registration_open" } },
      { id: "t2", slug: "rl", title: "Rocket League", team_mode: "team", start_date: "2099-10-24T18:00:00Z", status: "registration_open", public_phase: { state: "registration_open" },
        my_status: { state: "approved", label: "Du bist dabei", team_name: "Lions Rocket" } },
      { id: "t3", slug: "fc", title: "FC 26", team_mode: "solo", start_date: "2099-10-24T19:00:00Z", status: "registration_open", public_phase: { state: "registration_open" },
        my_status: { state: "waitlist", label: "Warteliste", team_name: null } },
    ],
  } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-whatson")).toBeTruthy());
  const corners = (id: string) => within(screen.getByTestId(`event-row-tournament-${id}`)).queryAllByTestId("you-corners").length;
  expect([corners("t1"), corners("t2"), corners("t3")]).toEqual([0, 1, 1]);
  expect(within(screen.getByTestId("event-row-tournament-t2")).queryByTestId("event-row-you")).toBeNull();
  expect(within(screen.getByTestId("event-row-tournament-t3")).getByTestId("event-row-you")).toHaveTextContent("Du");
  expect(screen.getAllByTestId("event-row-you")).toHaveLength(1);
});

// Events (#2542, #2127): EV7 Warteliste vor dem Absenden, EV14 Einchecken mit Rückgängig (10 s), EV15 interne Notiz bearbeiten.
test("EV7: voll - der Knopf sagt „Auf die Warteliste“, ohne Preis und ohne Kostenhaken; danach sagt die App, was der Server entschied", async () => {
  mockGet.mockResolvedValue({ data: { ...EVENT, max_participants: 2, registration_summary: { ...EVENT.registration_summary, reserved_seats: 2 } } });
  mockPost.mockResolvedValue({ data: { status: "waitlist" } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-waitlist-notice")).toHaveTextContent("Das Event ist voll – du kommst auf die Warteliste. Bezahlt wird erst, wenn du nachrückst."));
  expect(screen.queryByTestId("event-accept-costs")).toBeNull();
  expect(screen.getByTestId("event-register-submit")).toHaveTextContent("Auf die Warteliste");
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalled());
  await waitFor(() => expect(screen.getByTestId("event-register-message")).toHaveTextContent("Du stehst auf der Warteliste. Wird ein Platz frei, bekommst du Bescheid."));
});

test("EV7: nur noch ein Platz, mit Begleitung zu viele - der Satz nennt es", async () => {
  mockGet.mockResolvedValue({ data: { ...EVENT, offer: null, max_participants: 3, registration_summary: { ...EVENT.registration_summary, reserved_seats: 2 } } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-register-submit")).toBeTruthy());
  expect(screen.queryByTestId("event-waitlist-notice")).toBeNull();
  expect(screen.getByTestId("event-register-submit")).toHaveTextContent("Zum Event anmelden");
});

test("EV14: Einchecken zeigt 10 Sekunden „Rückgängig“ - das setzt den Stand zurück", async () => {
  jest.useFakeTimers();
  const data = {
    ...EVENT,
    registrations: [{ id: "r1", display_name: "Paula B.", status: "registered", seat_count: 1 }],
    participant_view: "staff",
    can_check_in: true,
  };
  mockGet.mockResolvedValue({ data });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-participants-toggle")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-participants-toggle"));
  mockGet.mockResolvedValue({ data: { ...data, registrations: [{ ...data.registrations[0], status: "checked_in" }] } });
  await fireEvent.press(screen.getByTestId("event-checkin-r1"));
  await waitFor(() => expect(screen.getByTestId("event-checkin-undo")).toHaveTextContent(/Paula B\. ist da\./));
  mockGet.mockResolvedValue({ data });
  await fireEvent.press(screen.getByTestId("event-checkin-undo-button"));
  await waitFor(() => expect(mockPatch).toHaveBeenLastCalledWith("/events/e1/registrations/r1", { status: "registered" }));
  await waitFor(() => expect(screen.queryByTestId("event-checkin-undo")).toBeNull());
  // Gegenprobe: ohne Tippen ist „Rückgängig“ nach 10 Sekunden weg.
  mockGet.mockResolvedValue({ data: { ...data, registrations: [{ ...data.registrations[0], status: "checked_in" }] } });
  await fireEvent.press(screen.getByTestId("event-checkin-r1"));
  await waitFor(() => expect(screen.getByTestId("event-checkin-undo")).toBeTruthy());
  await act(async () => { jest.advanceTimersByTime(10_000); });
  expect(screen.queryByTestId("event-checkin-undo")).toBeNull();
  jest.useRealTimers();
});

// Einlass (Entscheidung im Review, #2676): Läuft der Einlass und darf die Person einchecken, steht „Anmeldungen & Einlass“ oben über
// den Gesichtern und ist aufgeklappt; „Rückgängig“ steht an der Zeile, die man gerade eingecheckt hat. Sonst zu, unter den Gesichtern.
function testIdsIn(node: unknown, out: string[] = []): string[] {
  const element = node as { props?: { testID?: string }; children?: unknown[] } | string | null;
  if (!element || typeof element === "string") return out;
  if (element.props?.testID) out.push(element.props.testID);
  (element.children || []).forEach((child) => testIdsIn(child, out));
  return out;
}

const ADMISSION = {
  ...EVENT,
  offer: null,
  status: "live",
  public_phase: { state: "live", label: "Läuft" },
  registration_summary: { registered_count: 2, reserved_seats: 3, checked_in_seats: 1, admission_active: true },
  registrations: [
    { id: "r1", display_name: "Paula B.", status: "checked_in", seat_count: 1 },
    { id: "r2", display_name: "Max M.", status: "registered", seat_count: 2, companion_count: 1 },
  ],
  participant_view: "staff",
  can_check_in: true,
};

test("Einlass: die Liste steht oben und ist offen - „Rückgängig“ direkt an der eingecheckten Zeile", async () => {
  mockGet.mockResolvedValue({ data: ADMISSION });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-staff-list")).toBeTruthy());
  expect(screen.getByTestId("event-participants-toggle").props.accessibilityState).toMatchObject({ expanded: true });
  // Ohne Tippen offen: die Zeilen mit „Einchecken“ sind gleich da.
  expect(screen.getByTestId("event-staff-row-r2")).toBeTruthy();
  const ids = testIdsIn(screen.getByTestId("event-participants"));
  expect(ids.indexOf("event-staff-list")).toBeLessThan(ids.indexOf("event-participants-faces"));
  mockGet.mockResolvedValue({ data: { ...ADMISSION, registrations: [ADMISSION.registrations[0], { ...ADMISSION.registrations[1], status: "checked_in" }] } });
  await fireEvent.press(screen.getByTestId("event-checkin-r2"));
  await waitFor(() => expect(within(screen.getByTestId("event-staff-row-r2")).getByTestId("event-checkin-undo")).toHaveTextContent(/Max M\. ist da\./));
  expect(within(screen.getByTestId("event-staff-row-r2")).getByTestId("event-checkin-undo-button")).toBeTruthy();
  // Nur einmal - keine zweite Leiste oben.
  expect(screen.getAllByTestId("event-checkin-undo")).toHaveLength(1);
  // Zuklappen bleibt möglich.
  await fireEvent.press(screen.getByTestId("event-participants-toggle"));
  expect(screen.queryByTestId("event-staff-row-r2")).toBeNull();
});

// Nachprüfung: `admission_active` wird erst mit dem ersten Eingelassenen wahr. Der Einlass-Tisch hängt deshalb am Zustand des
// Events (Check-in, läuft, Tagespause, Pause) - beim ERSTEN Check-in springt nichts, nichts wird neu gebaut.
test("erster Check-in: die Liste bleibt oben, „Rückgängig“ an der Zeile, das Notizfeld bleibt dasselbe", async () => {
  const before = {
    ...ADMISSION,
    registration_summary: { registered_count: 2, reserved_seats: 3, checked_in_seats: 0, admission_active: false },
    registrations: [{ ...ADMISSION.registrations[0], status: "registered", internal_note: "" }, { ...ADMISSION.registrations[1], internal_note: "" }],
  };
  mockGet.mockResolvedValue({ data: before });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-staff-row-r1")).toBeTruthy());
  let ids = testIdsIn(screen.getByTestId("event-participants"));
  expect(ids.indexOf("event-staff-list")).toBeLessThan(ids.indexOf("event-participants-faces"));
  const list = screen.getByTestId("event-staff-list");
  const note = screen.getByTestId("event-internal-note-r2");
  mockGet.mockResolvedValue({ data: {
    ...before,
    registration_summary: { ...before.registration_summary, checked_in_seats: 1, admission_active: true },
    registrations: [{ ...before.registrations[0], status: "checked_in" }, before.registrations[1]],
  } });
  await fireEvent.press(screen.getByTestId("event-checkin-r1"));
  await waitFor(() => expect(within(screen.getByTestId("event-staff-row-r1")).getByTestId("event-checkin-undo")).toHaveTextContent(/Paula B\. ist da\./));
  ids = testIdsIn(screen.getByTestId("event-participants"));
  expect(ids.indexOf("event-staff-list")).toBeLessThan(ids.indexOf("event-participants-faces"));
  // Dieselben Elemente wie vorher - kein Neuaufbau.
  expect(screen.getByTestId("event-staff-list")).toBe(list);
  expect(screen.getByTestId("event-internal-note-r2")).toBe(note);
});

test("ohne Einlass (oder ohne Recht zum Einchecken): die Liste bleibt zu, unter den Gesichtern", async () => {
  // Anmeldung offen, noch kein Check-in: kein Einlass-Tisch.
  mockGet.mockResolvedValue({ data: { ...ADMISSION, status: "registration_open", public_phase: { state: "registration_open", label: "Anmeldung offen" } } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-staff-list")).toBeTruthy());
  expect(screen.queryByTestId("event-staff-row-r2")).toBeNull();
  let ids = testIdsIn(screen.getByTestId("event-participants"));
  expect(ids.indexOf("event-staff-list")).toBeGreaterThan(ids.indexOf("event-participants-faces"));
  await screen.unmount();

  // Vorstand ohne Turnierleitung: sieht die Liste, darf aber nicht einchecken - auch beim Einlass zu und unten.
  mockGet.mockResolvedValue({ data: { ...ADMISSION, can_check_in: false } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-staff-list")).toBeTruthy());
  expect(screen.queryByTestId("event-staff-row-r2")).toBeNull();
  ids = testIdsIn(screen.getByTestId("event-participants"));
  expect(ids.indexOf("event-staff-list")).toBeGreaterThan(ids.indexOf("event-participants-faces"));
});

test("EV15: interne Notiz bearbeiten - leer gespeichert löscht sie", async () => {
  const data = {
    ...EVENT,
    registrations: [{ id: "r1", display_name: "Paula B.", status: "registered", seat_count: 1, internal_note: "zahlt bar" }],
    participant_view: "staff",
    can_check_in: true,
  };
  mockGet.mockResolvedValue({ data });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-participants-toggle")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-participants-toggle"));
  const field = screen.getByTestId("event-internal-note-r1");
  expect(field.props.value).toBe("zahlt bar");
  expect(screen.queryByTestId("event-internal-note-save-r1")).toBeNull();
  await fireEvent.changeText(field, "zahlt bar, kommt später");
  await fireEvent.press(screen.getByTestId("event-internal-note-save-r1"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/events/e1/registrations/r1", { internal_note: "zahlt bar, kommt später" }));
  await waitFor(() => expect(screen.getByTestId("event-staff-message")).toHaveTextContent("Notiz gespeichert."));
  await fireEvent.changeText(screen.getByTestId("event-internal-note-r1"), "   ");
  await fireEvent.press(screen.getByTestId("event-internal-note-save-r1"));
  await waitFor(() => expect(mockPatch).toHaveBeenLastCalledWith("/events/e1/registrations/r1", { internal_note: null }));
  await waitFor(() => expect(screen.getByTestId("event-staff-message")).toHaveTextContent("Notiz gelöscht."));
});

// Nachbesserung (#2542): Der Server entfernt `internal_note` für die Vereinsverwaltung ohne Turnierleitung, schickt aber
// `participant_view: "staff"`. Dann kein Notizfeld - sonst überschriebe Speichern eine Notiz, die man nicht sieht.
test("EV15: ohne `internal_note` in der Antwort kein Notizfeld; mit leerem Feld schon", async () => {
  mockGet.mockResolvedValue({ data: { ...EVENT, participant_view: "staff", can_check_in: true, registrations: [
    { id: "r1", display_name: "Paula B.", status: "registered", seat_count: 1 },
    { id: "r2", display_name: "Max M.", status: "registered", seat_count: 1, internal_note: null },
  ] } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-participants-toggle")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-participants-toggle"));
  expect(screen.queryByTestId("event-internal-note-r1")).toBeNull();
  expect(screen.getByTestId("event-internal-note-r2").props.value).toBe("");
});

// Events anderer Veranstalter (#1689): Eintritt aus seiner Angabe wie im Web, „Tickets kaufen“ öffnet den Shop im Browser;
// Altdaten ohne Angabe sagen „noch nicht bekannt“ statt „frei“.
test("fremder Veranstalter: Preis, Zusatz und Ticket-Knopf; ohne Angabe „noch nicht bekannt“", async () => {
  const { Linking } = jest.requireActual("react-native");
  const openURL = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  mockGet.mockResolvedValue({ data: { ...EVENT, offer: null, has_registration: false, owned_by_club: false,
    external_entry: { mode: "paid", price: "ab 12 €", ticket_url: "https://tickets.example.org/messe", note: null } } });
  const view = await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
  expect(within(screen.getByTestId("event-facts-entry")).getByText("ab 12 €")).toBeTruthy();
  expect(within(screen.getByTestId("event-facts-entry")).getByText("Tickets beim Veranstalter")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("event-facts-tickets"));
  expect(openURL).toHaveBeenCalledWith("https://tickets.example.org/messe");
  await view.unmount();

  mockGet.mockResolvedValue({ data: { ...EVENT, offer: null, has_registration: false, owned_by_club: false } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
  expect(within(screen.getByTestId("event-facts-entry")).getByText("noch nicht bekannt")).toBeTruthy();
  expect(screen.queryByTestId("event-facts-tickets")).toBeNull();
  openURL.mockRestore();
});

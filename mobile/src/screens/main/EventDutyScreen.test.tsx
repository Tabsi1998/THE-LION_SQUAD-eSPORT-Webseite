import React from "react";
import { Linking } from "react-native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventDutyScreen } from "./EventDutyScreen";

// „Mein Dienst“ (#2635 Stufe 3, wie EventDutyPage im Web): eigene Dienste mit Ort, Aufgaben, Pause und Ansprechperson - das
// Telefon nur, wenn der Server es schickt (eigener Bereich); darunter der ganze Plan mit Namen. Wer nicht eingeteilt ist, liest
// einen Satz; bei einer Absage steht sie deutlich oben. Namen sind erfunden.

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));
const mockAuth = { user: { id: "u-anna", username: "anna" } as Record<string, unknown> | null };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
jest.mock("../../live", () => ({ isGuestUser: (user: { id?: string } | null) => !user || user.id === "guest" }));
const mockOpenSignIn = jest.fn();
const mockOpenTab = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({
  openSignIn: (...args: unknown[]) => mockOpenSignIn(...args),
  openTab: (...args: unknown[]) => mockOpenTab(...args),
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const navigate = jest.fn();
const navigation = { navigate } as never;
const route = { key: "d", name: "EventDuty", params: { id: "winterfest" } } as never;

const DAY = { date: "2026-12-12", kind: "event", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z" };
const VIEW = {
  event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", cancelled: false, url: null as string | null, days: [DAY] },
  published_at: "2026-11-27T18:00:00Z",
  first_seen: true,
  mine: [
    { id: "s-1", kind: "duty", area_id: "a-1", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", minutes: 240 },
    { id: "p-1", kind: "break", area_id: "a-1", event_day: DAY.date, start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T13:30:00Z", minutes: 30 },
    { id: "s-3", kind: "duty", area_id: "a-2", event_day: DAY.date, start_at: "2026-12-12T17:00:00Z", end_at: "2026-12-12T19:00:00Z", minutes: 120 },
  ],
  areas: [
    { id: "a-1", name: "Einlass", color: "#4FD1C5", description: "", tasks: ["Bänder ausgeben"], place: "Haupteingang", location: "Messehalle",
      contact_name: "Lena Leitung", contact_phone: "+43 660 1234567", mine: true },
    // Fremder Bereich: der Server schickt kein Telefon - die App zeigt auch keines.
    { id: "a-2", name: "Bar", color: "#B794F4", description: "", tasks: [], place: "", location: null, contact_name: "Max Theke", contact_phone: null, mine: false },
  ],
  plan: [{ date: DAY.date, areas: [
    { area_id: "a-1", blocks: [{ id: "s-1", kind: "duty", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", name: "Anna Helferin", me: true }] },
    { area_id: "a-2", blocks: [{ id: "s-2", kind: "duty", start_at: "2026-12-12T12:00:00Z", end_at: "2026-12-12T18:00:00Z", name: "Ben Helfer", me: false }] },
  ] }],
};

beforeEach(() => {
  jest.clearAllMocks();
  mockAuth.user = { id: "u-anna", username: "anna" };
});

test("die eigenen Dienste mit Pause, Aufgaben, Ort - das Telefon nur im eigenen Bereich", async () => {
  // Feste Uhr im Jahr des Plans: Ein Datum aus einem anderen Jahr bekäme die Jahreszahl dazu (Zeitreise-Probe, #2672).
  jest.useFakeTimers({ now: new Date("2026-12-01T10:00:00Z"), doNotFake: ["nextTick", "setImmediate"] });
  try {
    await ownDutiesWithPhone();
  } finally {
    jest.useRealTimers();
  }
});

async function ownDutiesWithPhone() {
  mockGet.mockResolvedValue({ data: VIEW });
  const call = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  const card = await screen.findByTestId("event-duty-block-s-1");
  expect(mockGet).toHaveBeenCalledWith("/events/winterfest/dienst");
  expect(card).toHaveTextContent(/12:00–16:00/);
  expect(card).toHaveTextContent(/4 Std\./);
  expect(card).toHaveTextContent(/Einlass/);
  expect(card).toHaveTextContent(/Messehalle · Haupteingang/);
  expect(card).toHaveTextContent(/Bänder ausgeben/);
  expect(card).toHaveTextContent(/Ansprechperson: Lena Leitung/);
  expect(within(card).getByTestId("event-duty-pause-p-1")).toHaveTextContent("Pause 14:00–14:30");
  // Die Pause liegt im Dienst - keine eigene Karte.
  expect(screen.queryByTestId("event-duty-block-p-1")).toBeNull();
  await fireEvent.press(within(card).getByTestId("event-duty-phone"));
  expect(call).toHaveBeenCalledWith("tel:+436601234567");
  // Fremder Bereich: Ansprechperson ja, Telefon nein.
  const bar = screen.getByTestId("event-duty-block-s-3");
  expect(bar).toHaveTextContent(/Ansprechperson: Max Theke/);
  expect(within(bar).queryByTestId("event-duty-phone")).toBeNull();
  expect(screen.getByTestId("event-duty-stand")).toHaveTextContent("Stand vom Fr 27. November · 19:00");
  // „Mein Dienst“ steht nur in der Kopfzeile des Stapels, nicht noch einmal auf der Seite (Review).
  expect(screen.queryByText("Mein Dienst")).toBeNull();
  expect(screen.getByTestId("event-duty-event")).toHaveTextContent("Winterfest");
  expect(screen.queryByTestId("event-duty-cancelled")).toBeNull();
  call.mockRestore();
}

test("der ganze Plan mit Namen - die eigene Zeile als „du“, ohne Telefon; ohne Freigabe kein Link zur Event-Seite", async () => {
  mockGet.mockResolvedValue({ data: VIEW });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  const plan = await screen.findByTestId("event-duty-plan");
  expect(within(plan).getByTestId("event-duty-plan-row-s-1")).toHaveTextContent(/Anna Helferin \(du\)/);
  expect(within(plan).getByTestId("event-duty-plan-row-s-1").props.accessibilityLabel).toBe("12:00–16:00, Anna Helferin (du)");
  expect(within(plan).getByTestId("event-duty-plan-row-s-2")).toHaveTextContent(/Ben Helfer/);
  expect(plan).not.toHaveTextContent(/\+43/);
  // Die vereinsinterne Event-Seite ist für die Person zu (`url` leer): nur der Name, kein Link.
  await fireEvent.press(screen.getByTestId("event-duty-event"));
  expect(navigate).not.toHaveBeenCalled();
});

test("mit Freigabe führt der Name zur Event-Seite", async () => {
  mockGet.mockResolvedValue({ data: { ...VIEW, event: { ...VIEW.event, url: "/events/winterfest" } } });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("event-duty-event"));
  expect(navigate).toHaveBeenCalledWith("EventDetail", { id: "winterfest" });
});

test("abgesagt: Banner oben, die Dienste als entfallen markiert", async () => {
  mockGet.mockResolvedValue({ data: { ...VIEW, event: { ...VIEW.event, status: "cancelled", cancelled: true } } });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  expect(await screen.findByTestId("event-duty-cancelled")).toHaveTextContent(/Das Event ist abgesagt – deine Dienste entfallen\./);
  expect(screen.getByTestId("event-duty-cancelled")).toHaveTextContent(/Du musst nicht kommen/);
  const card = screen.getByTestId("event-duty-block-s-1");
  expect(card).toHaveTextContent(/Entfällt/);
  expect(card).not.toHaveTextContent(/4 Std\./);
});

test("nicht eingeteilt (404): ein Satz statt einer leeren Seite, mit dem Weg zu den Events", async () => {
  mockGet.mockRejectedValue(Object.assign(new Error("Nicht gefunden"), { isAxiosError: true, response: { status: 404, data: { detail: "Nicht gefunden" } } }));
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  const missing = await screen.findByTestId("event-duty-missing");
  expect(missing).toHaveTextContent(/Kein Dienst gefunden/);
  expect(missing).toHaveTextContent(/frag bei der Leitung nach/);
  // Über den Tab, nicht über den Stapel: aus einer Benachrichtigung liegt die Seite oft über Home (Review #2635).
  await fireEvent.press(screen.getByTestId("event-duty-to-events"));
  expect(mockOpenTab).toHaveBeenCalledWith("TournamentList", { filter: "events" });
  expect(navigate).not.toHaveBeenCalled();
});

test("als Gast: anmelden statt laden", async () => {
  mockAuth.user = null;
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-duty-guest")).toBeTruthy());
  expect(mockGet).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId("event-duty-sign-in"));
  expect(mockOpenSignIn).toHaveBeenCalledTimes(1);
});

// Review: eine unvollständige Antwort ohne `event` (oder ohne Listen) darf die Seite nicht abstürzen lassen.
test("Antwort ohne Event: die Dienste stehen, der Name heißt „Event“, kein Link", async () => {
  const { event: _event, ...withoutEvent } = VIEW;
  mockGet.mockResolvedValue({ data: withoutEvent });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  expect(await screen.findByTestId("event-duty-block-s-1")).toHaveTextContent(/12:00–16:00/);
  expect(screen.getByTestId("event-duty-event")).toHaveTextContent("Event");
  await fireEvent.press(screen.getByTestId("event-duty-event"));
  expect(navigate).not.toHaveBeenCalled();
  expect(screen.queryByTestId("event-duty-cancelled")).toBeNull();

  mockGet.mockResolvedValue({ data: { published_at: null, mine: [VIEW.mine[0]] } });
  await screen.unmount();
  await render(<EventDutyScreen navigation={navigation} route={{ key: "d2", name: "EventDuty", params: { id: "anderes" } } as never} />);
  expect(await screen.findByTestId("event-duty-block-s-1")).toHaveTextContent(/Bereich/);
  expect(screen.queryByTestId("event-duty-plan")).toBeNull();
});

// Review: Nach dem Anmelden lud die Seite zweimal - der zweite Abruf kam mit `first_seen: false` zurück, der neue Dienst leuchtete
// nicht. Jetzt genau ein Abruf; ein anderes Konto lädt wieder genau einmal.
test("nach dem Anmelden genau ein Abruf - mit einem anderen Konto wieder genau einer", async () => {
  mockAuth.user = null;
  mockGet.mockResolvedValue({ data: VIEW });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  expect(mockGet).not.toHaveBeenCalled();
  mockAuth.user = { id: "u-anna", username: "anna" };
  await screen.rerender(<EventDutyScreen navigation={navigation} route={route} />);
  await screen.findByTestId("event-duty-block-s-1");
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));
  mockAuth.user = { id: "u-ben", username: "ben" };
  await screen.rerender(<EventDutyScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(2));
  await screen.findByTestId("event-duty-block-s-1");
  expect(mockGet.mock.calls.every(([url]) => url === "/events/winterfest/dienst")).toBe(true);
});

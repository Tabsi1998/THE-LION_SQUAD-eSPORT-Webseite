import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { EventDetailScreen } from "./EventDetailScreen";

// Persönlicher Link einer Begleitung in der App (#2615): Android öffnet /events/<slug>?access=… im Event-Screen. Der
// Zugang geht wie im Web bei jedem Abruf der Seite mit (Event, Hinweise, Abstimmen, Anmelden, Verknüpfen) - nur im
// Speicher, nie abgelegt. Mit Konto lässt sich der Link verknüpfen; ohne Konto der Weg zur Anmeldung, danach lädt die
// Seite mit Konto neu.

const mockGet = jest.fn();
const mockPost = jest.fn();
const mockPut = jest.fn();
jest.mock("../../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
    put: (...args: unknown[]) => mockPut(...args),
    patch: jest.fn(async () => ({ data: {} })),
    delete: jest.fn(async () => ({ data: {} })),
  },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
const mockAuth: { user: { id: string; username: string } | null } = { user: null };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
jest.mock("../../live", () => ({ isGuestUser: (user: unknown) => !user }));
const mockOpenSignIn = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: (...args: unknown[]) => mockOpenSignIn(...args) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../lib/calendarHint", () => ({ offerCalendarHint: jest.fn() }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("../../notifications/pushPrompt", () => ({
  ...jest.requireActual("../../notifications/pushPrompt"),
  afterOwnRegistration: jest.fn(),
}));
jest.mock("../../components/AddToCalendarButton", () => ({ AddToCalendarButton: () => null }));
jest.mock("../../components/RichText", () => ({ RichText: () => null }));

const TOKEN = "Zugang_Test-123";
const navigation = { navigate: jest.fn(), getParent: () => ({ navigate: jest.fn() }) } as never;
const routeWith = (access?: string) => ({ key: "e", name: "EventDetail", params: access ? { id: "silvester-test", access } : { id: "silvester-test" } }) as never;

const POLL = {
  id: "p1", question: "Welche Musik um Mitternacht?", options: [{ code: "a", label: "Walzer" }, { code: "b", label: "Techno" }], voters: "with_companions",
  max_choices: 1, status: "open", rights: [{ right_id: "companion:c1", for: "companion", state: "open", choices: [], can_use: true }], can_vote: true,
  result: null, result_hidden: true, closes_at: "2099-12-30T17:00:00Z",
};

const EVENT = {
  id: "e1", slug: "silvester-test", name: "Silvester-Test", status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" },
  // Nur für Mitglieder: ohne den Zugang sähe die Person das Event gar nicht.
  visibility: "members",
  start_date: "2099-12-31T19:00:00Z", has_registration: true, allow_companions: true, max_companions_per_registration: 2, offer: null,
  registration_summary: { registered_count: 3, reserved_seats: 4 }, own_registration: null, registrations: [], participant_view: "none",
};

const ACCESS = { name: "Gast Anna", registrant_name: "Test Person", status: "registered", account_linked: false, can_link_account: false };

function answer(data: Record<string, unknown>) {
  mockGet.mockImplementation(async (path: string) => {
    if (path.endsWith("/notices")) return { data: { items: [] } };
    if (path.endsWith("/friends")) return { data: { friends: [] } };
    return { data: { ...EVENT, ...data } };
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  mockAuth.user = null;
});

test("Link mit ?access=: Event (nur Mitglieder) und Hinweise mit Zugang, die Sicht der Begleitung ohne Konto", async () => {
  answer({ companion_access: ACCESS });
  await render(<EventDetailScreen navigation={navigation} route={routeWith(TOKEN)} />);
  await waitFor(() => expect(screen.getByTestId("event-companion-access")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/events/silvester-test", { params: { access: TOKEN } });
  expect(mockGet).toHaveBeenCalledWith("/events/silvester-test/notices", { params: { access: TOKEN } });
  expect(screen.getByText("Vereinsintern")).toBeTruthy();
  expect(screen.getByTestId("event-companion-name")).toHaveTextContent("Eingetragen als Gast Anna · mit Test Person");
  // Ohne Konto: kein Verknüpfen, sondern der Weg zur Anmeldung - wie im Web.
  expect(screen.queryByTestId("event-companion-claim")).toBeNull();
  expect(screen.getByTestId("event-companion-login")).toHaveTextContent(/Anmelden und danach hier verknüpfen\. Zum Ansehen brauchst du kein Konto\./);
  await fireEvent.press(screen.getByTestId("event-companion-sign-in"));
  expect(mockOpenSignIn).toHaveBeenCalledTimes(1);
  // Keine eigene Anmeldung über den Begleit-Link.
  expect(screen.queryByTestId("event-register-submit")).toBeNull();
  expect(screen.queryByTestId("event-sign-in")).toBeNull();
});

test("nach dem Anmelden: die Seite lädt mit Konto und demselben Zugang neu - dann „Mit meinem Konto verknüpfen“", async () => {
  answer({ companion_access: ACCESS });
  await render(<EventDetailScreen navigation={navigation} route={routeWith(TOKEN)} />);
  await waitFor(() => expect(screen.getByTestId("event-companion-login")).toBeTruthy());
  const calls = mockGet.mock.calls.filter(([path]) => path === "/events/silvester-test").length;
  answer({ companion_access: { ...ACCESS, can_link_account: true } });
  mockAuth.user = { id: "u-9", username: "gastanna" };
  await screen.rerender(<EventDetailScreen navigation={navigation} route={routeWith(TOKEN)} />);
  await waitFor(() => expect(screen.getByTestId("event-companion-claim")).toBeTruthy());
  const after = mockGet.mock.calls.filter(([path]) => path === "/events/silvester-test");
  expect(after.length).toBe(calls + 1);
  expect(after[after.length - 1]).toEqual(["/events/silvester-test", { params: { access: TOKEN } }]);
  expect(screen.queryByTestId("event-companion-login")).toBeNull();

  mockPost.mockResolvedValueOnce({ data: { ...ACCESS, account_linked: true } });
  answer({ companion_access: { ...ACCESS, account_linked: true, can_vote: true } });
  await fireEvent.press(screen.getByTestId("event-companion-claim"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/events/e1/companion/account", null, { params: { access: TOKEN } }));
  await waitFor(() => expect(screen.getByTestId("event-companion-claimed")).toHaveTextContent("Dein Konto ist verknüpft – das Event findest du ab jetzt auch ohne Link."));
  await waitFor(() => expect(screen.queryByTestId("event-companion-claim")).toBeNull());
});

test("Verknüpfen scheitert: der Satz vom Server, der Knopf bleibt", async () => {
  mockAuth.user = { id: "u-9", username: "gastanna" };
  answer({ companion_access: { ...ACCESS, can_link_account: true } });
  mockPost.mockRejectedValueOnce(new Error("Diese Begleitung ist schon mit einem anderen Konto verknüpft."));
  await render(<EventDetailScreen navigation={navigation} route={routeWith(TOKEN)} />);
  await waitFor(() => expect(screen.getByTestId("event-companion-claim")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-companion-claim"));
  await waitFor(() => expect(screen.getByTestId("event-companion-error")).toHaveTextContent("Diese Begleitung ist schon mit einem anderen Konto verknüpft."));
  expect(screen.getByTestId("event-companion-claim")).toBeTruthy();
});

test("Abstimmen über den Link: die Stimme trägt den Zugang", async () => {
  mockAuth.user = { id: "u-9", username: "gastanna" };
  answer({ companion_access: { ...ACCESS, account_linked: true, can_vote: true }, polls: [POLL] });
  mockPut.mockResolvedValue({ data: { ...POLL, rights: [{ ...POLL.rights[0], state: "used", choices: ["a"] }] } });
  await render(<EventDetailScreen navigation={navigation} route={routeWith(TOKEN)} />);
  await waitFor(() => expect(screen.getByTestId("event-poll-p1-submit")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-a"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/events/e1/polls/p1/vote", { choices: ["a"] }, { params: { access: TOKEN } }));
});

test("Anmelde-Link mit Zugang: die Anmeldung schickt ihn mit", async () => {
  mockAuth.user = { id: "u-2", username: "testperson" };
  answer({});
  mockPost.mockResolvedValue({ data: { status: "registered" } });
  await render(<EventDetailScreen navigation={navigation} route={routeWith(TOKEN)} />);
  await waitFor(() => expect(screen.getByTestId("event-register-submit")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/events/e1/registrations", expect.objectContaining({ companion_count: 0 }), { params: { access: TOKEN } }));
});

test("ohne Link: kein Zugang in den Aufrufen", async () => {
  mockAuth.user = { id: "u-2", username: "testperson" };
  answer({});
  await render(<EventDetailScreen navigation={navigation} route={routeWith()} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/events/silvester-test");
  expect(mockGet.mock.calls.some((call) => call.length > 1)).toBe(false);
});

test("Rechnung schon gestellt: der Satz zur Verwaltung steht da, auch wenn die Anmeldung noch änderbar ist", async () => {
  mockAuth.user = { id: "u-2", username: "testperson" };
  answer({
    offer: { enabled: true, currency: "EUR", positions: [{ key: "beitrag", label: "Kostenbeitrag", amount_cents: 1500, basis: "per_person", optional: false }] },
    own_registration: { id: "r1", status: "registered", seat_count: 2, companion_count: 1, can_edit: true, price: { total_cents: 3000, billing_status: "invoiced", invoice_ref: "R-1" } },
  });
  await render(<EventDetailScreen navigation={navigation} route={routeWith()} />);
  await waitFor(() => expect(screen.getByTestId("event-companion-change-hint")).toHaveTextContent(/Der Beleg besteht schon/));
  expect(screen.getByTestId("event-edit-link")).toBeTruthy();
  await screen.unmount();
  // Noch offen (pending) und änderbar: kein Umweg-Satz, „Anmeldung ändern“ reicht.
  answer({
    offer: { enabled: true, currency: "EUR", positions: [{ key: "beitrag", label: "Kostenbeitrag", amount_cents: 1500, basis: "per_person", optional: false }] },
    own_registration: { id: "r1", status: "registered", seat_count: 2, companion_count: 1, can_edit: true, price: { total_cents: 3000, billing_status: "pending" } },
  });
  await render(<EventDetailScreen navigation={navigation} route={routeWith()} />);
  await waitFor(() => expect(screen.getByTestId("event-edit-link")).toBeTruthy());
  expect(screen.queryByTestId("event-companion-change-hint")).toBeNull();
});

test("„Anmeldung geändert.“ verschwindet nach ein paar Sekunden", async () => {
  jest.useFakeTimers();
  mockAuth.user = { id: "u-2", username: "testperson" };
  answer({ own_registration: { id: "r1", status: "registered", seat_count: 1, companion_count: 0, can_edit: true, companions: [] } });
  await render(<EventDetailScreen navigation={navigation} route={routeWith()} />);
  await waitFor(() => expect(screen.getByTestId("event-edit-link")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-edit-link"));
  await fireEvent.changeText(screen.getByTestId("event-edit-note"), "komme später");
  await fireEvent.press(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(screen.getByTestId("event-edit-saved")).toBeTruthy());
  await act(async () => { jest.advanceTimersByTime(5000); });
  expect(screen.queryByTestId("event-edit-saved")).toBeNull();
  jest.useRealTimers();
});

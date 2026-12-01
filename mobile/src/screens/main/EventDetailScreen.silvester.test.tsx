import React from "react";
import { Alert } from "react-native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventDetailScreen } from "./EventDetailScreen";

// Silvester-Funktionen des Events in der App (#2612, #2614, #2615) - dieselben Routen und Sätze wie im Web: Abstimmungen,
// Mindestanzahl mit Absagegrund und Begleitpersonen mit Namen. (Plan A/B/C beim Ort, #2613, folgt eigens - das Modell
// wird gerade umgebaut.)

const mockGet = jest.fn();
const mockPost = jest.fn();
const mockPatch = jest.fn();
const mockPut = jest.fn();
const mockDelete = jest.fn();
jest.mock("../../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
    patch: (...args: unknown[]) => mockPatch(...args),
    put: (...args: unknown[]) => mockPut(...args),
    delete: (...args: unknown[]) => mockDelete(...args),
  },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1", username: "testperson" } }) }));
jest.mock("../../live", () => ({ isGuestUser: () => false }));
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: jest.fn() }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../lib/calendarHint", () => ({ offerCalendarHint: jest.fn() }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("../../notifications/pushPrompt", () => ({
  ...jest.requireActual("../../notifications/pushPrompt"),
  afterOwnRegistration: jest.fn(),
}));
jest.mock("../../components/AddToCalendarButton", () => ({ AddToCalendarButton: () => null }));
jest.mock("../../components/RichText", () => ({ RichText: () => null }));
const mockCopy = jest.fn(async () => true);
jest.mock("expo-clipboard", () => ({ setStringAsync: (...args: unknown[]) => mockCopy(...(args as [])) }));

const navigate = jest.fn();
const navigation = { navigate, getParent: () => ({ navigate }) } as never;
const route = { key: "e", name: "EventDetail", params: { id: "silvester-test" } } as never;

const EVENT = {
  id: "e1",
  slug: "silvester-test",
  name: "Silvester-Test",
  status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" },
  visibility: "public",
  start_date: "2099-12-31T19:00:00Z",
  location: "Clubheim Test",
  address: "Teststraße 1",
  city: "Wien",
  has_registration: true,
  allow_companions: true,
  max_companions_per_registration: 2,
  offer: null,
  registration_summary: { registered_count: 3, reserved_seats: 4, companion_count: 1 },
  own_registration: null,
  registrations: [],
  participant_view: "none",
  can_check_in: false,
};

const POLL = {
  id: "p1", question: "Welche Musik um Mitternacht?", options: [{ code: "a", label: "Walzer" }, { code: "b", label: "Techno" }],
  max_choices: 1, status: "open", rights: [{ right_id: "user:u-1", state: "open", choices: [], can_use: true }], can_vote: true,
  result: null, result_hidden: true, results_visibility: "after_close", closes_at: "2099-12-30T17:00:00Z",
};

beforeEach(() => {
  jest.clearAllMocks();
  mockPost.mockResolvedValue({ data: {} });
  mockPatch.mockResolvedValue({ data: {} });
});

async function open(data: Record<string, unknown>) {
  mockGet.mockResolvedValue({ data: { ...EVENT, ...data } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
}

// ---------------------------------------------------------------- Begleitpersonen (#2615)

test("Anmelden mit Begleitung: Zeilen mit Namen statt Zahl, der freigegebene Hinweis, Name Pflicht", async () => {
  await open({});
  expect(screen.queryByTestId("event-register-companions-privacy")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-register-companions-add"));
  expect(screen.getByTestId("event-register-companions-privacy")).toHaveTextContent(/^Du gibst hier Daten anderer Personen an uns weiter\./);
  // Ohne Namen geht nichts hinaus - der Satz steht direkt über dem Knopf.
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  expect(mockPost).not.toHaveBeenCalled();
  expect(screen.getByTestId("event-register-error")).toHaveTextContent("Begleitperson 1: Bitte einen Namen eingeben.");
  await fireEvent.changeText(screen.getByTestId("event-register-companions-name-0"), "Gast Anna");
  await fireEvent.changeText(screen.getByTestId("event-register-companions-email-0"), "anna@lionsquad-test.at");
  await fireEvent.press(screen.getByTestId("event-register-companions-add"));
  await fireEvent.changeText(screen.getByTestId("event-register-companions-name-1"), "Gast Ben");
  // Die Höchstzahl ist erreicht.
  expect(screen.getByTestId("event-register-companions-add").props.accessibilityState).toMatchObject({ disabled: true });
  // Eine wieder entfernen.
  await fireEvent.press(screen.getByTestId("event-register-companions-remove-1"));
  expect(screen.queryByTestId("event-register-companions-row-1")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/events/e1/registrations", {
    companion_count: 1, companions: [{ name: "Gast Anna", email: "anna@lionsquad-test.at" }], note: null, selected_positions: [],
  }));
});

test("falsche Mail-Adresse der Begleitung: kein Absenden, der Satz dazu", async () => {
  await open({});
  await fireEvent.press(screen.getByTestId("event-register-companions-add"));
  await fireEvent.changeText(screen.getByTestId("event-register-companions-name-0"), "Gast Anna");
  await fireEvent.changeText(screen.getByTestId("event-register-companions-email-0"), "anna-at-test");
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  expect(mockPost).not.toHaveBeenCalled();
  expect(screen.getByTestId("event-register-error")).toHaveTextContent("Begleitperson 1: Diese E-Mail-Adresse stimmt nicht.");
});

const OWN = {
  id: "r1", status: "registered", seat_count: 2, companion_count: 1, can_cancel: true, can_edit: true,
  companions: [{ id: "c1", name: "Gast Anna", email: "anna@lionsquad-test.at", has_link: false, account_linked: false }],
};

test("Deine Begleitung: Link erstellen und kopieren, per Mail schicken", async () => {
  await open({ own_registration: OWN });
  const row = screen.getByTestId("event-companion-c1");
  expect(within(row).getByTestId("event-companion-c1-state")).toHaveTextContent("Noch kein Link");
  mockPost.mockResolvedValueOnce({ data: { absolute_url: "https://lionsquad.test/events/silvester-test?access=geheim" } });
  await fireEvent.press(screen.getByTestId("event-companion-c1-link"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/events/e1/registrations/me/companions/c1/link", { send_mail: false }));
  await waitFor(() => expect(screen.getByTestId("event-companion-c1-url")).toHaveTextContent("https://lionsquad.test/events/silvester-test?access=geheim"));
  await fireEvent.press(screen.getByTestId("event-companion-c1-copy"));
  await waitFor(() => expect(mockCopy).toHaveBeenCalledWith("https://lionsquad.test/events/silvester-test?access=geheim"));
  mockPost.mockResolvedValueOnce({ data: { absolute_url: "https://lionsquad.test/x" } });
  await fireEvent.press(screen.getByTestId("event-companion-c1-mail"));
  await waitFor(() => expect(mockPost).toHaveBeenLastCalledWith("/events/e1/registrations/me/companions/c1/link", { send_mail: true }));
  await waitFor(() => expect(screen.getByTestId("event-companion-c1-notice")).toHaveTextContent("Der Link ist per Mail an Gast Anna unterwegs."));
});

test("verknüpfte Begleitung: neuer Link fragt nach und löst die Verknüpfung; „Verknüpfung lösen“ einzeln", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation((_title, _text, buttons) => {
    buttons?.[1]?.onPress?.();
  });
  await open({ own_registration: { ...OWN, companions: [{ ...OWN.companions[0], has_link: true, account_linked: true }] } });
  expect(screen.getByTestId("event-companion-c1-state")).toHaveTextContent("Konto verknüpft");
  mockPost.mockResolvedValueOnce({ data: { url: "/events/silvester-test?access=neu" } });
  await fireEvent.press(screen.getByTestId("event-companion-c1-link"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/events/e1/registrations/me/companions/c1/link", { send_mail: false, unlink_account: true }));
  expect(alert.mock.calls[0][0]).toBe("Verknüpfung lösen?");
  mockDelete.mockResolvedValueOnce({ data: {} });
  await fireEvent.press(screen.getByTestId("event-companion-c1-unlink"));
  await waitFor(() => expect(mockDelete).toHaveBeenCalledWith("/events/e1/registrations/me/companions/c1/account"));
  alert.mockRestore();
});

test("Rückfrage abgebrochen: kein neuer Link", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation((_title, _text, buttons) => {
    buttons?.[0]?.onPress?.();
  });
  await open({ own_registration: { ...OWN, companions: [{ ...OWN.companions[0], has_link: true }] } });
  await fireEvent.press(screen.getByTestId("event-companion-c1-link"));
  await waitFor(() => expect(alert).toHaveBeenCalled());
  expect(mockPost).not.toHaveBeenCalled();
  alert.mockRestore();
});

test("Anmeldung ändern: eine Begleitung entfernen, eine dazunehmen - die Liste geht an PATCH …/me", async () => {
  await open({ own_registration: OWN });
  await fireEvent.press(screen.getByTestId("event-edit-link"));
  expect(screen.getByTestId("event-edit-companions-name-0").props.value).toBe("Gast Anna");
  await fireEvent.press(screen.getByTestId("event-edit-companions-add"));
  await fireEvent.changeText(screen.getByTestId("event-edit-companions-name-1"), "Gast Ben");
  await fireEvent.press(screen.getByTestId("event-edit-companions-remove-0"));
  await fireEvent.press(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/events/e1/registrations/me", { companions: [{ name: "Gast Ben" }], companion_count: 1 }));
  await waitFor(() => expect(screen.getByTestId("event-edit-saved")).toHaveTextContent("Anmeldung geändert."));
});

test("Anmeldung ändern: ohne Namen kein Speichern; nach der Frist (can_edit false) kein Knopf", async () => {
  await open({ own_registration: OWN });
  await fireEvent.press(screen.getByTestId("event-edit-link"));
  await fireEvent.press(screen.getByTestId("event-edit-companions-add"));
  await fireEvent.press(screen.getByTestId("event-edit-save"));
  expect(mockPatch).not.toHaveBeenCalled();
  expect(screen.getByTestId("event-edit-error")).toHaveTextContent("Begleitperson 2: Bitte einen Namen eingeben.");
  await screen.unmount();
  await open({ own_registration: { ...OWN, can_edit: false } });
  expect(screen.queryByTestId("event-edit-link")).toBeNull();
  // Die eigenen Begleitungen stehen trotzdem da.
  expect(screen.getByTestId("event-companions-own")).toBeTruthy();
});

test("ältere Anmeldung nur mit Zahl: keine Liste „Deine Begleitung“, Ändern schickt nur die Zahl", async () => {
  await open({ own_registration: { ...OWN, companions: undefined, companion_count: 2, seat_count: 3 } });
  expect(screen.queryByTestId("event-companions-own")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-edit-link"));
  await fireEvent.press(screen.getByTestId("event-edit-companions-remove-1"));
  await fireEvent.press(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/events/e1/registrations/me", { companion_count: 1 }));
});

test("als Begleitung mit verknüpftem Konto: der eigene Eintrag statt einer Anmeldung", async () => {
  await open({ companion_access: { name: "Gast Anna", registrant_name: "Test Person", status: "registered", account_linked: true, can_vote: true } });
  expect(screen.getByTestId("event-companion-status")).toHaveTextContent("Du bist als Begleitung dabei");
  expect(screen.getByTestId("event-companion-name")).toHaveTextContent("Eingetragen als Gast Anna · mit Test Person");
  expect(screen.queryByTestId("event-register-submit")).toBeNull();
  expect(screen.queryByTestId("event-facts-register")).toBeNull();
});

test("Verwaltung: die Namen der Begleitung in der Teilnehmerliste", async () => {
  await open({
    participant_view: "staff",
    registrations: [{ id: "r1", display_name: "Test Person", status: "registered", seat_count: 3, companion_count: 2, companions: [{ id: "c1", name: "Gast Anna" }, { id: "c2", name: "Gast Ben" }] }],
  });
  // In den Gesichtern (#2676) unter dem Namen, wie im Web - und in der ausgeklappten Liste der Verwaltung.
  expect(screen.getByTestId("event-participant-companions-r1")).toHaveTextContent("mit Gast Anna, Gast Ben");
  expect(screen.getByTestId("event-participant-plus-r1")).toHaveTextContent("+2 Begleitung");
  await fireEvent.press(screen.getByTestId("event-participants-toggle"));
  expect(screen.getByTestId("event-staff-row-r1-companions")).toHaveTextContent("mit Gast Anna, Gast Ben");
});

// ---------------------------------------------------------------- Abstimmungen (#2612)

test("Abstimmungen stehen auf der Event-Seite und stimmen über die Route des Webs ab", async () => {
  mockPut.mockResolvedValue({ data: { ...POLL, rights: [{ ...POLL.rights[0], state: "used", choices: ["b"] }] } });
  await open({ own_registration: OWN, polls: [POLL] });
  expect(screen.getByTestId("event-polls")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-b"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/events/e1/polls/p1/vote", { choices: ["b"] }));
  await waitFor(() => expect(screen.getByTestId("event-poll-p1-own")).toHaveTextContent("Deine Stimme: Techno"));
});

// ---------------------------------------------------------------- Mindestanzahl und Absage (#2614)

test("Mindestzahl bis zur Frist im Fakten-Kasten", async () => {
  await open({ minimum: { count: 8, deadline: "2099-12-18T17:00:00Z", count_companions: true, public: true, have: 5, missing: 3, state: "open" } });
  const row = screen.getByTestId("event-facts-minimum");
  expect(row).toHaveTextContent(/Findet ab 8 Personen statt/);
  expect(row).toHaveTextContent(/Noch 3 bis /);
});

test("abgesagt mit Grund: der Satz oben; keine Anmeldung, keine Abstimmung, keine Mindestzahl", async () => {
  await open({
    status: "cancelled",
    cancel_reason: "Zu wenige Anmeldungen bis zur Frist.",
    own_registration: { ...OWN, status: "cancelled", cancelled_with_event: true },
    polls: [POLL],
    minimum: { count: 8, deadline: "2099-12-18T17:00:00Z", public: true, missing: 3, state: "open" },
  });
  expect(screen.getByTestId("event-cancelled")).toHaveTextContent(/^Event abgesagt/);
  expect(screen.getByTestId("event-cancelled")).toHaveTextContent(/Grund: Zu wenige Anmeldungen bis zur Frist\. Deine Anmeldung wurde mit der Absage storniert\./);
  expect(screen.queryByTestId("event-register-submit")).toBeNull();
  expect(screen.queryByTestId("event-facts-register")).toBeNull();
  expect(screen.queryByTestId("event-polls")).toBeNull();
  expect(screen.queryByTestId("event-facts-minimum")).toBeNull();
});

test("abgesagt ohne Grund: nur „Dieses Event findet nicht statt.“", async () => {
  await open({ status: "cancelled" });
  expect(screen.getByTestId("event-cancelled")).toHaveTextContent(/Dieses Event findet nicht statt\.$/);
  expect(screen.getByTestId("event-cancelled")).not.toHaveTextContent(/Grund:/);
});

// ---------------------------------------------------------------- Getränke-Strichliste (#2616)

test("Strichliste auf der Event-Seite: Getränke tippen setzt den eigenen Strich über die Route des Webs", async () => {
  const tally = {
    enabled: true, status: "open", window: "open", window_text: "", can_mark: true, reason: null, reason_text: "",
    drinks: [{ id: "d1", name: "Glühwein", price_cents: 300 }],
    guests: [{ key: "user:u-1", self: true, count: 0, total_cents: 0, paid_cents: 0, balance_cents: 0, pay_status: "none", marks: [] }],
  };
  await open({ tally });
  expect(screen.getByTestId("event-tally")).toBeTruthy();
  mockPost.mockResolvedValueOnce({ data: { mark: { id: "m1" }, duplicate: false, tally: { ...tally, guests: [{ ...tally.guests[0], count: 1, total_cents: 300, balance_cents: 300, pay_status: "open", marks: [] }] } } });
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(screen.getByTestId("event-tally-total")).toHaveTextContent("3,00 €"));
  expect(mockPost.mock.calls[0][0]).toBe("/events/e1/tally/marks");
});

test("ohne Strichliste (älterer Server, ausgeschaltet): keine Karte", async () => {
  await open({});
  expect(screen.queryByTestId("event-tally")).toBeNull();
});

test("abgesagtes Event: keine Strichliste, auch wenn der Server sie mitschickt (wie im Web)", async () => {
  await open({
    status: "cancelled",
    tally: { enabled: true, status: "open", window: "open", can_mark: false, drinks: [{ id: "d1", name: "Glühwein", price_cents: 300 }], guests: [] },
  });
  expect(screen.getByTestId("event-cancelled")).toBeTruthy();
  expect(screen.queryByTestId("event-tally")).toBeNull();
});
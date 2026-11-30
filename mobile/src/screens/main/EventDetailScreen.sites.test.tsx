import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventDetailScreen } from "./EventDetailScreen";

// Pläne A/B/C je Standort (#2636) in der App - wie im Web (EventSites, EventSiteChoice): der Ablauf mit Zeit, Ort und
// Plan, abgesagte Pläne und Standorte durchgestrichen mit Grund, die Abstimmung beim Standort und „Wo bist du dabei?“
// bei der Anmeldung und beim Ändern. Die Zeit des Events kommt fertig vom Server.

const mockGet = jest.fn();
const mockPost = jest.fn();
const mockPatch = jest.fn();
const mockPut = jest.fn();
jest.mock("../../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
    patch: (...args: unknown[]) => mockPatch(...args),
    put: (...args: unknown[]) => mockPut(...args),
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

const navigate = jest.fn();
const navigation = { navigate, getParent: () => ({ navigate }) } as never;
const route = { key: "e", name: "EventDetail", params: { id: "silvester-test" } } as never;

const plan = (key: string, index: number, extra: Record<string, unknown> = {}) => ({
  key, label: `Plan ${String.fromCharCode(65 + index)}`, letter: String.fromCharCode(65 + index), index, name: `Hang ${index + 1}`,
  address_line: `Bergweg ${index + 1}, 6300 Testdorf`, own_time: false, cancelled: false, cancel_reason: "", current: false, chosen: false,
  start_date: null, end_date: null, ...extra,
});

const RODELN = {
  key: "rodeln", name: "Rodeln", label: "Rodeln", place_name: "Hang 1", address_line: "Bergweg 1, 6300 Testdorf",
  start_date: "2099-12-31T13:00:00Z", end_date: "2099-12-31T16:00:00Z", has_plans: true, cancelled: false, cancel_reason: "",
  current_plan: "plan-a", decided: false, chosen_by: null, poll_id: "p-rodeln", note: "",
  plans: [plan("plan-a", 0, { current: true }), plan("plan-b", 1), plan("plan-c", 2, { cancelled: true, cancel_reason: "zu wenig Schnee" })],
};
const PARTY = {
  key: "party", name: "Silvesterparty", label: "Silvesterparty", place_name: "Vereinsheim", address_line: "Teststraße 1, 6300 Testdorf",
  start_date: "2099-12-31T18:00:00Z", end_date: "2100-01-01T01:00:00Z", has_plans: false, plans: [], cancelled: false, cancel_reason: "",
  current_plan: null, decided: true, chosen_by: null, poll_id: null,
};

const SITE_POLL = {
  id: "p-rodeln", question: "Rodeln: welcher Plan?", location_key: "rodeln",
  options: [{ code: "plan-a", label: "Plan A: Hang 1" }, { code: "plan-b", label: "Plan B: Hang 2" }],
  cancelled_options: [{ code: "plan-c", label: "Plan C: Hang 3", reason: "zu wenig Schnee" }],
  max_choices: 1, status: "open", voters: "registered", rights: [{ right_id: "user:u-1", state: "open", choices: [], can_use: true }], can_vote: true,
  result: null, result_hidden: true, results_visibility: "after_close", closes_at: "2099-12-30T17:00:00Z",
};
const OTHER_POLL = {
  id: "p-musik", question: "Welche Musik um Mitternacht?", options: [{ code: "a", label: "Walzer" }, { code: "b", label: "Techno" }],
  max_choices: 1, status: "open", rights: [{ right_id: "user:u-1", state: "open", choices: [], can_use: true }], can_vote: true,
  result: null, result_hidden: true, results_visibility: "after_close",
};

const EVENT = {
  id: "e1", slug: "silvester-test", name: "Silvester-Test", status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" }, visibility: "public",
  start_date: "2099-12-31T13:00:00Z", end_date: "2100-01-01T01:00:00Z", location: "Hang 1", city: "Testdorf",
  has_registration: true, allow_companions: true, max_companions_per_registration: 2, offer: null,
  registration_summary: { registered_count: 3, reserved_seats: 4 }, own_registration: null, registrations: [],
  participant_view: "none", can_check_in: false, locations: [RODELN, PARTY], polls: [SITE_POLL, OTHER_POLL],
};

const OWN = { id: "r1", status: "registered", seat_count: 1, companion_count: 0, companions: [], can_cancel: true, can_edit: true, skipped_locations: [] as string[] };

beforeEach(() => {
  jest.clearAllMocks();
  mockPost.mockResolvedValue({ data: { status: "registered" } });
  mockPatch.mockResolvedValue({ data: {} });
});

async function open(data: Record<string, unknown> = {}) {
  mockGet.mockResolvedValue({ data: { ...EVENT, ...data } });
  await render(<EventDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
}

test("Ablauf: je Standort Zeit, Ort und Plan - offen mit Abstimmung, abgesagter Plan durchgestrichen mit Grund", async () => {
  await open();
  const rodeln = within(screen.getByTestId("event-site-rodeln"));
  expect(rodeln.getByText("Rodeln")).toBeTruthy();
  expect(screen.getByTestId("event-site-rodeln-state")).toHaveTextContent("PLAN A · NOCH OFFEN");
  expect(screen.getByTestId("event-site-rodeln-time")).toHaveTextContent(/14:00 – 17:00/);
  expect(screen.getByTestId("event-site-rodeln-plan-plan-c-cancelled")).toHaveTextContent("abgesagt");
  expect(screen.getByTestId("event-site-rodeln-plan-plan-c-reason")).toHaveTextContent("zu wenig Schnee");
  // Offen: kein „gilt“ beim aktuellen Plan.
  expect(screen.queryByTestId("event-site-rodeln-plan-plan-a-current")).toBeNull();
  // Die Abstimmung steht beim Standort, mit Hinweis, wer abstimmt, und dem abgesagten Plan darunter.
  expect(screen.getByTestId("event-site-rodeln-poll-hint")).toHaveTextContent("Abstimmen können alle, die bei Rodeln dabei sind.");
  expect(rodeln.getByTestId("event-poll-p-rodeln")).toBeTruthy();
  expect(screen.getByTestId("event-poll-p-rodeln-cancelled")).toHaveTextContent("Plan C: Hang 3 – abgesagt: zu wenig Schnee");
  // Die übrigen Abstimmungen stehen wie bisher unten - die des Standorts nicht noch einmal.
  expect(within(screen.getByTestId("event-polls")).queryByTestId("event-poll-p-rodeln")).toBeNull();
  expect(within(screen.getByTestId("event-polls")).getByTestId("event-poll-p-musik")).toBeTruthy();
  // Ein fixer Standort hat kein Schild und keine Pläne.
  expect(screen.queryByTestId("event-site-party-state")).toBeNull();
  // Fakten: zwei Standorte, mit dem Ort, der gerade gilt.
  expect(screen.getByTestId("event-facts-where")).toHaveTextContent(/2 Standorte/);
  expect(screen.getByTestId("event-facts-where")).toHaveTextContent(/Rodeln: Hang 1/);
});

test("Ablauf: festgelegter Plan „gilt (abgestimmt)“, ein abgesagter Standort durchgestrichen mit Grund und nicht mehr in den Karten", async () => {
  const decided = { ...RODELN, decided: true, chosen_by: "poll", current_plan: "plan-b", place_name: "Hang 2", poll_id: null,
    plans: [plan("plan-a", 0), plan("plan-b", 1, { current: true, chosen: true, own_time: true, start_date: "2099-12-31T12:00:00Z", end_date: "2099-12-31T15:00:00Z" }), RODELN.plans[2]] };
  const party = { ...PARTY, cancelled: true, cancel_reason: "Heizung ausgefallen" };
  await open({ locations: [decided, party, { ...PARTY, key: "kino", name: "Kino", label: "Kino" }], polls: [] });
  expect(screen.getByTestId("event-site-rodeln-state")).toHaveTextContent("PLAN B GILT (ABGESTIMMT)");
  expect(screen.getByTestId("event-site-rodeln-plan-plan-b-current")).toHaveTextContent("gilt");
  expect(screen.getByTestId("event-site-rodeln-plan-plan-b-time")).toHaveTextContent(/13:00 – 16:00/);
  expect(screen.getByTestId("event-site-party-state")).toHaveTextContent("FÄLLT AUS");
  expect(screen.getByTestId("event-site-party-reason")).toHaveTextContent("Fällt aus: Heizung ausgefallen");
  expect(screen.queryByTestId("event-site-party-plan-plan-a")).toBeNull();
  // Die Karten zeigen nur die Standorte, die stattfinden; die Fakten zählen sie nicht mit.
  expect(within(screen.getByTestId("event-locations")).queryByText("Silvesterparty")).toBeNull();
  expect(screen.getByTestId("event-facts-where")).toHaveTextContent(/2 Standorte/);
  // Ein abgesagter Standort fällt aus der Auswahl - zwei bleiben.
  expect(screen.queryByTestId("event-register-sites-party")).toBeNull();
  expect(screen.getByTestId("event-register-sites-kino")).toBeTruthy();
});

test("„Alle Pläne abgesagt“: der Grund ohne Vorsilbe; ohne Grund nur „Fällt aus.“", async () => {
  await open({ polls: [], locations: [
    { ...RODELN, cancelled: true, cancel_reason: "Alle Pläne abgesagt: kein Schnee" },
    { ...PARTY, cancelled: true, cancel_reason: "" },
  ] });
  expect(screen.getByTestId("event-site-rodeln-reason")).toHaveTextContent("Fällt aus: kein Schnee");
  expect(screen.getByTestId("event-site-party-reason")).toHaveTextContent(/^Fällt aus\.$/);
  // Abgesagt: keine Pläne, keine Abstimmung beim Standort.
  expect(screen.queryByTestId("event-site-rodeln-plan-plan-a")).toBeNull();
  // Nichts findet statt: keine Auswahl.
  expect(screen.queryByTestId("event-register-sites")).toBeNull();
});

test("Ohne Pläne und Absagen bleibt alles wie bisher - kein Ablauf", async () => {
  await open({ locations: [{ ...PARTY, key: "a" }, { ...PARTY, key: "b", name: "Kino", label: "Kino" }], polls: [] });
  expect(screen.queryByTestId("event-sites")).toBeNull();
  expect(screen.getByTestId("event-locations")).toBeTruthy();
});

test("Anmeldung: „Wo bist du dabei?“ - abwählen schickt skipped_locations, der letzte Standort bleibt", async () => {
  await open();
  expect(screen.getByTestId("event-register-sites")).toHaveTextContent(/Wo bist du dabei\?/);
  await fireEvent.press(screen.getByTestId("event-register-sites-rodeln"));
  expect(screen.getByTestId("event-register-sites-rodeln").props.accessibilityState).toMatchObject({ checked: false });
  // Party ist jetzt der letzte - abwählen geht nicht.
  expect(screen.getByTestId("event-register-sites-party").props.accessibilityState).toMatchObject({ checked: true, disabled: true });
  await fireEvent.press(screen.getByTestId("event-register-sites-party"));
  expect(screen.getByTestId("event-register-sites-party").props.accessibilityState).toMatchObject({ checked: true });
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalled());
  expect(mockPost.mock.calls[0][1]).toMatchObject({ skipped_locations: ["rodeln"] });
});

test("Anmeldung zu allen Standorten schickt keine Liste mit", async () => {
  await open();
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalled());
  expect(mockPost.mock.calls[0][1]).not.toHaveProperty("skipped_locations");
});

test("Nur ein Standort, der stattfindet → keine Auswahl", async () => {
  await open({ locations: [RODELN], polls: [SITE_POLL] });
  expect(screen.queryByTestId("event-register-sites")).toBeNull();
  // Ein einzelner Standort mit Plänen: der Ablauf steht, die Fakten nennen den geltenden Plan.
  expect(screen.getByTestId("event-sites")).toBeTruthy();
  expect(screen.getByTestId("event-facts-where")).toHaveTextContent(/Hang 1/);
  expect(screen.getByTestId("event-facts-where")).toHaveTextContent(/Plan A – noch offen/);
});

test("angemeldet „nur zur Party“: Hinweis im Ablauf, „Nur zu: …“ und „Anmeldung ändern“ schickt die neue Auswahl", async () => {
  await open({ own_registration: { ...OWN, skipped_locations: ["rodeln"] } });
  expect(screen.getByTestId("event-own-sites")).toHaveTextContent("Nur zu: Silvesterparty");
  expect(screen.getByTestId("event-site-rodeln-skipped")).toHaveTextContent("Laut deiner Anmeldung kommst du nicht zu diesem Standort.");
  await fireEvent.press(screen.getByTestId("event-edit-link"));
  expect(screen.getByTestId("event-edit-sites-rodeln").props.accessibilityState).toMatchObject({ checked: false });
  await fireEvent.press(screen.getByTestId("event-edit-sites-rodeln"));
  await fireEvent.press(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/events/e1/registrations/me", { skipped_locations: [] }));
});

test("„Anmeldung ändern“ ohne Änderung der Standorte schickt keine Liste", async () => {
  await open({ own_registration: { ...OWN, skipped_locations: ["rodeln"] } });
  await fireEvent.press(screen.getByTestId("event-edit-link"));
  await fireEvent.changeText(screen.getByTestId("event-edit-note"), "komme später");
  await fireEvent.press(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("/events/e1/registrations/me", { note: "komme später" }));
});

test("Abstimmung beim Standort: wer ihn abgewählt hat, liest den Grund des Servers statt der Knöpfe", async () => {
  const skippedPoll = { ...SITE_POLL, can_vote: false, rights: [], reason: "location_skipped",
    reason_text: "Zu diesem Standort kommst du laut deiner Anmeldung nicht – über seine Pläne stimmen nur die ab, die dort dabei sind." };
  await open({ own_registration: { ...OWN, skipped_locations: ["rodeln"] }, polls: [skippedPoll] });
  expect(screen.getByTestId("event-poll-p-rodeln-reason")).toHaveTextContent(/Zu diesem Standort kommst du laut deiner Anmeldung nicht/);
  expect(screen.queryByTestId("event-poll-p-rodeln-submit")).toBeNull();
  // Keine anderen Abstimmungen: die Karte „Abstimmungen“ fällt weg.
  expect(screen.queryByTestId("event-polls")).toBeNull();
});

test("Abgesagtes Event: kein Ablauf", async () => {
  await open({ status: "cancelled", cancel_reason: "Sturm" });
  expect(screen.queryByTestId("event-sites")).toBeNull();
});

/** Ziehen zum Aktualisieren: das `onRefresh` der RefreshControl im Baum auslösen. */
async function pullToRefresh() {
  type HostNode = { props: Record<string, unknown>; children: Array<HostNode | string> };
  const find = (node: HostNode | string): HostNode | null => {
    if (typeof node === "string") return null;
    if (typeof node.props?.onRefresh === "function") return node;
    // Die Attrappe des ScrollView (jest-expo) trägt die RefreshControl als Eigenschaft statt als Kind.
    const control = node.props?.refreshControl as { props?: Record<string, unknown> } | undefined;
    if (typeof control?.props?.onRefresh === "function") return { props: control.props, children: [] };
    for (const child of node.children || []) {
      const hit = find(child);
      if (hit) return hit;
    }
    return null;
  };
  const control = find(screen.root as unknown as HostNode);
  if (!control) throw new Error("keine RefreshControl");
  await act(async () => { await (control.props.onRefresh as () => Promise<void>)(); });
}

// Review #2636: der Satz über der Abstimmung nur, wenn sie nichts weiter verlangt; die Pläne als ein Satz vorgelesen;
// eine Auswahl, die nach einer Absage nicht mehr passt, geht nicht mit.
test("Begleitpersonen stimmen mit: kein Satz über der Abstimmung - der Grund des Servers sagt, wer nicht darf", async () => {
  await open({ polls: [{ ...SITE_POLL, voters: "with_companions" }] });
  expect(within(screen.getByTestId("event-site-rodeln")).getByTestId("event-poll-p-rodeln")).toBeTruthy();
  expect(screen.queryByTestId("event-site-rodeln-poll-hint")).toBeNull();
});

test("Pläne werden als ein Satz vorgelesen: Buchstabe, Ort, Zustand", async () => {
  const decided = { ...RODELN, decided: true, current_plan: "plan-b", poll_id: null,
    plans: [plan("plan-a", 0), plan("plan-b", 1, { current: true }), RODELN.plans[2]] };
  await open({ locations: [decided, PARTY], polls: [] });
  expect(screen.getByTestId("event-site-rodeln-plan-plan-b").props).toMatchObject({ accessible: true, accessibilityLabel: "Plan B, Hang 2, gilt" });
  expect(screen.getByTestId("event-site-rodeln-plan-plan-c").props.accessibilityLabel).toBe("Plan C, Hang 3, abgesagt: zu wenig Schnee");
  expect(screen.getByTestId("event-site-rodeln-plan-plan-a").props.accessibilityLabel).toBe("Plan A, Hang 1");
  expect(screen.getByTestId("event-site-rodeln-plan-plan-b").props.accessibilityState).toBeUndefined();
});

test("Standort abgewählt, danach wird der andere abgesagt: die Anmeldung schickt keine Auswahl mehr", async () => {
  await open();
  await fireEvent.press(screen.getByTestId("event-register-sites-rodeln"));
  // Die Seite lädt neu (Ziehen zum Aktualisieren): die Party ist inzwischen abgesagt - nur Rodeln findet statt.
  mockGet.mockResolvedValue({ data: { ...EVENT, locations: [RODELN, { ...PARTY, cancelled: true, cancel_reason: "Heizung" }], polls: [] } });
  await pullToRefresh();
  await waitFor(() => expect(screen.getByTestId("event-site-party-reason")).toBeTruthy());
  expect(screen.queryByTestId("event-register-sites")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalled());
  expect(mockPost.mock.calls[0][1]).not.toHaveProperty("skipped_locations");
});

test("abgewählt ist ein Standort, der inzwischen abgesagt wurde: nur die übrigen gehen mit", async () => {
  const kino = { ...PARTY, key: "kino", name: "Kino", label: "Kino" };
  await open({ locations: [RODELN, PARTY, kino], polls: [] });
  await fireEvent.press(screen.getByTestId("event-register-sites-party"));
  await fireEvent.press(screen.getByTestId("event-register-sites-kino"));
  mockGet.mockResolvedValue({ data: { ...EVENT, locations: [RODELN, PARTY, { ...kino, cancelled: true }], polls: [] } });
  await pullToRefresh();
  await waitFor(() => expect(screen.queryByTestId("event-register-sites-kino")).toBeNull());
  await fireEvent.press(screen.getByTestId("event-register-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalled());
  expect(mockPost.mock.calls[0][1]).toMatchObject({ skipped_locations: ["party"] });
});
import React from "react";
import { fireEvent, render, screen, within } from "@testing-library/react-native";
import { EventDutyScreen } from "./EventDutyScreen";

// „Änderung wünschen“ in „Mein Dienst“ (#2635 Stufe 3, wie EventDutyPage und DutyRequestSheet im Web): an jeder eigenen Karte,
// solange der Dienst nicht vorbei ist; Wunsch mit Grund, andere Zeit, Tausch; Stand, Antwort und „Zurückziehen“; Tausch-Anfragen
// zusagen oder ablehnen. Der Server antwortet mit „Mein Dienst“ neu. Termine relativ zu jetzt, Namen erfunden.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args) },
  errorMessage: (error: { response?: { data?: { detail?: string } } }, fallback: string) => error?.response?.data?.detail || fallback,
}));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-anna", username: "anna" } }) }));
jest.mock("../../live", () => ({ isGuestUser: () => false }));
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: jest.fn(), openTab: jest.fn() }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const navigation = { navigate: jest.fn() } as never;
const route = { key: "d", name: "EventDuty", params: { id: "winterfest" } } as never;

const HOUR = 3600_000;
const at = (hours: number) => new Date(Date.now() + hours * HOUR).toISOString();
const DAY_A = at(48).slice(0, 10);
const DAY_B = at(72).slice(0, 10);

function view(extra: Record<string, unknown> = {}) {
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", cancelled: false, url: null, days: [
      { date: DAY_A, kind: "event", start_at: at(40), end_at: at(52) },
      { date: DAY_B, kind: "event", start_at: at(64), end_at: at(76) },
    ] },
    published_at: at(-48),
    mine: [
      { id: "s-1", kind: "duty", area_id: "a-1", event_day: DAY_A, start_at: at(48), end_at: at(52), start: "12:00", end: "16:00", minutes: 240 },
      { id: "p-1", kind: "break", area_id: "a-1", event_day: DAY_A, start_at: at(50), end_at: at(50.5), start: "14:00", end: "14:30", minutes: 30 },
      // Schon vorbei: dazu geht kein Wunsch mehr.
      { id: "s-0", kind: "duty", area_id: "a-1", event_day: DAY_A, start_at: at(-5), end_at: at(-1), start: "08:00", end: "12:00", minutes: 240 },
    ],
    areas: [
      { id: "a-1", name: "Einlass", color: "#4FD1C5", tasks: [], mine: true },
      { id: "a-2", name: "Bar", color: "#B794F4", tasks: [], mine: false },
    ],
    plan: [{ date: DAY_A, areas: [
      { area_id: "a-1", blocks: [{ id: "s-1", kind: "duty", start_at: at(48), end_at: at(52), name: "Anna Helferin", me: true }] },
      { area_id: "a-2", blocks: [{ id: "s-2", kind: "duty", start_at: at(49), end_at: at(53), name: "Ben Helfer", me: false }] },
    ] }],
    requests: [],
    incoming: [],
    ...extra,
  };
}

beforeEach(() => {
  jest.clearAllMocks();
});

test("Kann nicht: ohne Grund sagt das Blatt, was fehlt - mit Grund geht der Wunsch hinaus und steht an der Karte", async () => {
  mockGet.mockResolvedValue({ data: view() });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  await screen.findByTestId("event-duty-block-s-1");
  expect(screen.queryByTestId("event-duty-ask-s-0")).toBeNull();

  await fireEvent.press(screen.getByTestId("event-duty-ask-s-1"));
  expect(screen.getByTestId("duty-request-sheet")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("duty-request-kind-cannot"));
  await fireEvent.press(screen.getByTestId("duty-request-submit"));
  expect(screen.getByTestId("duty-request-problem")).toHaveTextContent("Bitte schreib kurz dazu, worum es geht.");
  expect(mockPost).not.toHaveBeenCalled();

  mockPost.mockResolvedValue({ data: view({ requests: [
    { id: "r-1", shift_id: "s-1", kind: "cannot", kind_label: "Kann nicht", status: "open", status_label: "Bei der Leitung", open: true, wish_text: "" },
  ] }) });
  await fireEvent.changeText(screen.getByTestId("duty-request-reason"), "  Ich bin krank.  ");
  await fireEvent.press(screen.getByTestId("duty-request-submit"));
  expect(mockPost).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche", { shift_id: "s-1", kind: "cannot", reason: "Ich bin krank." });
  expect(screen.queryByTestId("duty-request-sheet")).toBeNull();
  expect(screen.getByTestId("event-duty-note")).toHaveTextContent("Wunsch abgegeben – die Leitung meldet sich.");
  const card = screen.getByTestId("event-duty-block-s-1");
  expect(within(card).getByTestId("event-duty-request-r-1")).toHaveTextContent(/Bei der Leitung/);
  // Ein offener Wunsch je Dienst: kein zweites „Änderung wünschen“, dafür „Zurückziehen“.
  expect(within(card).queryByTestId("event-duty-ask-s-1")).toBeNull();

  mockPost.mockResolvedValue({ data: view({ requests: [
    { id: "r-1", shift_id: "s-1", kind: "cannot", kind_label: "Kann nicht", status: "withdrawn", status_label: "Zurückgezogen", open: false },
  ] }) });
  await fireEvent.press(within(card).getByTestId("event-duty-withdraw-r-1"));
  expect(mockPost).toHaveBeenLastCalledWith("/events/winterfest/dienst/wuensche/r-1/zurueckziehen", {});
  expect(screen.getByTestId("event-duty-ask-s-1")).toBeTruthy();
});

test("Andere Zeit an einem anderen Tag - und der Fehlersatz des Servers steht unten im Blatt", async () => {
  mockGet.mockResolvedValue({ data: view() });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("event-duty-ask-s-1"));
  // „Andere Zeit“ ist vorgewählt, Beginn und Ende des Dienstes stehen schon drin.
  expect(screen.getByTestId("duty-request-start").props.value).toBe("12:00");
  await fireEvent.changeText(screen.getByTestId("duty-request-start"), "9");
  await fireEvent.press(screen.getByTestId("duty-request-submit"));
  expect(screen.getByTestId("duty-request-problem")).toHaveTextContent("Der Beginn fehlt oder ist keine Uhrzeit (HH:MM).");

  mockPost.mockRejectedValueOnce({ response: { data: { detail: "Diesen Tag gibt es im Event nicht." } } });
  await fireEvent.press(screen.getByTestId(`duty-request-day-${DAY_B}`));
  await fireEvent.changeText(screen.getByTestId("duty-request-start"), "13:00");
  await fireEvent.press(screen.getByTestId("duty-request-submit"));
  expect(mockPost).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche",
    { shift_id: "s-1", kind: "time", reason: null, event_day: DAY_B, start: "13:00", end: "16:00" });
  expect(screen.getByTestId("duty-request-problem")).toHaveTextContent("Diesen Tag gibt es im Event nicht.");
  expect(screen.getByTestId("duty-request-sheet")).toBeTruthy();
});

test("Zu einer Pause nur andere Zeit und Sonstiges; Tausch nur gegen fremde Dienste", async () => {
  mockGet.mockResolvedValue({ data: view() });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  await fireEvent.press(await screen.findByTestId("event-duty-ask-p-1"));
  expect(screen.getByTestId("duty-request-kind-time")).toBeTruthy();
  expect(screen.getByTestId("duty-request-kind-other")).toBeTruthy();
  expect(screen.queryByTestId("duty-request-kind-swap")).toBeNull();
  expect(screen.queryByTestId("duty-request-kind-cannot")).toBeNull();
  await fireEvent.press(screen.getByTestId("duty-request-close"));

  await fireEvent.press(screen.getByTestId("event-duty-ask-s-1"));
  await fireEvent.press(screen.getByTestId("duty-request-kind-swap"));
  expect(screen.queryByTestId("duty-request-swap-s-1")).toBeNull();
  await fireEvent.press(screen.getByTestId("duty-request-submit"));
  expect(screen.getByTestId("duty-request-problem")).toHaveTextContent("Bitte einen Dienst zum Tauschen wählen.");
  mockPost.mockResolvedValue({ data: view() });
  await fireEvent.press(screen.getByTestId("duty-request-swap-s-2"));
  await fireEvent.press(screen.getByTestId("duty-request-submit"));
  expect(mockPost).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche", { shift_id: "s-1", kind: "swap", reason: null, swap_shift_id: "s-2" });
  expect(screen.getByTestId("event-duty-note")).toHaveTextContent("Anfrage verschickt – jetzt sagt die andere Person zu oder ab.");
});

test("Tausch-Anfrage an mich: zusagen geht an die Leitung; abgesagtes Event ohne Wünsche", async () => {
  mockGet.mockResolvedValue({ data: view({ incoming: [
    { id: "r-9", from_name: "Ben Helfer", take_line: "Sa 13–17 Uhr Bar", give_line: "Sa 12–16 Uhr Einlass" },
  ] }) });
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  const row = await screen.findByTestId("event-duty-incoming-r-9");
  expect(row).toHaveTextContent(/Ben Helfer fragt nach einem Tausch/);
  expect(row).toHaveTextContent(/Sa 13–17 Uhr Bar/);
  mockPost.mockResolvedValue({ data: view() });
  await fireEvent.press(within(row).getByTestId("event-duty-incoming-yes-r-9"));
  expect(mockPost).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche/r-9/antwort", { accept: true });
  expect(screen.queryByTestId("event-duty-incoming")).toBeNull();
  expect(screen.getByTestId("event-duty-note")).toHaveTextContent("Zugesagt – jetzt entscheidet die Leitung.");

  mockGet.mockResolvedValue({ data: { ...view(), event: { ...view().event, cancelled: true } } });
  await screen.unmount();
  await render(<EventDutyScreen navigation={navigation} route={route} />);
  await screen.findByTestId("event-duty-cancelled");
  expect(screen.queryByTestId("event-duty-ask-s-1")).toBeNull();
});

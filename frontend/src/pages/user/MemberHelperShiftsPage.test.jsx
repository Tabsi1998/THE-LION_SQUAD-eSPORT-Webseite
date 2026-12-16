import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// Helferdienste (#331): Schichten mit Plätzen und eigenem Stand; „Ich helfe“ nach Rückfrage, Rücknahme nur
// unbestätigt; ohne Weg zur Akte der Grund.

const apiMock = { get: vi.fn(), put: vi.fn(), delete: vi.fn() };
let confirmAnswer = true;
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => (typeof detail === "string" ? detail : "") }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
const confirmCalls = [];
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async (options) => { confirmCalls.push(options); return confirmAnswer; } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
// Helfer-Aufruf (#1197): den Knopf sieht nur der Vorstand (Bereich „Verein“) - wie jeder Adminbereich nur mit
// bestätigter Zwei-Faktor-Anmeldung (#1479).
const authState = { areas: [], secondFactor: true };
vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u-1", areas: authState.areas, mfa_enabled: authState.secondFactor, auth_mfa_verified: authState.secondFactor },
    can: (area) => authState.areas.includes(area),
  }),
}));

const { default: MemberHelperShiftsPage, shiftWhen } = await import("./MemberHelperShiftsPage");

const EVENT = {
  id: 5, label: "Sommerfest 2026", day: "2026-10-10", end_day: "", timezone: "Europe/Vienna", place: "Vereinsheim", status: "planned", status_label: "geplant",
  visibility: "members", visibility_label: "nur für Mitglieder", registration: { kind: "dolibarr", external_ref: "", text: "Anmeldung beim Verein" },
  shifts: [
    { id: 51, label: "Aufbau", day: "2026-10-10", start: "14:00", end: "16:00", capacity: 2, taken: 0, free: 2, full: false, mine: "", mine_label: "", can_request: true, can_withdraw: false },
    { id: 52, label: "Bar", day: "2026-10-10", start: "15:00", end: "20:00", capacity: 1, taken: 1, free: 0, full: true, mine: "", mine_label: "", can_request: false, can_withdraw: false },
    { id: 53, label: "Abbau", day: "2026-10-10", start: "21:00", end: "23:00", capacity: 3, taken: 1, free: 2, full: false, mine: "requested", mine_label: "angefragt – der Vorstand bestätigt", can_request: false, can_withdraw: true },
  ],
  upcoming: true, mine: [], open_places: 4,
};
const VIEW = { available: true, reason: null, text: "", events: [EVENT], my_count: 1, open_places: 4 };

beforeEach(() => {
  vi.clearAllMocks();
  confirmAnswer = true;
  apiMock.get.mockResolvedValue({ data: VIEW });
  apiMock.put.mockResolvedValue({ data: EVENT });
  apiMock.delete.mockResolvedValue({ data: EVENT });
});

test("Schichten mit Plätzen und Stand; „Ich helfe“ nach Rückfrage, Rücknahme direkt", async () => {
  const user = userEvent.setup();
  render(<MemoryRouter><MemberHelperShiftsPage /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("helper-event-5")).toBeInTheDocument());
  expect(shiftWhen(EVENT.shifts[0])).toBe("Sa 10. Oktober · 14:00–16:00 Uhr");
  expect(screen.getByTestId("helper-event-5-registration")).toHaveTextContent("Anmeldung beim Verein");
  expect(screen.getByTestId("helper-event-5-open")).toHaveTextContent("4 freie Plätze");
  expect(screen.getByTestId("helper-shifts-mine")).toHaveTextContent("einem Dienst");
  expect(screen.getByTestId("shift-52-places")).toHaveTextContent("1/1 · voll");
  expect(screen.queryByTestId("shift-52-request")).toBeNull();
  expect(screen.getByTestId("shift-53-mine")).toHaveTextContent("angefragt");

  confirmAnswer = false;
  await user.click(screen.getByTestId("shift-51-request"));
  expect(apiMock.put).not.toHaveBeenCalled();
  confirmAnswer = true;
  await user.click(screen.getByTestId("shift-51-request"));
  expect(apiMock.put).toHaveBeenCalledWith("/membership/me/events/5/shifts/51");

  await user.click(screen.getByTestId("shift-53-withdraw"));
  expect(apiMock.delete).toHaveBeenCalledWith("/membership/me/events/5/shifts/53");
});

test("ohne Weg zur Akte steht der Grund", async () => {
  apiMock.get.mockResolvedValue({ data: { available: false, reason: "not_bound", text: "Dafür muss dein Konto verbunden sein.", events: [] } });
  render(<MemoryRouter><MemberHelperShiftsPage /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("helper-shifts-unavailable")).toHaveTextContent("verbunden sein"));
  expect(screen.getByText("Zur Mitgliedschaft")).toHaveAttribute("href", "/einstellungen/mitgliedschaft");
});

test("Helfer-Aufruf (#1197): der Vorstand sendet mit einem Knopf, einmal am Tag; die Meldung hebt die Veranstaltung hervor", async () => {
  const user = userEvent.setup();
  authState.areas = ["club"];
  const CALLS = { available: true, events: [{ id: 5, label: "Sommerfest 2026", open_shifts: [{ id: 51 }], open_places: 4, text: "Es fehlen noch 4 Helfer: Sa 14–16 Uhr Aufbau, Sa 21–23 Uhr Abbau.", called_today: false, can_call: true, last_call_at: null }] };
  apiMock.get.mockImplementation(async (url) => (url === "/membership/helper-calls" ? { data: structuredClone(CALLS) } : { data: VIEW }));
  apiMock.post = vi.fn().mockResolvedValue({ data: { ok: true, recipients: 12 } });
  render(<MemoryRouter initialEntries={["/members/helfen?event=5"]}><MemberHelperShiftsPage /></MemoryRouter>);
  expect(await screen.findByTestId("helper-call-panel")).toBeInTheDocument();
  expect(screen.getByTestId("helper-call-text-5")).toHaveTextContent("Es fehlen noch 4 Helfer");
  expect(screen.getByTestId("helper-event-5")).toHaveAttribute("data-highlight", "true");
  confirmAnswer = false;
  await user.click(screen.getByTestId("helper-call-send-5"));
  expect(apiMock.post).not.toHaveBeenCalled();
  confirmAnswer = true;
  CALLS.events[0] = { ...CALLS.events[0], called_today: true, can_call: false };
  await user.click(screen.getByTestId("helper-call-send-5"));
  expect(apiMock.post).toHaveBeenCalledWith("/membership/helper-calls/5");
  await waitFor(() => expect(screen.getByTestId("helper-call-send-5")).toBeDisabled());
  expect(screen.getByTestId("helper-call-send-5")).toHaveTextContent("Heute gesendet");
  authState.areas = [];
});

test("Vorstand ohne bestätigte Zwei-Faktor-Anmeldung: kein Aufruf-Knopf, keine Abfrage (#1479)", async () => {
  authState.areas = ["club"];
  authState.secondFactor = false;
  render(<MemoryRouter><MemberHelperShiftsPage /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("helper-event-5")).toBeInTheDocument());
  expect(screen.queryByTestId("helper-call-panel")).toBeNull();
  expect(apiMock.get).not.toHaveBeenCalledWith("/membership/helper-calls");
  authState.areas = [];
  authState.secondFactor = true;
});

test("Mitglieder ohne Vorstandsposten sehen keinen Aufruf-Knopf", async () => {
  authState.areas = [];
  render(<MemoryRouter><MemberHelperShiftsPage /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("helper-event-5")).toBeInTheDocument());
  expect(screen.queryByTestId("helper-call-panel")).toBeNull();
  expect(apiMock.get).not.toHaveBeenCalledWith("/membership/helper-calls");
});

test("In den Kalender (#1272): Knopf an der eigenen Schicht, nach „Ich helfe“ einmal die Frage", async () => {
  window.localStorage.removeItem("tls-calendar-asked");
  const requested = { ...EVENT, shifts: EVENT.shifts.map((shift) => (shift.id === 51 ? { ...shift, mine: "requested", mine_label: "angefragt", can_request: false, can_withdraw: true } : shift)) };
  apiMock.get.mockResolvedValueOnce({ data: VIEW }).mockResolvedValue({ data: { ...VIEW, events: [requested] } });
  const user = userEvent.setup();
  render(<MemoryRouter><MemberHelperShiftsPage /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("shift-53-calendar-button")).toBeInTheDocument());
  expect(screen.queryByTestId("shift-51-calendar-button")).toBeNull();
  expect(screen.queryByTestId("shift-52-calendar-button")).toBeNull();
  await user.click(screen.getByTestId("shift-53-calendar-button"));
  expect(screen.getByTestId("shift-53-calendar-ics")).toHaveAttribute("href", "/api/calendar/shifts/5/53.ics");

  await user.click(screen.getByTestId("shift-51-request"));
  await waitFor(() => expect(screen.getByTestId("shift-51-calendar-ask")).toHaveTextContent("Im Kalender eintragen?"));
  await user.click(screen.getByTestId("shift-51-calendar-ask-no"));
  expect(screen.queryByTestId("shift-51-calendar-ask")).toBeNull();
  expect(screen.getByTestId("shift-51-calendar-button")).toBeInTheDocument();
});

test("Helfer-Aufruf aus dem Dienstplan (#2635): Etikett „Dienstplan“, die Rückfrage nennt alle Konten und die Leitung", async () => {
  const user = userEvent.setup();
  authState.areas = ["club"];
  confirmCalls.length = 0;
  const CALLS = { available: true, events: [{ id: "ev-plan", source: "plan", url: "/events/fruehlingsfest", label: "Frühlingsfest", open_shifts: [{ id: "a:1" }],
    open_places: 2, text: "Es fehlen noch 2 Helfer: Sa 10–14 Uhr Einlass, Sa 12–13 Uhr Kassa.", called_today: false, can_call: true,
    last_call_at: null }] };
  apiMock.get.mockImplementation(async (url) => (url === "/membership/helper-calls" ? { data: structuredClone(CALLS) } : { data: VIEW }));
  apiMock.post = vi.fn().mockResolvedValue({ data: { ok: true, recipients: 40 } });
  render(<MemoryRouter><MemberHelperShiftsPage /></MemoryRouter>);
  expect(await screen.findByTestId("helper-call-plan-ev-plan")).toHaveTextContent("Dienstplan");
  expect(screen.getByTestId("helper-call-text-ev-plan")).toHaveTextContent("Es fehlen noch 2 Helfer: Sa 10–14 Uhr Einlass");
  await user.click(screen.getByTestId("helper-call-send-ev-plan"));
  expect(confirmCalls[0].description).toMatch(/^Alle Konten, die das Event sehen, bekommen/);
  expect(confirmCalls[0].description).toContain("meldet sich bei der Leitung");
  expect(apiMock.post).toHaveBeenCalledWith("/membership/helper-calls/ev-plan");
  authState.areas = [];
});

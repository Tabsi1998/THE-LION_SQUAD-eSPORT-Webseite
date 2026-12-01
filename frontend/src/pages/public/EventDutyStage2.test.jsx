import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// „Mein Dienst“ (#2635, Stufe 2): je Dienst „In den Kalender“ (Datei vom Server) und „Änderung wünschen“ - Arten passend zum Block,
// Grund mit Zählung, Fehler des Servers im Blatt; der Stand des Wunsches mit Antwort und „Zurückziehen“; Tausch-Anfragen ganz oben
// zum Zusagen oder Ablehnen. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (url) => url, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: EventDutyPage, dutyCalendarItem } = await import("./EventDutyPage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z" };
const BASE = {
  event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", cancelled: false, url: null, days: [DAY] },
  published_at: "2026-11-27T18:00:00Z",
  first_seen: false,
  mine: [
    { id: "s-1", kind: "duty", area_id: "a-1", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", start: "12:00", end: "16:00", minutes: 240 },
    { id: "p-1", kind: "break", area_id: "a-1", event_day: DAY.date, start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T13:30:00Z", start: "14:00", end: "14:30", minutes: 30 },
  ],
  areas: [
    { id: "a-1", name: "Einlass", color: "#4FD1C5", description: "", tasks: [], place: "Haupteingang", location: null, contact_name: null, contact_phone: null, mine: true, wishable: true },
    { id: "a-2", name: "Bar", color: "#B794F4", description: "", tasks: [], place: "", location: null, contact_name: null, contact_phone: null, mine: false, wishable: true },
  ],
  plan: [{ date: DAY.date, areas: [
    { area_id: "a-1", blocks: [{ id: "s-1", kind: "duty", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", name: "Anna Helferin", me: true }] },
    { area_id: "a-2", blocks: [{ id: "s-2", kind: "duty", start_at: "2026-12-12T15:00:00Z", end_at: "2026-12-12T19:00:00Z", name: "Ben Theke", me: false }] },
  ] }],
  requests: [],
  incoming: [],
};

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/events/winterfest/dienst"]}>
      <Routes><Route path="/events/:slug/dienst" element={<EventDutyPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => { apiMock.get.mockReset(); apiMock.post.mockReset(); });

test("je Dienst die Kalender-Datei vom Server - ohne fremde Namen, Pausen ohne eigenen Termin", async () => {
  apiMock.get.mockResolvedValue({ data: BASE });
  renderPage();
  const actions = await screen.findByTestId("event-duty-actions-s-1");
  fireEvent.click(within(actions).getByTestId("event-duty-calendar-s-1-button"));
  expect(within(actions).getByTestId("event-duty-calendar-s-1-ics")).toHaveAttribute("href", "/api/calendar/duty/s-1.ics");
  expect(screen.queryByTestId("event-duty-calendar-p-1")).toBeNull();
  const item = dutyCalendarItem(BASE.mine[0], BASE.areas[0], BASE.event);
  expect(item).toMatchObject({ title: "Dienst: Einlass · Winterfest", location: "Haupteingang", start: BASE.mine[0].start_at });
  expect(JSON.stringify(item)).not.toContain("Ben");
});

test("Änderung wünschen: andere Zeit mit Vorschau, Grund, Fehler des Servers bleibt im Blatt", async () => {
  apiMock.get.mockResolvedValue({ data: BASE });
  apiMock.post.mockRejectedValueOnce({ response: { status: 409, data: { detail: "Zu diesem Dienst hast du schon einen offenen Wunsch." } } });
  renderPage();
  fireEvent.click(await screen.findByTestId("event-duty-ask-s-1"));
  const sheet = screen.getByTestId("duty-request-sheet");
  expect(within(sheet).getByTestId("duty-request-block")).toHaveTextContent("Sa 12. Dezember · 12:00–16:00 · Einlass");
  expect(within(sheet).getAllByRole("radio")).toHaveLength(5);
  fireEvent.change(within(sheet).getByTestId("duty-request-start"), { target: { value: "13:00" } });
  fireEvent.change(within(sheet).getByTestId("duty-request-end"), { target: { value: "17:00" } });
  expect(within(sheet).getByTestId("duty-request-preview")).toHaveTextContent("13:00–17:00 · 4 Std.");
  fireEvent.change(within(sheet).getByTestId("duty-request-reason"), { target: { value: "Ich kann erst ab 13 Uhr." } });
  expect(within(sheet).getByText(/Noch 476 von 500 Zeichen/)).toBeInTheDocument();
  fireEvent.click(within(sheet).getByTestId("duty-request-submit"));
  expect(await within(sheet).findByTestId("duty-request-problem")).toHaveTextContent("schon einen offenen Wunsch");
  expect(apiMock.post).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche", {
    shift_id: "s-1", kind: "time", reason: "Ich kann erst ab 13 Uhr.", event_day: DAY.date, start: "13:00", end: "17:00" });
});

test("„kann nicht“ verlangt einen Grund; Tausch wählt einen Dienst einer anderen Person", async () => {
  apiMock.get.mockResolvedValue({ data: BASE });
  apiMock.post.mockResolvedValue({ data: BASE });
  renderPage();
  fireEvent.click(await screen.findByTestId("event-duty-ask-s-1"));
  const sheet = screen.getByTestId("duty-request-sheet");
  fireEvent.click(within(within(sheet).getByTestId("duty-request-kind-cannot")).getByRole("radio"));
  fireEvent.click(within(sheet).getByTestId("duty-request-submit"));
  expect(await within(sheet).findByTestId("duty-request-problem")).toHaveTextContent("worum es geht");
  fireEvent.click(within(within(sheet).getByTestId("duty-request-kind-swap")).getByRole("radio"));
  const select = within(sheet).getByTestId("duty-request-swap");
  expect(within(select).getAllByRole("option").map((option) => option.textContent)).toEqual(["Bitte wählen", "Ben Theke · Sa 12. Dezember · 16:00–20:00 · Bar"]);
  fireEvent.change(select, { target: { value: "s-2" } });
  fireEvent.click(within(sheet).getByTestId("duty-request-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche", { shift_id: "s-1", kind: "swap", reason: null, swap_shift_id: "s-2" }));
  await waitFor(() => expect(screen.queryByTestId("duty-request-sheet")).toBeNull());
});

test("zur Pause nur andere Zeit oder Sonstiges", async () => {
  apiMock.get.mockResolvedValue({ data: BASE });
  renderPage();
  fireEvent.click(await screen.findByTestId("event-duty-ask-p-1"));
  expect(within(screen.getByTestId("duty-request-sheet")).getAllByRole("radio")).toHaveLength(2);
});

test("der Stand des Wunsches mit Antwort; offen mit „Zurückziehen“ und ohne zweiten Wunsch", async () => {
  const requests = [{ id: "q-1", shift_id: "s-1", kind: "time", kind_label: "Andere Zeit", status: "open", status_label: "Bei der Leitung", open: true,
    wish_text: "Wunschzeit: Sa 12. Dezember · 13:00–17:00", reason: "", answer: "", partner_name: null, applied: false, in_plan: false }];
  apiMock.get.mockResolvedValue({ data: { ...BASE, requests } });
  apiMock.post.mockResolvedValue({ data: { ...BASE, requests: [{ ...requests[0], status: "withdrawn", status_label: "Zurückgezogen", open: false }] } });
  renderPage();
  const state = await screen.findByTestId("event-duty-request-q-1");
  expect(state).toHaveTextContent("Wunsch: Bei der Leitung");
  expect(state).toHaveTextContent("Wunschzeit: Sa 12. Dezember · 13:00–17:00");
  expect(screen.queryByTestId("event-duty-ask-s-1")).toBeNull();
  fireEvent.click(within(state).getByTestId("event-duty-withdraw-q-1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche/q-1/zurueckziehen", {}));
  expect(await screen.findByTestId("event-duty-ask-s-1")).toBeInTheDocument();
});

test("abgelehnt mit Antwort der Leitung", async () => {
  apiMock.get.mockResolvedValue({ data: { ...BASE, requests: [{ id: "q-2", shift_id: "s-1", kind: "cannot", kind_label: "Kann nicht", status: "rejected",
    status_label: "Abgelehnt", open: false, wish_text: "Kann diesen Dienst nicht übernehmen.", reason: "Krank", answer: "Bitte such eine Vertretung.", applied: false }] } });
  renderPage();
  expect(await screen.findByTestId("event-duty-request-answer-q-2")).toHaveTextContent("Antwort der Leitung: Bitte such eine Vertretung.");
});

test("Tausch-Anfrage ganz oben: zusagen", async () => {
  const incoming = [{ id: "q-3", from_name: "Ben Theke", take_line: "Sa 12. Dezember · 16:00–20:00 · Bar", give_line: "Sa 12. Dezember · 12:00–16:00 · Einlass", swap_shift_id: "s-1" }];
  apiMock.get.mockResolvedValue({ data: { ...BASE, incoming } });
  apiMock.post.mockResolvedValue({ data: BASE });
  renderPage();
  const card = await screen.findByTestId("event-duty-incoming-q-3");
  expect(card).toHaveTextContent("Ben Theke fragt nach einem Tausch");
  expect(card).toHaveTextContent("Du übernimmstSa 12. Dezember · 16:00–20:00 · Bar");
  fireEvent.click(within(card).getByTestId("event-duty-incoming-yes-q-3"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/winterfest/dienst/wuensche/q-3/antwort", { accept: true }));
  await waitFor(() => expect(screen.queryByTestId("event-duty-incoming")).toBeNull());
});

test("abgesagt: weder Kalender noch Wunsch", async () => {
  apiMock.get.mockResolvedValue({ data: { ...BASE, event: { ...BASE.event, status: "cancelled", cancelled: true } } });
  renderPage();
  await screen.findByTestId("event-duty-block-s-1");
  expect(screen.queryByTestId("event-duty-actions-s-1")).toBeNull();
});

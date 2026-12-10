import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Dienstplan (#2635, Stufe 4, Teil 1) an der Seite der Leitung: Reiter „Geleistet“ mit der Zahl offener Dienste, geleistet bzw. nicht
// erschienen erfassen (ohne Stand - kein Umplanen), alle offenen auf einmal, Zeit ändern, zurücksetzen; vor dem Veröffentlichen ein
// Hinweis. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ can: (area) => area === "club" }) }));
const confirmCalls = [];
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async (options) => { confirmCalls.push(options); return true; } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn(), warning: vi.fn() } }));

const { default: AdminDutyRosterPage } = await import("./AdminDutyRosterPage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z", door_at: null, title: "", kind: "event" };
const DUTY = { area_id: "a-1", kind: "duty", event_day: DAY.date, state: "published", hints: [], can_mark: true, done_state: null, done_minutes: null };

function viewWith(overrides = {}) {
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", days: [DAY], locations: [], parent_event: null },
    roster: { id: "r-1", status: "published", version: 7, published_version: 6, published_at: "2026-11-27T09:00:00Z",
      rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15 }, schedule_changed_at: null,
      areas: [{ id: "a-1", name: "Bar", color: "#4FD1C5", description: "", tasks: [], staffing: [], contact_name: null, contact_phone: null }] },
    shifts: [
      { ...DUTY, id: "s-1", user_id: "u-1", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", start: "12:00", end: "16:00", minutes: 240, planned_minutes: 210, name: "Anna Helferin" },
      { ...DUTY, id: "s-2", user_id: "u-2", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", start: "12:00", end: "16:00", minutes: 240, planned_minutes: 240, name: "Ben Lang",
        done_state: "done", done_minutes: 240 },
      { ...DUTY, id: "s-3", user_id: "u-3", start_at: "2026-12-12T19:00:00Z", end_at: "2026-12-12T21:00:00Z", start: "20:00", end: "22:00", minutes: 120, planned_minutes: 120, name: "Cleo Rot",
        can_mark: false },
    ],
    removed: [], people: [], coverage: {}, hints: [], requests: [], requests_open: 0, break_suggestions: [],
    pending: { first_publish: false, has_changes: false, count: 0, people: [] },
    done: { open: 1, minutes: 240, done: 1, no_show: 0, people: [{ user_id: "u-2", name: "Ben Lang", done: 1, no_show: 0, minutes: 240 }] },
    ...overrides,
  };
}

function serve(view = viewWith()) {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/duty-templates" ? { templates: [] } : view }));
}

function renderPage(path = "/admin/events/e-1/dienstplan?tab=geleistet") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/admin/events/:id/dienstplan" element={<AdminDutyRosterPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => { Object.values(apiMock).forEach((fn) => fn.mockReset()); confirmCalls.length = 0; });

test("Reiter „Geleistet“ zählt die offenen, zeigt Summe und begonnene Dienste", async () => {
  serve();
  renderPage();
  expect(await screen.findByTestId("duty-tab-geleistet")).toHaveTextContent("Geleistet (1)");
  expect(screen.getByTestId("duty-done-summary")).toHaveTextContent("1 Dienst geleistet · 4 Std. · 1 offen");
  expect(screen.getByTestId("duty-done-people")).toHaveTextContent("Ben Lang");
  expect(screen.getByTestId("duty-done-row-s-1")).toHaveTextContent("Bar · geplant 3 Std. 30 Min.");
  expect(screen.getByTestId("duty-done-state-s-2")).toHaveTextContent("Geleistet · 4 Std.");
  expect(screen.queryByTestId("duty-done-row-s-3")).toBeNull();
  expect(screen.getByTestId("duty-done-later")).toHaveTextContent("1 Dienst hat noch nicht begonnen");
});

test("geleistet und nicht erschienen gehen ohne Stand an den Server", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: viewWith({ done: { open: 0, minutes: 450, done: 2, no_show: 0, people: [] } }) });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-done-mark-s-1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/done", { rows: [{ shift_id: "s-1", state: "done" }] }));
  await waitFor(() => expect(screen.getByTestId("duty-tab-geleistet")).toHaveTextContent(/^Geleistet$/));
  fireEvent.click(screen.getByTestId("duty-done-noshow-s-2"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/admin/events/e-1/duty/done", { rows: [{ shift_id: "s-2", state: "no_show" }] }));
  fireEvent.click(screen.getByTestId("duty-done-reset-s-2"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/admin/events/e-1/duty/done", { rows: [{ shift_id: "s-2", state: null }] }));
});

test("alle offenen als geleistet fragt vorher nach", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: viewWith() });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-done-all"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/done", { rows: [{ shift_id: "s-1", state: "done" }] }));
  expect(confirmCalls[0].title).toBe("1 Dienst als geleistet erfassen?");
});

test("Zeit ändern prüft die Minuten und schickt sie mit", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: viewWith() });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-done-minutes-s-2"));
  const sheet = screen.getByTestId("duty-done-minutes-sheet");
  fireEvent.change(within(sheet).getByTestId("duty-done-minutes-input"), { target: { value: "0" } });
  fireEvent.click(within(sheet).getByTestId("duty-done-minutes-submit"));
  expect(await screen.findByTestId("duty-done-minutes-problem")).toHaveTextContent("1 bis 1440");
  expect(apiMock.post).not.toHaveBeenCalled();
  fireEvent.change(within(sheet).getByTestId("duty-done-minutes-input"), { target: { value: "195" } });
  expect(sheet).toHaveTextContent("= 3 Std. 15 Min.");
  fireEvent.click(within(sheet).getByTestId("duty-done-minutes-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/done", { rows: [{ shift_id: "s-2", state: "done", minutes: 195 }] }));
  await waitFor(() => expect(screen.queryByTestId("duty-done-minutes-sheet")).toBeNull());
});

test("vor dem Veröffentlichen gibt es nichts zu erfassen", async () => {
  serve(viewWith({ roster: { ...viewWith().roster, published_version: null, status: "draft" }, done: { open: 0, minutes: 0, done: 0, no_show: 0, people: [] } }));
  renderPage();
  expect(await screen.findByTestId("duty-done-unpublished")).toHaveTextContent("Noch nichts zu erfassen");
});

test("die Stunden gelöschter Konten stehen gesammelt unter „Gelöschtes Konto“", async () => {
  serve(viewWith({ done: { open: 1, minutes: 300, done: 2, no_show: 0, people: [
    { user_id: "u-2", name: "Ben Lang", done: 1, no_show: 0, minutes: 240 },
    { user_id: null, name: "Gelöschtes Konto", done: 1, no_show: 0, minutes: 60 },
  ] } }));
  renderPage();
  const people = await screen.findByTestId("duty-done-people");
  expect(within(people).getAllByRole("listitem")).toHaveLength(2);
  expect(people).toHaveTextContent("Gelöschtes Konto1 Dienst · 1 Std.");
});

test("ein erfasster Dienst eines gelöschten Kontos steht als erfasst da – ohne Knöpfe", async () => {
  const gone = { ...DUTY, id: "s-9", user_id: null, start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T10:00:00Z", start: "10:00", end: "11:00", minutes: 60,
    planned_minutes: 60, name: "Gelöschtes Konto", can_mark: false, gone: true, done_state: "done", done_minutes: 60 };
  serve(viewWith({ shifts: [...viewWith().shifts, gone] }));
  renderPage();
  const row = await screen.findByTestId("duty-done-row-s-9");
  expect(row).toHaveAttribute("data-state", "done");
  expect(screen.getByTestId("duty-done-state-s-9")).toHaveTextContent("Geleistet · 1 Std.");
  expect(screen.getByTestId("duty-done-gone-s-9")).toHaveTextContent("Konto gelöscht – nur noch lesbar");
  expect(within(row).queryAllByRole("button")).toHaveLength(0);
  // „Noch nicht begonnen“ zählt nur Cleo.
  expect(screen.getByTestId("duty-done-later")).toHaveTextContent("1 Dienst hat noch nicht begonnen");
});


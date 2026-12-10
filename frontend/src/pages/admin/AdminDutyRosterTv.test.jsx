import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Dienstplan (#2635, Stufe 4, Teil 5) an der Seite der Leitung: Schalter „TV „Wer ist gerade wo““ im Reiter „Vorgaben“ - mit Stand,
// erst nach dem Veröffentlichen, mit dem Weg zu TV & Beamer (Ansicht „Dienstplan“). Namen sind erfunden.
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

function renderPage(path = "/admin/events/e-1/dienstplan?tab=vorgaben") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/admin/events/:id/dienstplan" element={<AdminDutyRosterPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => { Object.values(apiMock).forEach((fn) => fn.mockReset()); confirmCalls.length = 0; });

test("einschalten schickt den Stand und zeigt danach „an“, mit dem Weg zu TV & Beamer", async () => {
  serve();
  const on = viewWith();
  on.roster = { ...on.roster, version: 8, tv_enabled: true };
  apiMock.put.mockResolvedValue({ data: on });
  renderPage();
  const toggle = await screen.findByTestId("duty-tv-switch");
  expect(toggle).toHaveAttribute("aria-checked", "false");
  expect(toggle).toBeEnabled();
  expect(screen.getByTestId("duty-tv-link")).toHaveAttribute("href", "/admin/tv?view=duty&target=e-1");
  fireEvent.click(toggle);
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/events/e-1/duty/tv", { enabled: true, version: 7 }));
  await waitFor(() => expect(screen.getByTestId("duty-tv-switch")).toHaveAttribute("aria-checked", "true"));
  expect(within(screen.getByTestId("duty-tv")).getByTestId("duty-tv-link-hint")).toHaveTextContent("Die Tafel zeigt jetzt den Plan.");
});

test("vor dem Veröffentlichen lässt er sich nicht einschalten", async () => {
  const draft = viewWith();
  draft.roster = { ...draft.roster, status: "draft", published_version: null, published_at: null };
  serve(draft);
  renderPage();
  expect(await screen.findByTestId("duty-tv-switch")).toBeDisabled();
  expect(screen.getByTestId("duty-tv-unpublished")).toHaveTextContent("sobald der Dienstplan veröffentlicht ist");
  expect(screen.queryByTestId("duty-tv-link")).toBeNull();
});

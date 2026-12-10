import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Geleistet als Ansprechperson (#2635, Stufe 4, Teil 3): die Dienste der eigenen Bereiche, erfassen geht an die Route der Helfer
// (nicht an die Verwaltung); ohne Bereich ein Satz statt einer leeren Seite. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: EventDutyDonePage } = await import("./EventDutyDonePage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z", kind: "event" };
const VIEW = {
  event: { id: "e-1", name: "Winterfest", slug: "winterfest", days: [DAY] },
  roster: { published_version: 3, areas: [{ id: "a-bar", name: "Bar", color: "#B794F4" }] },
  shifts: [{ id: "s-1", area_id: "a-bar", kind: "duty", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z",
    name: "Anna Helferin", minutes: 240, planned_minutes: 240, can_mark: true, done_state: null, done_minutes: null, gone: false }],
  done: { open: 1, minutes: 0, done: 0, no_show: 0, people: [] },
  own_duty: true,
};

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/events/winterfest/dienst/geleistet"]}>
      <Routes><Route path="/events/:slug/dienst/geleistet" element={<EventDutyDonePage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => { apiMock.get.mockReset(); apiMock.post.mockReset(); });

test("zeigt die Dienste des eigenen Bereichs und erfasst über die Route der Helfer", async () => {
  apiMock.get.mockResolvedValue({ data: VIEW });
  apiMock.post.mockResolvedValue({ data: { ...VIEW, shifts: [{ ...VIEW.shifts[0], done_state: "done", done_minutes: 240 }] } });
  renderPage();
  expect(await screen.findByTestId("duty-contact-title")).toHaveTextContent("Geleistet in Bar");
  expect(apiMock.get).toHaveBeenCalledWith("/events/winterfest/dienst/geleistet");
  fireEvent.click(screen.getByTestId("duty-done-mark-s-1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/winterfest/dienst/geleistet", { rows: [{ shift_id: "s-1", state: "done" }] }));
  expect(await screen.findByTestId("duty-done-state-s-1")).toHaveTextContent("Geleistet · 4 Std.");
});

test("ohne Bereich: ein Satz statt einer leeren Seite", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 404 } });
  renderPage();
  expect(await screen.findByTestId("duty-contact-missing")).toHaveTextContent("Nichts zu erfassen");
});

test("„Mein Dienst“ nur mit eigenem Dienst verlinkt (QA TAB-314)", async () => {
  apiMock.get.mockResolvedValue({ data: VIEW });
  const first = renderPage();
  expect(await screen.findByTestId("duty-contact-my-duty")).toHaveAttribute("href", "/events/winterfest/dienst");
  first.unmount();
  apiMock.get.mockResolvedValue({ data: { ...VIEW, own_duty: false } });
  renderPage();
  expect(await screen.findByTestId("duty-contact-title")).toBeInTheDocument();
  expect(screen.queryByTestId("duty-contact-my-duty")).toBeNull();
});

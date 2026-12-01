import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Dienstpläne (#2635, Review): kommende Events zuerst, die vergangenen unter „Vergangen“, „Mehr laden“ holt die nächsten 30.
runAtTestClock();

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));

const { default: AdminDutyRostersPage } = await import("./AdminDutyRostersPage");

const row = (id, start, past = false) => ({ id, name: `Event ${id}`, slug: id, status: "scheduled", start_date: start, end_date: start, parent: null,
  roster: null, past });

test("kommende zuerst, Vergangene darunter, Mehr laden", async () => {
  apiMock.get.mockResolvedValueOnce({ data: { events: [row("a", "2026-12-05T10:00:00Z"), row("b", "2026-11-20T10:00:00Z", true)], more: true, limit: 30 } });
  apiMock.get.mockResolvedValueOnce({ data: { events: [row("a", "2026-12-05T10:00:00Z")], more: false, limit: 60 } });
  render(<MemoryRouter><AdminDutyRostersPage /></MemoryRouter>);
  expect(await screen.findByTestId("duty-rosters-past")).toHaveTextContent("Vergangen");
  expect(apiMock.get).toHaveBeenCalledWith("/admin/duty-rosters", { params: { limit: 30 } });
  fireEvent.click(screen.getByTestId("duty-rosters-more"));
  await waitFor(() => expect(apiMock.get).toHaveBeenLastCalledWith("/admin/duty-rosters", { params: { limit: 60 } }));
  await waitFor(() => expect(screen.queryByTestId("duty-rosters-more")).toBeNull());
});

test("offene Änderungswünsche stehen an der Zeile (Stufe 2)", async () => {
  const roster = { status: "published", areas: 2, people: 3, blocks: 3, pending: false, published_at: "2026-11-27T10:00:00Z", schedule_changed: false };
  apiMock.get.mockResolvedValueOnce({ data: { events: [{ ...row("a", "2026-12-05T10:00:00Z"), roster: { ...roster, requests_open: 2 } },
    { ...row("b", "2026-12-06T10:00:00Z"), roster: { ...roster, requests_open: 0 } }], more: false, limit: 30 } });
  render(<MemoryRouter><AdminDutyRostersPage /></MemoryRouter>);
  expect(await screen.findByTestId("duty-rosters-requests-a")).toHaveTextContent("2 Wünsche offen");
  expect(screen.queryByTestId("duty-rosters-requests-b")).toBeNull();
});

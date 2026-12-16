import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Fast Lap und Event als Vorlage kopieren (#1658): Datumsvorschlag, nur die nötigen Felder, danach in die Kopie.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => (typeof detail === "string" ? detail : "") }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/hooks/useModalBehavior", () => ({ useModalBehavior: () => ({ current: null }) }));

const { CopyItemSheet } = await import("./CopyItemSheet");

function setup(kind, item) {
  apiMock.get.mockResolvedValue({ data: [{ id: "e1", name: "Vereins-LAN" }] });
  return render(
    <MemoryRouter initialEntries={["/liste"]}>
      <Routes>
        <Route path="/liste" element={<CopyItemSheet kind={kind} item={item} onClose={() => {}} />} />
        <Route path="/admin/f1/:id" element={<div data-testid="fastlap-edit" />} />
        <Route path="/admin/events/:id" element={<div data-testid="event-edit" />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => vi.clearAllMocks());

test("Fast Lap: Titel vorbelegt, derselbe Wochentag im nächsten Jahr, Event wählbar, danach in die Kopie", async () => {
  apiMock.post.mockResolvedValue({ data: { id: "f9" } });
  setup("fastlap", { id: "f1", title: "Monza-Hotlap", start_date: "2026-07-04T17:00:00Z" });
  expect(screen.getByTestId("copy-item-title")).toHaveValue("Monza-Hotlap");
  expect(screen.getByTestId("copy-item-start")).toHaveValue("2027-07-03T19:00");
  await waitFor(() => expect(screen.getByTestId("copy-item-event")).toHaveTextContent("Vereins-LAN"));
  fireEvent.change(screen.getByTestId("copy-item-event"), { target: { value: "e1" } });
  fireEvent.click(screen.getByTestId("copy-item-submit"));
  expect(await screen.findByTestId("fastlap-edit")).toBeInTheDocument();
  expect(apiMock.post).toHaveBeenCalledWith("/copies/fastlap/f1", { title: "Monza-Hotlap", start_date: "2027-07-03T17:00:00.000Z", event_id: "e1" });
});

test("Event: mit Programm als Vorgabe, abwählbar; ohne Namen geht nichts zum Server", async () => {
  apiMock.post.mockResolvedValue({ data: { id: "e9", copied_tournaments: [], copied_fastlaps: [] } });
  setup("event", { id: "e1", name: "Vereins-LAN", start_date: null });
  expect(screen.queryByTestId("copy-item-event")).toBeNull();
  expect(screen.getByTestId("copy-item-program")).toBeChecked();
  fireEvent.change(screen.getByTestId("copy-item-title"), { target: { value: " " } });
  fireEvent.click(screen.getByTestId("copy-item-submit"));
  expect(await screen.findByTestId("copy-item-problem")).toHaveTextContent("Name");
  expect(apiMock.post).not.toHaveBeenCalled();
  fireEvent.change(screen.getByTestId("copy-item-title"), { target: { value: "LAN 2" } });
  fireEvent.click(screen.getByTestId("copy-item-program"));
  fireEvent.click(screen.getByTestId("copy-item-submit"));
  expect(await screen.findByTestId("event-edit")).toBeInTheDocument();
  expect(apiMock.post).toHaveBeenCalledWith("/copies/event/e1", { name: "LAN 2", with_program: false });
});

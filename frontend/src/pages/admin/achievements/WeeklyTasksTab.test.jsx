import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Wochen-Aufgaben in der Verwaltung (#1669): die laufende Woche, der Vorrat, Anlegen und Ruhen-Lassen - nie Löschen.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => (typeof detail === "string" ? detail : "") }));
vi.mock("sonner", () => ({ toast: toastMock }));

const { WeeklyTasksTab } = await import("./WeeklyTasksTab");

const DATA = {
  sources: [{ value: "match_played", label: "Spiele bestreiten" }, { value: "lap_valid", label: "Gültige Runden in Fast Lap fahren" }],
  limits: { target: [1, 20], bonus: [10, 500] },
  current: { week: "2026-W52", tasks: [{ id: "wt-spiele", title: "Drei Spiele bestreiten", source: "match_played", target: 3, bonus: 120 }] },
  tasks: [
    { id: "wt-spiele", title: "Drei Spiele bestreiten", description: "", source: "match_played", target: 3, bonus: 120, active: true },
    { id: "wt-runde", title: "Eine Zeit einreichen", description: "", source: "lap_valid", target: 1, bonus: 80, active: false },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: DATA });
  apiMock.post.mockResolvedValue({ data: {} });
  apiMock.put.mockResolvedValue({ data: {} });
});

test("zeigt die Woche und den Vorrat, ruhende Aufgaben gekennzeichnet", async () => {
  render(<WeeklyTasksTab />);
  expect(await screen.findByTestId("weekly-tasks-current")).toHaveTextContent("Drei Spiele bestreiten · 3× Spiele bestreiten · +120 XP");
  expect(screen.getByTestId("weekly-tasks-current")).toHaveTextContent("2026-W52");
  expect(screen.getByTestId("weekly-pool-wt-runde")).toHaveTextContent("ruht");
  expect(screen.queryByRole("button", { name: /löschen/i })).toBeNull();
});

test("eine noch nicht gezogene Woche sagt, dass Änderungen noch für sie gelten", async () => {
  apiMock.get.mockResolvedValue({ data: { ...DATA, current: null } });
  render(<WeeklyTasksTab />);
  expect(await screen.findByTestId("weekly-tasks-current")).toHaveTextContent("Noch nicht gezogen – Änderungen am Vorrat gelten noch für diese Woche.");
});

test("legt eine Aufgabe an und lässt eine ruhen", async () => {
  render(<WeeklyTasksTab />);
  await screen.findByTestId("weekly-new");
  fireEvent.change(screen.getByTestId("weekly-new-title"), { target: { value: "Zwei Runden fahren" } });
  fireEvent.change(screen.getByTestId("weekly-new-source"), { target: { value: "lap_valid" } });
  fireEvent.change(screen.getByTestId("weekly-new-target"), { target: { value: "2" } });
  fireEvent.click(screen.getByTestId("weekly-new-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/weekly-tasks", expect.objectContaining({ title: "Zwei Runden fahren", source: "lap_valid", target: 2, bonus: 25, active: true })));

  fireEvent.click(screen.getByTestId("weekly-pool-edit-wt-spiele"));
  fireEvent.click(screen.getByTestId("weekly-edit-active"));
  fireEvent.click(screen.getByTestId("weekly-edit-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/weekly-tasks/wt-spiele", expect.objectContaining({ active: false, target: 3 })));
  expect(toastMock.success).toHaveBeenCalled();
});

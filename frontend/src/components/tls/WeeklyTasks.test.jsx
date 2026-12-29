import { render, screen, waitFor } from "@testing-library/react";

// Wochen-Aufgaben (#1669): Ring je Aufgabe, Haken beim Abschluss, Extra-XP zählen hoch - ohne Druck-Mechanik.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { WeeklyTasks, WeeklyTasksView } = await import("./WeeklyTasks");
const { emitApiInvalidation } = await import("@/lib/apiInvalidation");

const VIEW = {
  week: "2026-W52", starts: "2026-12-21", ends: "2026-12-27", done: 1, bonus_earned: 144, bonus_open: 230,
  tasks: [
    { id: "wt-spiele", title: "Drei Spiele bestreiten", description: "Ein Match zählt.", source: "match_played", target: 3, progress: 3, done: true, bonus: 120, awarded: true, awarded_xp: 144 },
    { id: "wt-runde", title: "Eine Zeit einreichen", description: "", source: "lap_valid", target: 1, progress: 0, done: false, bonus: 80, awarded: false, awarded_xp: 0 },
    { id: "wt-event", title: "Ein Event besuchen", description: "", source: "event_attended", target: 2, progress: 1, done: false, bonus: 150, awarded: false, awarded_xp: 0 },
  ],
};

describe("WeeklyTasks", () => {
  it("zeigt drei Aufgaben mit Ring, Fortschritt und Extra-XP", async () => {
    render(<WeeklyTasksView view={VIEW} />);
    expect(screen.getByTestId("weekly-tasks")).toHaveTextContent("Wochen-Aufgaben");
    expect(screen.getByTestId("weekly-tasks")).toHaveTextContent("Mo 21. – So 27. Dezember");
    expect(screen.getByTestId("weekly-tasks-summary")).toHaveTextContent("1 von 3 geschafft.");
    expect(screen.getByTestId("weekly-task-wt-spiele")).toHaveAttribute("data-done", "true");
    expect(screen.getByTestId("weekly-task-wt-event")).toHaveTextContent("1 von 2");
    expect(screen.getByTestId("weekly-task-bonus-wt-spiele")).toHaveTextContent("✓ +144 XP");
    expect(screen.getByTestId("weekly-task-bonus-wt-runde")).toHaveTextContent("+80 XP");
    expect(screen.getByTestId("weekly-tasks-earned")).toHaveTextContent("+144 XP im Löwen-Rang");
  });

  it("füllt den Ring Bogen für Bogen und setzt den Haken nur bei erledigten Aufgaben", async () => {
    render(<WeeklyTasksView view={VIEW} />);
    const event = screen.getByTestId("weekly-task-ring-wt-event");
    const segments = event.querySelectorAll(".tls-wt-seg");
    expect(segments).toHaveLength(2);
    expect([...segments].map((s) => s.getAttribute("data-filled"))).toEqual(["true", "false"]);
    await waitFor(() => expect(event).toHaveAttribute("data-ready", "true"));
    expect(event).toHaveAttribute("data-done", "false");
    expect(screen.getByTestId("weekly-task-ring-wt-spiele")).toHaveAttribute("data-done", "true");
    // Bewegung nur über Deckkraft und transform: kein animierter Strich.
    for (const segment of segments) expect(segment.getAttribute("style") || "").not.toMatch(/dashoffset/);
  });

  it("lädt die eigenen Aufgaben und bleibt bei einem Fehler leer", async () => {
    apiMock.get.mockResolvedValueOnce({ data: VIEW });
    const { unmount } = render(<WeeklyTasks />);
    expect(await screen.findByTestId("weekly-tasks")).toBeInTheDocument();
    expect(apiMock.get).toHaveBeenCalledWith("/me/weekly-tasks");
    unmount();
    apiMock.get.mockRejectedValueOnce(new Error("offline"));
    const { container } = render(<WeeklyTasks />);
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
    expect(container).toBeEmptyDOMElement();
  });

  it("ohne Aufgaben ein ruhiger Satz statt einer leeren Liste", () => {
    render(<WeeklyTasksView view={{ ...VIEW, tasks: [], bonus_earned: 0 }} />);
    expect(screen.getByTestId("weekly-tasks-summary")).toHaveTextContent("Diese Woche gibt es keine Aufgaben.");
    expect(screen.queryByTestId("weekly-tasks-earned")).toBeNull();
  });

  it("feiert nur einen frischen Abschluss und meldet die Extra-XP an den Rang", async () => {
    render(<WeeklyTasksView view={VIEW} />);
    // Früher geschafft: der Haken steht ohne Bewegung.
    expect(screen.getByTestId("weekly-task-ring-wt-spiele")).toHaveAttribute("data-celebrate", "false");
    const fresh = { ...VIEW, tasks: VIEW.tasks.map((task) => (task.id === "wt-spiele" ? { ...task, just_awarded: true } : task)) };
    const onAwarded = vi.fn();
    apiMock.get.mockResolvedValueOnce({ data: fresh });
    render(<WeeklyTasks onAwarded={onAwarded} />);
    await waitFor(() => expect(onAwarded).toHaveBeenCalledWith(144));
    expect(screen.getAllByTestId("weekly-task-ring-wt-spiele").at(-1)).toHaveAttribute("data-celebrate", "true");
  });

  it("ohne frische Gutschrift meldet der Kasten nichts", async () => {
    const onAwarded = vi.fn();
    apiMock.get.mockResolvedValueOnce({ data: VIEW });
    render(<WeeklyTasks onAwarded={onAwarded} />);
    expect(await screen.findByTestId("weekly-tasks")).toBeInTheDocument();
    expect(onAwarded).not.toHaveBeenCalled();
  });

  it("lädt nach einem bestätigten Ergebnis von selbst nach, ohne Neuladen der Seite", async () => {
    const before = { ...VIEW, tasks: VIEW.tasks.map((task) => (task.id === "wt-event" ? { ...task, progress: 0 } : task)) };
    apiMock.get.mockReset();
    apiMock.get.mockResolvedValueOnce({ data: before }).mockResolvedValueOnce({ data: VIEW });
    render(<WeeklyTasks />);
    expect(await screen.findByTestId("weekly-task-wt-event")).toHaveTextContent("0 von 2");
    emitApiInvalidation({ source: "client", method: "POST", path: "/matches/m1/result", status: 200 });
    await waitFor(() => expect(screen.getByTestId("weekly-task-wt-event")).toHaveTextContent("1 von 2"), { timeout: 3000 });
    expect(apiMock.get).toHaveBeenCalledTimes(2);
  });
});

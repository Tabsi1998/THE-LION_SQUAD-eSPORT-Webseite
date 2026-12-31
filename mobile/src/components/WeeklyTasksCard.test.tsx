import React from "react";
import { render, screen, waitFor } from "@testing-library/react-native";
import { WeeklyTasksCard, WeeklyTasksCardView } from "./WeeklyTasksCard";

// Wochen-Aufgaben (#1669) in der App: Ring je Aufgabe, Haken beim Abschluss, Extra-XP mit Vereinsbonus - ohne Druck.

const mockGet = jest.fn();
jest.mock("../lib/api", () => ({ api: { get: (...args: unknown[]) => mockGet(...args) } }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const VIEW = {
  week: "2026-W52", starts: "2026-12-21", ends: "2026-12-27", done: 1, bonus_earned: 30, bonus_open: 50,
  tasks: [
    { id: "wt-spiel", title: "Ein Spiel spielen", description: "Ein Match zählt.", target: 1, progress: 1, done: true, bonus: 25, awarded: true, awarded_xp: 30 },
    { id: "wt-zeit", title: "Eine Zeit einreichen", target: 1, progress: 0, done: false, bonus: 25, awarded: false, awarded_xp: 0 },
    { id: "wt-event", title: "Ein Event besuchen", target: 2, progress: 1, done: false, bonus: 25, awarded: false, awarded_xp: 0 },
  ],
};

beforeEach(() => mockGet.mockReset());

test("zeigt drei Aufgaben mit Fortschritt, Haken nur bei erledigten und die gutgeschriebenen XP", async () => {
  await render(<WeeklyTasksCardView view={VIEW} />);
  expect(screen.getByTestId("weekly-tasks-summary")).toHaveTextContent("1 von 3 geschafft.");
  expect(screen.getByTestId("weekly-task-wt-event")).toHaveTextContent(/1 von 2/);
  expect(screen.getByTestId("weekly-task-bonus-wt-spiel")).toHaveTextContent("✓ +30 XP");
  expect(screen.getByTestId("weekly-task-bonus-wt-zeit")).toHaveTextContent("+25 XP");
  expect(screen.getByTestId("weekly-task-check-wt-spiel")).toBeTruthy();
  expect(screen.queryByTestId("weekly-task-check-wt-zeit")).toBeNull();
  expect(screen.getByTestId("weekly-tasks-earned")).toHaveTextContent(/30/);
  expect(screen.getByTestId("weekly-task-wt-spiel").props.accessibilityLabel).toBe("Ein Spiel spielen: geschafft, 30 Extra-XP");
});

test("meldet nur einen frischen Abschluss an den Rang", async () => {
  const fresh = { ...VIEW, tasks: VIEW.tasks.map((task) => (task.id === "wt-spiel" ? { ...task, just_awarded: true } : task)) };
  mockGet.mockResolvedValueOnce({ data: fresh });
  const onAwarded = jest.fn();
  await render(<WeeklyTasksCard onAwarded={onAwarded} />);
  await waitFor(() => expect(onAwarded).toHaveBeenCalledWith(30));
  expect(mockGet).toHaveBeenCalledWith("/me/weekly-tasks");
});

test("ohne frische Gutschrift kein Melden, ohne Antwort kein Kasten", async () => {
  mockGet.mockResolvedValueOnce({ data: VIEW });
  const onAwarded = jest.fn();
  const first = await render(<WeeklyTasksCard onAwarded={onAwarded} />);
  expect(await screen.findByTestId("weekly-tasks")).toBeTruthy();
  expect(onAwarded).not.toHaveBeenCalled();
  await first.unmount();
  mockGet.mockRejectedValueOnce(new Error("offline"));
  await render(<WeeklyTasksCard />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(2));
  expect(screen.queryByTestId("weekly-tasks")).toBeNull();
});

test("lädt mit, wenn die Startseite nachlädt - der Fortschritt steht ohne Neustart da", async () => {
  const before = { ...VIEW, tasks: VIEW.tasks.map((task) => (task.id === "wt-event" ? { ...task, progress: 0 } : task)) };
  mockGet.mockResolvedValueOnce({ data: before }).mockResolvedValueOnce({ data: VIEW });
  const screenRef = await render(<WeeklyTasksCard reloadKey={0} />);
  await waitFor(() => expect(screen.getByTestId("weekly-task-wt-event")).toHaveTextContent(/0 von 2/));
  await screenRef.rerender(<WeeklyTasksCard reloadKey={1} />);
  await waitFor(() => expect(screen.getByTestId("weekly-task-wt-event")).toHaveTextContent(/1 von 2/));
  expect(mockGet).toHaveBeenCalledTimes(2);
});

test("ein langer Zeitraum über den Jahreswechsel bricht um, statt aus der Karte zu ragen", async () => {
  await render(<WeeklyTasksCardView view={{ ...VIEW, week: "2026-W53", starts: "2026-12-28", ends: "2027-01-03" }} />);
  const range = screen.getByTestId("weekly-tasks-range");
  expect(range).toHaveTextContent(/28\. Dezember 2026 – .*3\. Jänner 2027/);
  expect(range).toHaveStyle({ flexShrink: 1 });
  expect(screen.getByTestId("weekly-tasks-head")).toHaveStyle({ flexWrap: "wrap" });
});

import { act, render, screen } from "@testing-library/react-native";
import React from "react";
import { StyleSheet } from "react-native";
import { standingsTables } from "../../lib/tournamentView";
import { StandingsTables } from "./StandingsTables";

// Tabelle mit Pfeilen (#1179) in der App: ▲/▼ mit Zahl seit dem vorigen Spieltag, die eigene Zeile markiert; beim
// Live-Nachladen leuchten nur echte Änderungen, reduziert ohne Bewegung - nur ruhig markiert.

let mockReduce = false;
jest.mock("../motion/useReduceMotion", () => ({ useReduceMotion: () => mockReduce }));

const ROWS = [
  { registration_id: "a", display_name: "Alpha", rank: 1, previous_rank: 3, played: 3, won: 2, lost: 1, points: 6 },
  { registration_id: "b", display_name: "Bravo", rank: 2, previous_rank: 1, played: 3, won: 2, lost: 1, points: 6 },
  { registration_id: "c", display_name: "Charlie", rank: 3, previous_rank: 3, played: 3, won: 0, lost: 3, points: 0 },
];
const NEXT = [
  { ...ROWS[0], previous_rank: 1, played: 4, won: 3, points: 9 },
  ROWS[1],
  ROWS[2],
];

beforeEach(() => {
  mockReduce = false;
  jest.useFakeTimers();
});
afterEach(() => jest.useRealTimers());

test("Pfeile mit Zahl und Wort für Vorleser - gleich geblieben ohne Pfeil, die eigene Zeile markiert", async () => {
  await render(<StandingsTables tables={standingsTables(ROWS, "round_robin", "b")} empty="leer" />);
  expect(screen.getByTestId("standing-move-a")).toHaveTextContent("▲2");
  expect(screen.getByTestId("standing-move-a").props.accessibilityLabel).toBe("2 Plätze hinauf");
  expect(screen.getByTestId("standing-move-b")).toHaveTextContent("▼1");
  expect(screen.queryByTestId("standing-move-c")).toBeNull();
  expect(screen.getByTestId("standings-row-all-1").props.accessibilityLabel).toMatch(/^Platz 1 \(2 Plätze hinauf\): Alpha\./);
  expect(screen.getByTestId("standings-you-b")).toBeTruthy();
});

test("ohne vorigen Spieltag (älterer Server): keine Pfeile, keine breitere Spalte", async () => {
  await render(<StandingsTables tables={standingsTables(ROWS.map(({ previous_rank: _p, ...row }) => row), "round_robin", null)} empty="leer" />);
  expect(screen.queryByTestId(/standing-move-/)).toBeNull();
});

test("Live-Nachladen: nur die geänderte Zeile leuchtet - ein neuer Stand ohne Änderung bewegt nichts", async () => {
  const { rerender } = await render(<StandingsTables tables={standingsTables(ROWS, "round_robin", null)} empty="leer" />);
  // Der erste Stand ist nie „neu“.
  expect(screen.queryByTestId(/standings-changed-/)).toBeNull();
  await rerender(<StandingsTables tables={standingsTables(ROWS.map((row) => ({ ...row })), "round_robin", null)} empty="leer" />);
  expect(screen.queryByTestId(/standings-changed-/)).toBeNull();
  await rerender(<StandingsTables tables={standingsTables(NEXT, "round_robin", null)} empty="leer" />);
  expect(screen.getByTestId("standings-changed-a")).toBeTruthy();
  expect(screen.queryByTestId("standings-changed-b")).toBeNull();
  // Mit dem nächsten Ergebnis fällt Alphas Pfeil weg (vorher 1, jetzt 1).
  expect(screen.queryByTestId("standing-move-a")).toBeNull();
  // Nach sechs Sekunden ist die Markierung weg.
  await act(async () => { jest.advanceTimersByTime(6000); });
  expect(screen.queryByTestId("standings-changed-a")).toBeNull();
});

test("Nachladen ohne Änderung innerhalb der sechs Sekunden: die Markierung geht trotzdem pünktlich weg", async () => {
  mockReduce = true;
  const style = () => StyleSheet.flatten(screen.getByTestId("standings-row-all-1").props.style).backgroundColor;
  const { rerender } = await render(<StandingsTables tables={standingsTables(ROWS, "round_robin", null)} empty="leer" />);
  await rerender(<StandingsTables tables={standingsTables(NEXT, "round_robin", null)} empty="leer" />);
  expect(style()).toBe("rgba(35,170,225,0.18)");
  await act(async () => { jest.advanceTimersByTime(3000); });
  // Live-Nachladen nach 3 s, derselbe Stand in neuen Objekten.
  await rerender(<StandingsTables tables={standingsTables(NEXT.map((row) => ({ ...row })), "round_robin", null)} empty="leer" />);
  expect(style()).toBe("rgba(35,170,225,0.18)");
  await act(async () => { jest.advanceTimersByTime(3000); });
  expect(style()).not.toBe("rgba(35,170,225,0.18)");
});

test("aushängen räumt den Timer weg", async () => {
  const set = jest.spyOn(global, "setTimeout");
  const clear = jest.spyOn(global, "clearTimeout");
  const { rerender, unmount } = await render(<StandingsTables tables={standingsTables(ROWS, "round_robin", null)} empty="leer" />);
  await rerender(<StandingsTables tables={standingsTables(NEXT, "round_robin", null)} empty="leer" />);
  const index = set.mock.calls.findIndex((call) => call[1] === 6000);
  expect(index).toBeGreaterThanOrEqual(0);
  const id = set.mock.results[index].value;
  expect(clear).not.toHaveBeenCalledWith(id);
  await unmount();
  expect(clear).toHaveBeenCalledWith(id);
  set.mockRestore();
  clear.mockRestore();
});

test("Bewegung reduzieren: kein Aufleuchten, die geänderte Zeile ist ruhig markiert", async () => {
  mockReduce = true;
  const { rerender } = await render(<StandingsTables tables={standingsTables(ROWS, "round_robin", null)} empty="leer" />);
  await rerender(<StandingsTables tables={standingsTables(NEXT, "round_robin", null)} empty="leer" />);
  expect(screen.queryByTestId("standings-changed-a")).toBeNull();
  expect(StyleSheet.flatten(screen.getByTestId("standings-row-all-1").props.style).backgroundColor).toBe("rgba(35,170,225,0.18)");
  expect(StyleSheet.flatten(screen.getByTestId("standings-row-all-2").props.style).backgroundColor).not.toBe("rgba(35,170,225,0.18)");
});

test("Swiss-Marken (#2590): Wort unter dem Namen und im Vorlesetext, Median-Buchholz mit Langform", async () => {
  const rows = [
    { registration_id: "a", display_name: "Alpha", rank: 1, played: 3, won: 3, points: 9, buchholz: 5, median_buchholz: 2, swiss_status: "advanced" },
    { registration_id: "b", display_name: "Bravo", rank: 2, played: 3, won: 2, points: 6, buchholz: 6, median_buchholz: 3, swiss_status: "tied" },
    { registration_id: "c", display_name: "Charlie", rank: 3, played: 3, won: 0, points: 0, buchholz: 4, median_buchholz: 1, swiss_status: "eliminated" },
  ];
  await render(<StandingsTables tables={standingsTables(rows, "swiss", null)} empty="leer" />);
  expect(screen.getByTestId("standings-swiss-a")).toHaveTextContent("Weiter");
  expect(screen.getByTestId("standings-swiss-b")).toHaveTextContent("Gleichstand an der Grenze");
  expect(screen.getByTestId("standings-swiss-c")).toHaveTextContent("Ausgeschieden");
  expect(screen.getByTestId("standings-row-all-2").props.accessibilityLabel).toMatch(/^Platz 2: Bravo, Gleichstand an der Grenze\. .*Median-Buchholz 3/);
  expect(screen.getByText("MBH").props.accessibilityLabel).toBe("Median-Buchholz");
});

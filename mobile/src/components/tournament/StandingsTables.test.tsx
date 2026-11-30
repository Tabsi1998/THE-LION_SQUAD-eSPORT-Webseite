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

test("Bewegung reduzieren: kein Aufleuchten, die geänderte Zeile ist ruhig markiert", async () => {
  mockReduce = true;
  const { rerender } = await render(<StandingsTables tables={standingsTables(ROWS, "round_robin", null)} empty="leer" />);
  await rerender(<StandingsTables tables={standingsTables(NEXT, "round_robin", null)} empty="leer" />);
  expect(screen.queryByTestId("standings-changed-a")).toBeNull();
  expect(StyleSheet.flatten(screen.getByTestId("standings-row-all-1").props.style).backgroundColor).toBe("rgba(41,182,232,0.18)");
  expect(StyleSheet.flatten(screen.getByTestId("standings-row-all-2").props.style).backgroundColor).not.toBe("rgba(41,182,232,0.18)");
});

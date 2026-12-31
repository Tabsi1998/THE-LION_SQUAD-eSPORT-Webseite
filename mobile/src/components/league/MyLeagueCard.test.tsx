import React from "react";
import { AccessibilityInfo } from "react-native";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { MyLeagueCard } from "./MyLeagueCard";
import type { MyLeagueRow } from "../../lib/myLeagues";

// Meine Ligen (#1643): je Staffel Wappen, Liga N · Staffel, Co-Team, Platz und Zone, nächstes Spiel und offene Aufgaben; Antippen öffnet
// das Spiel. Ein Platzwechsel gleitet - nur mit Bewegung, nie bei „Bewegung reduzieren“.

jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
const reanimated = jest.requireMock("react-native-reanimated");

const ROW: MyLeagueRow = {
  registration_id: "r1", squad_name: "Löwen Rot", league: { name: "CoD-Liga" }, season: { name: "Season 2" }, staffel: "A",
  badge: { level: 1, nickname: "Elite" }, link: "/liga/cod/season-2#staffel-a", rank: 4, of: 8, zone: "promotion", zone_label: "Aufstieg",
  next_match: { opponent: "Probe B", matchday: 5, match_id: "m-next" }, can_act: true,
  tasks: [{ kind: "veto", match_id: "m1", opponent: "Probe B" }, { kind: "schedule", match_id: "m2", at: "2026-11-25T19:00:00Z" }],
};

afterEach(() => {
  jest.restoreAllMocks();
  jest.useRealTimers();
});

test("Karte zeigt Platz, Zone, nächstes Spiel und die Aufgaben - Antippen öffnet das Spiel", async () => {
  const onOpenMatch = jest.fn();
  const onOpenLeague = jest.fn();
  // Feste Uhr im Jahr des Termins, sonst käme ab Neujahr das Jahr dazu.
  jest.useFakeTimers({ now: new Date("2026-11-20T10:00:00Z") });
  await render(<MyLeagueCard row={ROW} onOpenMatch={onOpenMatch} onOpenLeague={onOpenLeague} />);
  expect(screen.getByTestId("my-league-r1-label")).toHaveTextContent("Liga 1 · Elite · Staffel A");
  expect(screen.getByTestId("my-league-r1-name")).toHaveTextContent("Löwen Rot");
  expect(screen.getByTestId("my-league-r1-place")).toHaveTextContent("Platz 4 von 8");
  expect(screen.getByTestId("my-league-r1-zone")).toHaveTextContent("Aufstieg");
  expect(screen.getByTestId("my-league-r1-captain")).toHaveTextContent("Verantwortlich");
  expect(screen.getByTestId("my-league-r1-next")).toHaveTextContent("gegen Probe B · Spieltag 5", { exact: false });
  expect(screen.getByTestId("my-league-r1-task-veto")).toHaveTextContent("Map-Veto: ihr seid am Zug", { exact: false });
  expect(screen.getByTestId("my-league-r1-task-schedule")).toHaveTextContent("Vorschlag Mi 25. November · 20:00", { exact: false });
  await fireEvent.press(screen.getByTestId("my-league-r1-task-veto"));
  expect(onOpenMatch).toHaveBeenLastCalledWith("m1");
  await fireEvent.press(screen.getByTestId("my-league-r1-next"));
  expect(onOpenMatch).toHaveBeenLastCalledWith("m-next");
  await fireEvent.press(screen.getByTestId("my-league-r1-head"));
  expect(onOpenLeague).toHaveBeenCalledWith(ROW);
});

test("Spieler ohne Verantwortung: keine Aufgaben, kein Schild", async () => {
  await render(<MyLeagueCard row={{ ...ROW, can_act: false, tasks: [] }} onOpenMatch={jest.fn()} />);
  expect(screen.queryByTestId("my-league-r1-tasks")).toBeNull();
  expect(screen.queryByTestId("my-league-r1-captain")).toBeNull();
});

test("Platzwechsel gleitet, mit „Bewegung reduzieren“ steht er sofort", async () => {
  jest.spyOn(reanimated, "useReducedMotion").mockReturnValue(false);
  jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockReturnValue(new Promise<boolean>(() => undefined));
  const timing = jest.spyOn(reanimated, "withTiming");
  const view = await render(<MyLeagueCard row={ROW} onOpenMatch={jest.fn()} />);
  expect(timing).not.toHaveBeenCalled();
  await view.rerender(<MyLeagueCard row={{ ...ROW, rank: 2 }} onOpenMatch={jest.fn()} />);
  expect(timing).toHaveBeenCalledWith(0, expect.objectContaining({ duration: 420 }));
  expect(screen.getByTestId("my-league-r1-place")).toHaveTextContent("Platz 2 von 8");
  await view.unmount();

  jest.spyOn(reanimated, "useReducedMotion").mockReturnValue(true);
  timing.mockClear();
  const still = await render(<MyLeagueCard row={ROW} onOpenMatch={jest.fn()} />);
  await still.rerender(<MyLeagueCard row={{ ...ROW, rank: 1 }} onOpenMatch={jest.fn()} />);
  expect(timing).not.toHaveBeenCalled();
});

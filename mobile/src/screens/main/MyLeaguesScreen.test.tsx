import React from "react";
import { Dimensions, StyleSheet } from "react-native";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { MyLeaguesScreen } from "./MyLeaguesScreen";
import { MyNextMatchCard } from "../../components/league/MyNextMatchCard";

// Meine Ligen (#1643): mehrere Ligen und Co-Teams untereinander, offene Aufgaben gezählt, leere Übersicht mit Weg zu den Turnieren;
// Home zeigt daraus „Mein nächstes Spiel“ und führt zu „Meine Ligen“.

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  responseFromCache: () => false,
}));
jest.mock("../../realtime/LiveChangesProvider", () => ({ useLiveRefresh: () => undefined }));
const mockOpenTab = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({ openTab: (...args: unknown[]) => mockOpenTab(...args) }));
const mockOpenLink = jest.fn();
jest.mock("../../lib/openLink", () => ({ openLink: (...args: unknown[]) => mockOpenLink(...args) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const DATA = {
  leagues: [
    { registration_id: "r1", squad_name: "Löwen Rot", league: { name: "CoD-Liga" }, season: { name: "Season 2" }, badge: { level: 1 },
      link: "/liga/cod/season-2#staffel-a", rank: 1, of: 6, can_act: true,
      tasks: [{ kind: "report", match_id: "m1" }, { kind: "checkin", match_id: "m2" }] },
    { registration_id: "r2", squad_name: "Löwen Blau", league: { name: "FC-Liga" }, season: { name: "Season 1" }, badge: { level: 2 },
      rank: null, of: 8, can_act: false, tasks: [] },
  ],
  next_match: { match_id: "m2", opponent: "Probe B", scheduled_at: "2026-11-25T19:00:00Z", squad_name: "Löwen Rot", badge: { level: 1 } },
};

const navigation = { navigate: jest.fn() };

beforeEach(() => {
  mockGet.mockReset();
  navigation.navigate.mockReset();
});
afterEach(() => jest.useRealTimers());

test("mehrere Ligen untereinander, Aufgaben gezählt, Antippen öffnet Spiel und Ligaseite", async () => {
  mockGet.mockResolvedValue({ data: DATA });
  await render(<MyLeaguesScreen navigation={navigation as never} route={{ key: "k", name: "MyLeagues" } as never} />);
  expect(await screen.findByTestId("my-league-r1")).toBeTruthy();
  expect(mockGet).toHaveBeenCalledWith("/mobile/leagues");
  expect(screen.getByTestId("my-league-r2")).toBeTruthy();
  expect(screen.getByTestId("my-leagues-summary")).toHaveTextContent("2 offene Aufgaben in deinen Ligen.");
  await fireEvent.press(screen.getByTestId("my-league-r1-task-checkin"));
  expect(navigation.navigate).toHaveBeenCalledWith("MatchDetail", { id: "m2" });
  await fireEvent.press(screen.getByTestId("my-league-r1-head"));
  expect(mockOpenLink).toHaveBeenCalledWith("/liga/cod/season-2#staffel-a");
});

test("Tablet: zwei Spalten, Handy hochkant: untereinander", async () => {
  const window = Dimensions.get("window");
  mockGet.mockResolvedValue({ data: DATA });
  try {
    Dimensions.set({ window: { ...window, width: 1024 } });
    const wide = await render(<MyLeaguesScreen navigation={navigation as never} route={{ key: "k", name: "MyLeagues" } as never} />);
    expect(StyleSheet.flatten((await screen.findByTestId("my-leagues-list")).props.style)).toMatchObject({ flexDirection: "row", flexWrap: "wrap" });
    await wide.unmount();
    Dimensions.set({ window: { ...window, width: 390 } });
    await render(<MyLeaguesScreen navigation={navigation as never} route={{ key: "k", name: "MyLeagues" } as never} />);
    expect(StyleSheet.flatten((await screen.findByTestId("my-leagues-list")).props.style).flexDirection).toBeUndefined();
  } finally {
    Dimensions.set({ window });
  }
});

test("Ladefehler: Hinweis statt leerer Übersicht", async () => {
  mockGet.mockRejectedValue(new Error("offline"));
  await render(<MyLeaguesScreen navigation={navigation as never} route={{ key: "k", name: "MyLeagues" } as never} />);
  expect(await screen.findByTestId("my-leagues-error")).toBeTruthy();
  expect(screen.queryByTestId("my-leagues-empty")).toBeNull();
});

test("ohne laufende Liga: leere Übersicht mit Weg zu den Turnieren", async () => {
  mockGet.mockResolvedValue({ data: { leagues: [], next_match: null } });
  await render(<MyLeaguesScreen navigation={navigation as never} route={{ key: "k", name: "MyLeagues" } as never} />);
  expect(await screen.findByTestId("my-leagues-empty")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("my-leagues-empty-open"));
  expect(mockOpenTab).toHaveBeenCalledWith("TournamentList");
});

test("Home: „Mein nächstes Spiel“ mit offenen Aufgaben und dem Weg zu „Meine Ligen“", async () => {
  mockGet.mockResolvedValue({ data: DATA });
  // Feste Uhr im Jahr des Termins, sonst käme ab Neujahr das Jahr dazu.
  jest.useFakeTimers({ now: new Date("2026-11-20T10:00:00Z") });
  const onOpen = jest.fn();
  const onOpenMatch = jest.fn();
  await render(<MyNextMatchCard onOpen={onOpen} onOpenMatch={onOpenMatch} />);
  expect(await screen.findByTestId("my-next-match-line")).toHaveTextContent("Löwen Rot · gegen Probe B · Mi 25. November · 20:00");
  expect(screen.getByTestId("my-next-match-tasks")).toHaveTextContent("2 offene Aufgaben in deinen Ligen");
  await fireEvent.press(screen.getByTestId("my-next-match"));
  expect(onOpenMatch).toHaveBeenCalledWith("m2");
  await fireEvent.press(screen.getByTestId("my-next-match-open"));
  expect(onOpen).toHaveBeenCalled();
});

test("Home ohne Liga oder bei einem älteren Server: keine Karte", async () => {
  mockGet.mockRejectedValue(new Error("404"));
  await render(<MyNextMatchCard onOpen={jest.fn()} onOpenMatch={jest.fn()} />);
  expect(screen.queryByTestId("my-next-match-card")).toBeNull();
});

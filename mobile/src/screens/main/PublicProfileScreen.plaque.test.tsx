import React from "react";
import { configure, fireEvent, render, screen, within } from "@testing-library/react-native";

// Die Plakette neben einem Namen ist Schmuck und für Vorleseprogramme versteckt - der Test sucht sie trotzdem.
configure({ defaultIncludeHiddenElements: true });
import { openTournaments, TournamentTab } from "./PublicProfileScreen";

// Spiel-Plakette (#1317, Web: PublicProfilePage.jsx): im Profil steht das Spiel eines Turniers als Plakette mit Namen in
// einer Pille - der Name wie `gameLabel` im Web, mit dem Hauptspiel bei einer Fassung. Ohne Spiel bleibt der Name als Text.

jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: null, refreshMe: jest.fn(async () => undefined) }) }));
jest.mock("../../live", () => ({ isGuestUser: (user: unknown) => !user }));
jest.mock("../../lib/api", () => ({
  api: { get: jest.fn(async () => ({ data: null })), post: jest.fn(), put: jest.fn(), delete: jest.fn() },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  resolveMediaUrl: (value: string) => value,
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("../../components/FriendButton", () => ({ FriendButton: () => null }));
jest.mock("../../components/ReportSheet", () => ({ ReportSheet: () => null }));
jest.mock("../../components/Honours", () => ({ HonoursCard: () => null, HonourList: () => null }));
jest.mock("../../seasons/SeasonFinds", () => ({ PublicSeasonFindsCard: () => null }));
jest.mock("../../seasons/SeasonStage", () => ({ SeasonBackdropSlot: () => null, appNamesSeason: () => true }));
jest.mock("../../seasons/anchors", () => ({ SeasonPerch: () => null }));
jest.mock("../../achievements/profile/AchievementsTab", () => ({ AchievementsTab: () => null }));
jest.mock("../../achievements/profile/PublicAchievements", () => ({ PinnedAwardsCard: () => null, PublicAchievementsTab: () => null }));
jest.mock("./profile/TournamentPath", () => ({ RecordCard: () => null }));
jest.mock("../../navigation/rootNavigation", () => ({ openTab: jest.fn(), openDetail: jest.fn(), navigateToUrl: () => false, targetFromUrl: () => null }));

const ITEMS = [
  { id: "t-mk", slug: "mk-cup", title: "Kart-Cup", start_date: "2026-11-12T18:00:00Z", status: "completed", game: { id: "mk8", name: "Mario Kart 8", short_name: "MK8", plaque_color: "#E60012", cover_url: "/uploads/mk8.jpg" } },
  { id: "t-ed", slug: "ed-cup", title: "Fassungs-Cup", start_date: "2026-11-13T18:00:00Z", status: "completed", game: { id: "fc26-pro", name: "Pro Clubs", kind: "edition", parent_game: { name: "EA FC 26" }, short_name: "FC26" } },
  { id: "t-alt", slug: "alt-cup", title: "Alter Cup", start_date: "2026-11-14T18:00:00Z", status: "completed", game_name: "Tetris" },
];

test("das Spiel steht als Plakette mit Namen in einer Pille statt als bloßer Text", async () => {
  const onOpen = jest.fn();
  await render(<TournamentTab items={ITEMS} onOpen={onOpen} />);
  const pill = screen.getByTestId("profile-tournament-game-t-mk");
  expect(pill.props.accessibilityLabel).toBe("Mario Kart 8");
  expect(within(pill).getByText("MK8")).toBeTruthy();
  expect(within(pill).getByText("Mario Kart 8")).toBeTruthy();
  await fireEvent.press(screen.getByText("Kart-Cup"));
  expect(onOpen).toHaveBeenCalledWith(ITEMS[0]);
});

test("eine Fassung trägt den Namen des Hauptspiels wie im Web; ohne Spiel bleibt der Text", async () => {
  await render(<TournamentTab items={ITEMS} onOpen={jest.fn()} />);
  expect(screen.getByTestId("profile-tournament-game-t-ed").props.accessibilityLabel).toBe("EA FC 26: Pro Clubs");
  expect(screen.queryByTestId("profile-tournament-game-t-alt")).toBeNull();
  expect(screen.getByText("Tetris")).toBeTruthy();
});

test("Weitere Teilnahmen: was schon als Referenz steht, kommt nicht doppelt - wie im Web", () => {
  // Referenzen zeigen auf Slug oder ID; der Rest bleibt mit Plakette darunter stehen.
  const rest = openTournaments(ITEMS, [{ target_id: "mk-cup" }, { target_id: "t-alt" }, { target_id: null }]);
  expect(rest.map((item) => item.id)).toEqual(["t-ed"]);
  expect(openTournaments(undefined, [])).toEqual([]);
});

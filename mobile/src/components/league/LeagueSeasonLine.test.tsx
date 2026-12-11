import React from "react";
import { render, screen } from "@testing-library/react-native";
import { LeagueSeasonLine } from "./LeagueSeasonLine";

// Saisonverlauf als Linie (#2590, Web: LeagueSeasonLine.jsx): Punkte je Season, Platz am Punkt, Rückzug grau, Vorlesetext mit allem;
// an der Teamseite je Co-Team eine Linie mit Legende, höchstens vier, der Rest als Satz.

jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const row = (team: string, number: number, level: number, rank: number | null, extra: Record<string, unknown> = {}) => ({
  season_id: `s${number}`, season_name: `Season ${number}`, closed_at: `2026-0${number}-01`, rank, of: 6, badge: { level }, display_name: team, ...extra,
});

test("Profil: eine Linie, Platz am Punkt, Meister und Rückzug im Vorlesetext", async () => {
  await render(<LeagueSeasonLine rows={[row("A", 1, 2, 3), row("A", 2, 2, null, { exit: "withdrawn" }), row("A", 3, 1, 1, { champion: true })]} testID="profile-season-line" />);
  expect(screen.getByText("Saisonverlauf")).toBeTruthy();
  expect(screen.getByTestId("profile-season-line-chart").props.accessibilityLabel).toBe(
    "Saisonverlauf: Season 1: Liga 2, Platz 3 von 6; Season 2: Liga 2, ausgetreten; Season 3: Liga 1, Platz 1 von 6, Meister");
  expect(screen.getByTestId("profile-season-line-point-0-0", { includeHiddenElements: true })).toBeTruthy();
  expect(screen.getByTestId("profile-season-line-exit-0-1", { includeHiddenElements: true })).toBeTruthy();
  expect(screen.queryByTestId("profile-season-line-legend")).toBeNull();
});

test("Teamseite: je Co-Team eine Linie, wer gerade spielt zuerst, höchstens vier", async () => {
  const rows = ["Eins", "Zwei", "Drei", "Vier", "Fünf"].flatMap((team, at) => [row(team, 1, at + 1, 1), row(team, 2, at + 1, 2)]);
  await render(<LeagueSeasonLine rows={rows} byTeam playing={["Fünf"]} testID="team-season-line" />);
  expect(screen.getByTestId("team-season-line-legend")).toHaveTextContent("FünfEinsZweiDrei");
  expect(screen.getByTestId("team-season-line-more")).toHaveTextContent("und 1 weiteres Co-Team");
  expect(screen.getByTestId("team-season-line-chart").props.accessibilityLabel).toMatch(/^Saisonverlauf: Fünf – Season 1: Liga 5, Platz 1 von 6; .*\. und 1 weiteres Co-Team$/);
});

test("unter zwei Seasons: nichts", async () => {
  await render(<LeagueSeasonLine rows={[row("A", 1, 1, 1)]} testID="leer" />);
  expect(screen.queryByTestId("leer")).toBeNull();
  await render(<LeagueSeasonLine rows={undefined} testID="leer" />);
  expect(screen.queryByTestId("leer")).toBeNull();
});

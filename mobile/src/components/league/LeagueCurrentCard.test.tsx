import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { LeagueCurrentCard } from "./LeagueCurrentCard";

// Aktuelle Ligen (#2590, Web: components/tls/league/LeagueCurrent.jsx): je Co-Team in einer laufenden Staffel Wappen, Liga N · Staffel,
// Name, Liga · Season, Platz, Zone und nächstes Spiel; Antippen öffnet die Ligaseite.

const mockOpen = jest.fn();
jest.mock("../../lib/openLink", () => ({ openLink: (...args: unknown[]) => mockOpen(...args) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const ROWS = [
  {
    registration_id: "r1", squad_name: "Löwen Rot", display_name: "Lena", league: { name: "CoD-Liga" }, season: { name: "Season 2" },
    division_label: "Liga 1", staffel: "A", badge: { level: 1, nickname: "Elite", champion: false }, link: "/liga/cod/season-2#staffel-a",
    rank: 2, of: 8, zone: "promotion", zone_label: "Aufstieg", next_match: { opponent: "Probe B", matchday: 5 },
  },
  {
    registration_id: "r2", squad_name: "Löwen Blau", league: { name: "CoD-Liga" }, season: { name: "Season 2" }, division_label: "Liga 3",
    staffel: null, staffel_label: "Liga 3 · Staffel C", badge: { level: 3 }, link: "/tournaments/cod-l3c", rank: null, of: 6,
    status_note: null, internal: true,
  },
];

test("Zeilen wie im Web, Antippen öffnet die Seite", async () => {
  await render(<LeagueCurrentCard rows={ROWS} testID="profile-league-current" />);
  expect(screen.getByText("Aktuelle Ligen")).toBeTruthy();
  expect(screen.getByTestId("profile-league-current-r1-label")).toHaveTextContent("Liga 1 · Elite · Staffel A");
  expect(screen.getByTestId("profile-league-current-r1-name")).toHaveTextContent("Löwen Rot");
  expect(screen.getByTestId("profile-league-current-r1-place")).toHaveTextContent("Platz 2 von 8");
  expect(screen.getByTestId("profile-league-current-r1-zone")).toHaveTextContent("Aufstieg");
  expect(screen.getByTestId("profile-league-current-r1-next")).toHaveTextContent("gegen Probe B · Spieltag 5");
  expect(screen.getByTestId("profile-league-current-r1-badge", { includeHiddenElements: true })).toBeTruthy();
  expect(screen.getByTestId("profile-league-current-r2-label")).toHaveTextContent("Liga 3 · Staffel C");
  expect(screen.getByTestId("profile-league-current-r2-place")).toHaveTextContent("Noch ohne Ergebnis · 6 Teams");
  expect(screen.getByTestId("profile-league-current-r2-internal")).toBeTruthy();
  expect(screen.queryByTestId("profile-league-current-r2-zone")).toBeNull();
  expect(screen.getByTestId("profile-league-current-r1").props.accessibilityLabel).toBe(
    "Liga 1 · Elite · Staffel A: Löwen Rot, CoD-Liga · Season 2, Platz 2 von 8, Aufstieg, Nächstes Spiel: gegen Probe B · Spieltag 5");
  await fireEvent.press(screen.getByTestId("profile-league-current-r1"));
  expect(mockOpen).toHaveBeenCalledWith("/liga/cod/season-2#staffel-a");
});

test("Teamseite: Titel „Liga“ und der Name nach Wahl; ohne Zeilen nichts", async () => {
  await render(<LeagueCurrentCard rows={ROWS.slice(0, 1)} title="Liga" nameOf={(row) => row.display_name || row.squad_name} testID="team-league" />);
  expect(screen.getByText("Liga")).toBeTruthy();
  expect(screen.getByTestId("team-league-r1-name")).toHaveTextContent("Lena");
  await render(<LeagueCurrentCard rows={[]} testID="leer" />);
  expect(screen.queryByTestId("leer")).toBeNull();
  await render(<LeagueCurrentCard rows={undefined} testID="leer" />);
  expect(screen.queryByTestId("leer")).toBeNull();
});

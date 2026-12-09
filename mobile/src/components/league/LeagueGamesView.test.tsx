import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { LeagueGamesView, LineupAmendClosed, LineupAmendForm } from "./LeagueGamesView";
import { lineupAmendClosed, type LeagueBlock } from "../../lib/leagueGames";

// Gespielte Maps und Aufstellung nachtragen in der App (#2590) - wie im Web (LeagueGamesView.jsx, MatchPage.jsx).

jest.mock("../MediaImage", () => ({ MediaImage: () => null }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const HOUR = 60 * 60 * 1000;
const later = new Date(Date.now() + 24 * HOUR).toISOString();
const earlier = new Date(Date.now() - 24 * HOUR).toISOString();

const roster = [{ id: "p1", name: "Leo" }, { id: "p2", name: "Mia" }, { id: "p3", name: "Tom" }];

function league(overrides: Partial<LeagueBlock> = {}): LeagueBlock {
  return {
    team_size: 2,
    best_of: 3,
    needed: 2,
    own_registration_id: "r1",
    sides: [{ registration_id: "r1", name: "Löwen" }, { registration_id: "r2", name: "Tiger" }],
    roster,
    lineups_missing: ["r1"],
    can_amend_lineup: true,
    amend_until: later,
    games: [
      { position: 1, map_name: "Rust", mode_label: "Hardpoint", winner_registration_id: "r1", scores: { r1: 250, r2: 180 },
        lineups: { r2: [{ id: "g1", name: "Gegner Eins" }, { id: "g2", name: "Gegner Zwei" }] } },
      { position: 2, map_name: "Nuketown", mode_label: "S&D", winner_registration_id: "r1", status: "replayed", replay_reason: "Serverabsturz",
        decision: "awarded", lineups: {} },
    ],
    not_played: [3],
    ...overrides,
  };
}

test("gespielte Maps: Name, Modus, Sieger, Punkte, Aufstellungen - die fehlende steht als Hinweis da", async () => {
  await render(<LeagueGamesView league={league()} />);
  expect(screen.getByTestId("league-games-1")).toHaveTextContent(/Map 1 · Hardpoint/);
  expect(screen.getByTestId("league-games-1")).toHaveTextContent(/Rust/);
  expect(screen.getByTestId("league-games-1-r1")).toHaveTextContent(/Löwen.*250.*Aufstellung fehlt noch/);
  expect(screen.getByTestId("league-games-1-r2")).toHaveTextContent(/Tiger.*180.*Gegner Eins, Gegner Zwei/);
  expect(screen.getByTestId("league-games-2-replayed")).toHaveTextContent("Wiederholt: Serverabsturz");
  expect(screen.getByTestId("league-games-2-awarded")).toBeTruthy();
  expect(screen.getByTestId("league-games-not-played")).toHaveTextContent("Map 3 nicht gespielt – die Serie war entschieden.");
});

test("ohne Maps keine Ansicht", async () => {
  await render(<LeagueGamesView league={league({ games: [] })} />);
  expect(screen.queryByTestId("league-games")).toBeNull();
});

test("Aufstellung nachtragen: je Map genau die Teamgröße, spätere Maps ziehen mit, an den Server geht je Map die Liste", async () => {
  const onSave = jest.fn().mockResolvedValue(true);
  await render(<LineupAmendForm league={league()} onSave={onSave} />);
  expect(screen.getByTestId("league-lineup-amend")).toHaveTextContent(/Eure Aufstellung fehlt noch/);
  await fireEvent.press(screen.getByTestId("league-amend-save"));
  expect(screen.getByTestId("league-amend-error")).toHaveTextContent("Map 1: bitte genau 2 Spieler aufstellen.");
  expect(onSave).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId("league-amend-lineup-1-p1"));
  await fireEvent.press(screen.getByTestId("league-amend-lineup-1-p2"));
  // Map 2 hatte dieselbe (leere) Aufstellung - sie zieht mit; dort einen Wechsel eintragen.
  await fireEvent.press(screen.getByTestId("league-amend-lineup-2-p2"));
  await fireEvent.press(screen.getByTestId("league-amend-lineup-2-p3"));
  await fireEvent.press(screen.getByTestId("league-amend-save"));
  expect(onSave).toHaveBeenCalledWith({ games: [{ position: 1, lineup: ["p1", "p2"] }, { position: 2, lineup: ["p1", "p3"] }] });
  expect(screen.queryByTestId("league-amend-error")).toBeNull();
});

test("Teilnehmerliste (Serie): mindestens die Vorgabe, an den Server geht die Liste einmal je Spiel", async () => {
  const onSave = jest.fn().mockResolvedValue(true);
  const series = league({ lineup_mode: "series", lineup_min_players: 2, participants: { r1: [], r2: [{ id: "g1", name: "Gegner Eins" }] } });
  await render(<LineupAmendForm league={series} onSave={onSave} />);
  expect(screen.getByTestId("league-lineup-amend")).toHaveTextContent(/Bitte noch eintragen, wer bei euch gespielt hat/);
  await fireEvent.press(screen.getByTestId("league-amend-participants-p1"));
  await fireEvent.press(screen.getByTestId("league-amend-save"));
  expect(screen.getByTestId("league-amend-error")).toHaveTextContent("Bitte mindestens 2 Personen ankreuzen, die gespielt haben.");
  await fireEvent.press(screen.getByTestId("league-amend-participants-p3"));
  await fireEvent.press(screen.getByTestId("league-amend-participants-p2"));
  await fireEvent.press(screen.getByTestId("league-amend-save"));
  expect(onSave).toHaveBeenCalledWith({ lineup: ["p1", "p3", "p2"] });
});

test("Serie: die Ansicht zeigt „Wer hat gespielt?“ statt Aufstellungen je Map", async () => {
  const series = league({ lineup_mode: "series", participants: { r2: [{ id: "g1", name: "Gegner Eins" }] } });
  await render(<LeagueGamesView league={series} />);
  expect(screen.getByTestId("league-participants-r1")).toHaveTextContent(/Teilnehmerliste fehlt noch/);
  expect(screen.getByTestId("league-participants-r2")).toHaveTextContent(/Gegner Eins/);
  expect(screen.getByTestId("league-games-1-r1")).not.toHaveTextContent(/Aufstellung fehlt/);
});

test("Solo-Liga: nichts nachzutragen", async () => {
  await render(<LineupAmendForm league={league({ auto_lineup: true })} onSave={jest.fn()} />);
  expect(screen.queryByTestId("league-lineup-amend")).toBeNull();
  expect(screen.queryByTestId("league-lineup-closed")).toBeNull();
});

test("nach der Frist: kein Formular, sondern der Weg über die Leitung - mit @leitung nur, wer den Matchchat schreibt", async () => {
  const closed = league({ can_amend_lineup: false, amend_until: earlier });
  const ask = jest.fn();
  await render(<LineupAmendForm league={closed} onSave={jest.fn()} onAskStaff={ask} />);
  expect(screen.queryByTestId("league-lineup-amend")).toBeNull();
  expect(screen.getByTestId("league-lineup-closed")).toHaveTextContent(/Frist zum Nachtragen ist vorbei/);
  await fireEvent.press(screen.getByTestId("league-lineup-closed-ask"));
  expect(ask).toHaveBeenCalled();
  await render(<LineupAmendClosed league={closed} />);
  expect(screen.queryByTestId("league-lineup-closed-ask")).toBeNull();
  expect(screen.getByTestId("league-lineup-closed")).toHaveTextContent(/das klären Captain oder Vertreter/);
});

test("ohne Recht und ohne abgelaufene Frist (z. B. fremdes Spiel): gar nichts", async () => {
  await render(<LineupAmendForm league={league({ can_amend_lineup: false, own_registration_id: null })} onSave={jest.fn()} />);
  expect(screen.queryByTestId("league-lineup-amend")).toBeNull();
  expect(screen.queryByTestId("league-lineup-closed")).toBeNull();
});

test("lineupAmendClosed: nur mit fehlender eigener Aufstellung, ohne Recht und nach der Frist", () => {
  const now = Date.now();
  expect(lineupAmendClosed(league({ can_amend_lineup: false, amend_until: earlier }), now)).toBe(true);
  expect(lineupAmendClosed(league({ can_amend_lineup: true, amend_until: earlier }), now)).toBe(false);
  expect(lineupAmendClosed(league({ can_amend_lineup: false, amend_until: later }), now)).toBe(false);
  expect(lineupAmendClosed(league({ can_amend_lineup: false, amend_until: earlier, lineups_missing: ["r2"] }), now)).toBe(false);
  expect(lineupAmendClosed(league({ can_amend_lineup: false, amend_until: null }), now)).toBe(false);
});

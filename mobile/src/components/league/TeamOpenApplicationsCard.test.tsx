import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { TeamOpenApplicationsCard } from "./TeamOpenApplicationsCard";
import { openSeasons, teamCanApply } from "../../lib/leagueOpenSeasons";
import type { ApplySquad } from "../../lib/leagueApply";

// „Offene Anmeldungen“ an der Teamseite (#2590): Die App hat keine Ligaseite. Seasons mit offenem Fenster kommen aus `/home` (`leagues`),
// ob ein Co-Team dieses Teams sich anmelden kann, sagt die Anmeldesicht der Season (`/leagues/<liga>/<season>/application`).

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({ api: { get: (...args: unknown[]) => mockGet(...args) } }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const OPEN = { id: "s3", title: "CoD-Liga · Season 3", apply_url: "/liga/cod/season-3/anmelden", application: { state: "open", closes_at: "2027-01-19T22:59:00Z" } };
const SOON = { id: "s4", title: "CoD-Liga · Season 4", apply_url: "/liga/cod/season-4/anmelden", application: { state: "upcoming", opens_at: "2027-02-01T08:00:00Z" } };
const SOLO = { id: "s5", title: "Solo · Season 1", apply_url: "/liga/solo/season-1/anmelden", application: { state: "open", participant_kind: "solo" } };
const VIEW = (squads: ApplySquad[]) => ({ application: { state: "open" }, season_problems: [], squads });

function serve(view: unknown, leagues: unknown[] = [OPEN, SOON, SOLO]) {
  mockGet.mockImplementation(async (path: string) => ({ data: path === "/home" ? { leagues } : view }));
}

beforeEach(() => jest.clearAllMocks());

test("openSeasons: nur offene Team-Ligen mit gültigem Weg", () => {
  expect(openSeasons([OPEN, SOON, SOLO, { ...OPEN, id: "x", apply_url: "/liga/../anmelden" }, null as never])).toEqual([
    { row: OPEN, target: { league: "cod", season: "season-3" } },
  ]);
  expect(openSeasons(undefined)).toEqual([]);
});

test("teamCanApply: nur Co-Teams dieses Teams zählen", () => {
  const view = VIEW([{ squad_id: "fremd", team_id: "t9", can_apply: true, state: "none" }, { squad_id: "s1", team_id: "t1", can_apply: true, state: "submitted" }]);
  expect(teamCanApply(view, "t1", ["s1"])).toBe(false);
  expect(teamCanApply(VIEW([{ squad_id: "s2", can_apply: true, state: "none" }]), "t1", ["s2"])).toBe(true);
  expect(teamCanApply({ ...VIEW([{ squad_id: "s2", team_id: "t1", can_apply: true, state: "none" }]), season_problems: ["zu"] }, "t1", ["s2"])).toBe(false);
});

test("offenes Fenster mit freiem Co-Team: Season mit Frist, Knopf öffnet die Schritte", async () => {
  serve(VIEW([{ squad_id: "s1", team_id: "t1", can_apply: true, state: "none" }]));
  const onApply = jest.fn();
  await render(<TeamOpenApplicationsCard teamId="t1" squadIds={["s1"]} enabled onApply={onApply} />);
  await waitFor(() => expect(screen.getByTestId("team-open-applications")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/leagues/cod/season-3/application");
  expect(mockGet).not.toHaveBeenCalledWith("/leagues/cod/season-4/application");
  expect(mockGet).not.toHaveBeenCalledWith("/leagues/solo/season-1/application");
  expect(screen.getByText("CoD-Liga · Season 3")).toBeTruthy();
  expect(screen.getByTestId("team-open-applications-window-s3").props.children).toMatch(/^Anmeldung offen bis /);
  await fireEvent.press(screen.getByTestId("team-open-applications-apply-s3"));
  expect(onApply).toHaveBeenCalledWith({ league: "cod", season: "season-3" });
});

test("kein freies Co-Team, nicht Mitglied oder kein offenes Fenster: kein Block", async () => {
  serve(VIEW([{ squad_id: "s1", team_id: "t1", can_apply: false, state: "none" }]));
  await render(<TeamOpenApplicationsCard teamId="t1" squadIds={["s1"]} enabled onApply={jest.fn()} />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/leagues/cod/season-3/application"));
  expect(screen.queryByTestId("team-open-applications")).toBeNull();

  mockGet.mockClear();
  await render(<TeamOpenApplicationsCard teamId="t1" squadIds={["s1"]} enabled={false} onApply={jest.fn()} />);
  expect(mockGet).not.toHaveBeenCalled();
  expect(screen.queryByTestId("team-open-applications")).toBeNull();

  serve(VIEW([{ squad_id: "s1", team_id: "t1", can_apply: true, state: "none" }]), [SOON]);
  await render(<TeamOpenApplicationsCard teamId="t1" squadIds={["s1"]} enabled onApply={jest.fn()} />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/home"));
  expect(mockGet).toHaveBeenCalledTimes(1);
  expect(screen.queryByTestId("team-open-applications")).toBeNull();
});

test("Fehler beim Laden: kein Block, die Teamseite bleibt", async () => {
  mockGet.mockRejectedValue(new Error("offline"));
  await render(<TeamOpenApplicationsCard teamId="t1" squadIds={["s1"]} enabled onApply={jest.fn()} />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/home"));
  expect(screen.queryByTestId("team-open-applications")).toBeNull();
});

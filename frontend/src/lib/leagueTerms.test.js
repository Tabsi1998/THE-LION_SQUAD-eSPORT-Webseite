// Begriffe je Teilnehmerart (S12, #1629 P4): eine Quelle für „Co-Team“, „Team“, „Captain“ und „Kader“ - in der Solo-Liga „Spieler“.
// Team-Ligen behalten ihre Wörter (Gegenprobe), die Solo-Sätze zum Startrecht sprechen die Person mit Du an (S9).
import { describe, expect, it } from "vitest";
import { countOf, entrantWords, kindOf, leagueTerms, upperFirst } from "./leagueParticipants";
import { declineText, declinedToast, rightLine } from "./leagueStartRights";
import { SEASON_SECTIONS, nextSteps, scheduleLines, sectionLabel } from "./leagueSeasonPage";
import { runAtTestClock } from "@/testClock";

runAtTestClock();

describe("leagueTerms", () => {
  it("reads the kind from a league, a staffel, an answer or the kind itself", () => {
    expect(kindOf({ participant_kind: "solo" })).toBe("solo");
    expect(kindOf({ league_context: { season_id: "s" }, team_mode: "solo" })).toBe("solo");
    expect(kindOf({ kind: "solo" })).toBe("solo");
    expect(kindOf({ league: { participant_kind: "solo" } })).toBe("solo");
    expect(kindOf("solo")).toBe("solo");
    // Ohne Angabe bleibt alles Team - wie vor #1629.
    expect(kindOf(null)).toBe("team");
    expect(kindOf({})).toBe("team");
    expect(kindOf({ league_context: { season_id: "s" }, team_mode: "team" })).toBe("team");
  });

  it("gives team leagues exactly their words and solo leagues players without captain and roster", () => {
    const team = leagueTerms({});
    expect(team.entry).toMatchObject({ one: "Co-Team", many: "Co-Teams", the: "das Co-Team" });
    expect(team.side).toMatchObject({ one: "Team", many: "Teams" });
    expect(team.captain.one).toBe("Captain");
    expect(team.roster).toBe("Kader");
    const solo = leagueTerms({ participant_kind: "solo" });
    expect(solo.entry).toMatchObject({ one: "Spieler", many: "Spieler", the: "der Spieler", it: "er" });
    expect(solo.side.many).toBe("Spieler");
    expect(solo.captain).toBeNull();
    expect(solo.roster).toBeNull();
  });

  it("says a whole sentence per kind - du in the solo league, the team sentence unchanged (#2815)", () => {
    expect(leagueTerms("team").say("Ihr seid bereit.", "Du bist bereit.")).toBe("Ihr seid bereit.");
    expect(leagueTerms({ participant_kind: "solo" }).say("Ihr seid bereit.", "Du bist bereit.")).toBe("Du bist bereit.");
    expect(leagueTerms(null).say("Ihr seid bereit.", "Du bist bereit.")).toBe("Ihr seid bereit.");
  });

  it("counts in the right number", () => {
    expect(countOf(1, leagueTerms("team").entry)).toBe("1 Co-Team");
    expect(countOf(3, leagueTerms("team").side)).toBe("3 Teams");
    expect(countOf(3, leagueTerms("solo").side)).toBe("3 Spieler");
    expect(upperFirst("der Spieler")).toBe("Der Spieler");
  });

  it("keeps the staffel words of P1", () => {
    expect(entrantWords({ league_context: {}, team_mode: "team" })).toMatchObject({ one: "Co-Team", none: "Noch kein Co-Team in dieser Staffel." });
    expect(entrantWords({ league_context: {}, team_mode: "solo" })).toMatchObject({ many: "Spieler", search: "Spieler suchen" });
  });
});

describe("league page in the words of the league (S12)", () => {
  const teams = SEASON_SECTIONS.find((row) => row.key === "teams");

  it("names the section and the steps after the kind", () => {
    expect(sectionLabel(teams, leagueTerms("solo"))).toBe("Spieler");
    expect(sectionLabel(teams, leagueTerms("team"))).toBe("Teams");
    expect(sectionLabel(teams, null)).toBe("Teams");
    expect(nextSteps({}, null, leagueTerms("solo")).find((step) => step.key === "split").text).toBe("Die Liga-Leitung teilt die Spieler in Ligen und Staffeln ein.");
    expect(nextSteps({}, null).find((step) => step.key === "split").text).toBe("Die Liga-Leitung teilt die Teams in Ligen und Staffeln ein.");
  });

  it("speaks of players and the home side in the schedule rules", () => {
    const season = { schedule_rules: { home_rule: true, home_rule_hours: 48, reschedule_max: 0 } };
    const solo = scheduleLines(season, leagueTerms("solo"));
    const team = scheduleLines(season);
    expect(solo[0].text).toMatch(/gilt, wenn sich die Spieler nicht einigen\.$/);
    expect(solo[1].text).toContain("auf den Vorschlag der Heimseite");
    expect(team[0].text).toMatch(/gilt, wenn sich die Teams nicht einigen\.$/);
    expect(team[1].text).toContain("auf den Vorschlag des Heimteams");
  });
});

describe("start right sentences for a person (S9)", () => {
  const carry = { division_label: "Liga 1", start_right: { state: "offered", accept_until: "2026-12-15T17:00:00+00:00",
    fills: { from_label: "Liga 2", own_open: true, rest_days: 3 } } };

  it("speaks to the person and leaves the team sentence as it was", () => {
    expect(rightLine(carry, { solo: true })).toContain("Deine Frist für Liga 2 ruht so lange.");
    expect(rightLine(carry, { solo: true })).toContain("Ohne Antwort bleibst du in Liga 2 und hast dort");
    expect(rightLine(carry)).toContain("Eure Frist für Liga 2 ruht so lange.");
    expect(rightLine(carry)).toContain("Ohne Antwort bleibt ihr in Liga 2 und habt dort");
  });

  it("asks before declining in the right voice", () => {
    expect(declineText(carry, { solo: true })).toBe(
      "Du bleibst in Liga 2 – das gilt zugleich als deine Zusage für Liga 2. Der Platz in Liga 1 geht an den nächsten Spieler, zurück geht das nicht.");
    expect(declineText(carry)).toBe(
      "Ihr bleibt in Liga 2 – das gilt zugleich als eure Zusage für Liga 2. Der Platz in Liga 1 geht an das nächste Team, zurück geht das nicht.");
    expect(declinedToast(carry.start_right)).toBe("Abgelehnt. Ihr bleibt in Liga 2 – das gilt als eure Zusage dort.");
    expect(declinedToast(carry.start_right, { solo: true })).toBe("Abgelehnt. Du bleibst in Liga 2 – das gilt als deine Zusage dort.");
  });
});

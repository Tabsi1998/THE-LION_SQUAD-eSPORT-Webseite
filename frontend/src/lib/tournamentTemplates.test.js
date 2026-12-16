import { describe, expect, it } from "vitest";
import {
  answersPayload, answersProblem, previewRows, stageLines, suggestedDeadline, suggestedGameId, templateFacts, templateId,
  templateSource, timingLines,
} from "./tournamentTemplates";

// Turnier aus Vorlage (#1658): Auswahl, Antworten und Vorschau.

describe("Quelle und Auswahl", () => {
  it("unterscheidet fertige, gespeicherte Vorlage und Kopie eines Turniers", () => {
    expect(templateSource({ kind: "builtin", key: "ko-vor-ort" })).toEqual({ kind: "builtin", key: "ko-vor-ort" });
    expect(templateSource({ kind: "saved", id: "v1" })).toEqual({ kind: "saved", key: "v1" });
    expect(templateSource({ kind: "tournament", id: "t1" })).toEqual({ kind: "tournament", key: "t1" });
    expect(templateId({ kind: "saved", id: "v1" })).toBe("saved:v1");
    expect(templateSource(null)).toBeNull();
  });

  it("schlägt für die Mario-Kart-Serie ein passendes Spiel vor - sonst keines", () => {
    const games = [{ id: "g1", name: "Rocket League" }, { id: "g2", name: "Mario Kart 8 Deluxe" }];
    expect(suggestedGameId({ game_hint: "mario kart" }, games)).toBe("g2");
    expect(suggestedGameId({ game_hint: "" }, games)).toBe("");
    expect(suggestedGameId({ game_hint: "tetris" }, games)).toBe("");
  });

  it("zeigt auf der Karte Format, Teilnahme, Austragung und mehrere Phasen", () => {
    expect(templateFacts({ settings: { format: "single_elim", event_mode: "local", max_participants: 16 }, stages: [{}] }))
      .toEqual(["K.-o.", "Solo", "Vor Ort", "bis 16"]);
    expect(templateFacts({ settings: { format: "league", team_mode: "team", team_size: 3 }, stages: [{}, {}] }))
      .toEqual(["Jeder gegen jeden – Hin- und Rückrunde", "Teams zu 3", "2 Phasen"]);
  });

  it("sagt die Zeiten der Vorlage als Abstand zum Beginn", () => {
    expect(timingLines({ check_in_opens_minutes: 60, duration_minutes: 240, registration_closes_minutes: 1440 }))
      .toEqual(["Check-in ab 1 Stunde vor Beginn", "Dauer 4 Stunden", "Anmeldeschluss 1 Tag vor Beginn"]);
    expect(timingLines({ duration_minutes: 8 * 7 * 24 * 60 })).toEqual(["Dauer 8 Wochen"]);
    expect(timingLines({})).toEqual([]);
  });
});

describe("Antworten", () => {
  it("schickt die Zeiten als Wiener Uhr in UTC und lässt Leeres weg", () => {
    const payload = answersPayload({ title: " Kart-Abend ", start_date: "2026-07-04T19:00", registration_open_until: "", location: " ", game_id: "g2" }, { needsGame: true });
    expect(payload).toEqual({ title: "Kart-Abend", start_date: "2026-07-04T17:00:00.000Z", game_id: "g2" });
    expect(answersPayload({ title: "X", game_id: "g2", event_id: "e1" })).toEqual({ title: "X", event_id: "e1" });
  });

  it("fragt nach Titel und Spiel und prüft den Anmeldeschluss gegen den Beginn", () => {
    expect(answersProblem({ title: "" })).toMatch(/Titel/);
    expect(answersProblem({ title: "X" }, { needsGame: true })).toMatch(/Spiel/);
    expect(answersProblem({ title: "X", start_date: "2026-07-04T19:00", registration_open_until: "2026-07-04T20:00" })).toMatch(/Anmeldeschluss/);
    expect(answersProblem({ title: "X", start_date: "2026-07-04T19:00", registration_open_until: "2026-07-03T19:00" })).toBe("");
  });

  it("rechnet den Anmeldeschluss der Vorlage in Wiener Uhr vor - auch über die Zeitumstellung", () => {
    expect(suggestedDeadline("2026-07-04T19:00", { registration_closes_minutes: 1440 })).toBe("2026-07-03T19:00");
    expect(suggestedDeadline("2026-10-25T19:00", { registration_closes_minutes: 1440 })).toBe("2026-10-24T20:00");
    expect(suggestedDeadline("", { registration_closes_minutes: 1440 })).toBe("");
    expect(suggestedDeadline("2026-07-04T19:00", {})).toBe("");
  });
});

describe("Vorschau", () => {
  it("zeigt die Einstellungen in Zeilen und lässt Leeres weg", () => {
    const rows = previewRows({
      game_name: "Mario Kart 8 Deluxe", event_title: "Vereins-LAN",
      tournament: { title: "Kart-Abend", format: "ffa_custom_bracket", team_mode: "solo", min_participants: 4, max_participants: 16, best_of: 4,
        event_mode: "local", result_entry_mode: "staff_only", schedule_mode: "fixed_by_staff", location: "Vereinslokal",
        start_date: "2026-07-04T17:00:00Z", visibility: "public", discord_registration: true },
    });
    const byLabel = Object.fromEntries(rows);
    expect(byLabel.Spiel).toBe("Mario Kart 8 Deluxe");
    expect(byLabel.Teilnahme).toBe("Solo, 4–16 Spieler");
    expect(byLabel["Best of"]).toBe("4");
    expect(byLabel.Austragung).toBe("Vor Ort");
    expect(byLabel.Beginn).toMatch(/^Sa 4\. Juli( 2026)? · 19:00$/);
    expect(byLabel.Status).toBe("Entwurf");
    expect(byLabel.Regeln).toBeUndefined();
    expect(byLabel.Spielwochen).toBeUndefined();
  });

  it("beschreibt die Phasen mit Laufgröße und wie viele weiterkommen", () => {
    expect(stageLines([
      { number: 1, name: "Vorläufe", stage_type: "ffa_custom_bracket", match_type: "ffa", settings: { match_size: 4, qualifiers_per_match: 2 } },
      { number: 2, name: "Finale", stage_type: "single_elimination", match_type: "duel", settings: {} },
    ])).toEqual(["1. Vorläufe – Mehrspieler freier Turnierbaum, 4 je Lauf, 2 kommen weiter", "2. Finale – K.-o."]);
  });
});

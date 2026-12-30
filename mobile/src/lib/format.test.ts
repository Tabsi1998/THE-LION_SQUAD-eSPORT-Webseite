import {
  continuesMessageGroup,
  formatChatTime,
  formatEventType,
  formatMemberSince,
  formatMembershipStatus,
  formatStatus,
  formatMembershipType,
  formatNewsCategory,
  formatRole,
  formatTeamMode,
  formatTournamentDisplay,
  formatTournamentFormat,
  formatWhen,
  normalizeEventType,
  placeParts,
} from "./format";

// Texte, die vorher roh aus der Datenbank kamen: "clubevening · Telfs · Telfs",
// News mit Kategorie "events", Chat-Nachrichten nur mit Datum (#211).

// Rohwerte II aus Build 59: "ffacustombracket", "community_user", "active (ordinary)" (#246).
describe("Turnierformat, Rolle, Mitgliedschaft", () => {
  test("Turnierformate heißen wie auf der Webseite, auch in alter Schreibweise", () => {
    expect(formatTournamentFormat("ffa_custom_bracket")).toBe("Mehrspieler freier Turnierbaum");
    expect(formatTournamentFormat("ffacustombracket")).toBe("Mehrspieler freier Turnierbaum");
    expect(formatTournamentFormat("singleelim")).toBe("K.-o.");
    expect(formatTournamentFormat("Single-Elimination")).toBe("K.-o.");
    expect(formatTournamentFormat("double_elim")).toBe("Doppel-K.-o.");
    expect(formatTournamentFormat("round_robin")).toBe("Jeder gegen jeden – einfach");
    expect(formatTournamentFormat("battle_royale")).toBe("Mehrspieler frei");
    expect(formatTournamentFormat("")).toBe("");
    expect(formatTournamentFormat("irgend_was")).toBe("Irgend was");
  });

  // #2173 (Web #2111, F1): „Liga“ als Turnierformat heißt wie im Web - nur eine Liga-Staffel heißt weiter „Liga“.
  test("das Format league heißt wie im Web, eine Liga-Staffel bleibt „Liga“", () => {
    expect(formatTournamentFormat("league")).toBe("Jeder gegen jeden – Hin- und Rückrunde");
    expect(formatTournamentDisplay({ format: "league" })).toBe("Jeder gegen jeden – Hin- und Rückrunde");
    expect(formatTournamentDisplay({ format: "league", league_context: { season_id: "s1" } })).toBe("Liga");
    expect(formatTournamentDisplay({ format: "league", format_label: "Eigene Liga" })).toBe("Eigene Liga");
    expect(formatTournamentDisplay({ format: "single_elim" })).toBe("K.-o.");
    expect(formatTournamentDisplay(null)).toBe("");
    // Zweite Quelle wie im Web (tournamentLabels.js): `format_display_name`.
    expect(formatTournamentDisplay({ format: "league", format_display_name: "Sommerliga" })).toBe("Sommerliga");
    expect(formatTournamentDisplay({ format: "league", format_label: null, format_display_name: "Sommerliga", league_context: {} })).toBe("Sommerliga");
  });

  test("Nutzerarten und Rollen als Begriff", () => {
    expect(formatRole("community_user")).toBe("Community");
    expect(formatRole("club_member")).toBe("Vereinsmitglied");
    expect(formatRole("superadmin")).toBe("Superadmin");
    expect(formatRole("player")).toBe("Spieler");
    expect(formatRole(null)).toBe("");
  });

  test("Mitgliedschaft als Begriff statt active (ordinary)", () => {
    expect(formatMembershipStatus("active")).toBe("Aktiv");
    expect(formatMembershipStatus("pending")).toBe("Beantragt");
    expect(formatMembershipType("ordinary")).toBe("Ordentliches Mitglied");
    expect(formatMembershipType("supporting")).toBe("Förderndes Mitglied");
    expect(formatMembershipType("")).toBe("");
  });
});

describe("Event-Typen", () => {
  test("bekannte Schlüssel bekommen den Begriff der Webseite", () => {
    expect(formatEventType("club_evening")).toBe("Vereinsabend");
    expect(formatEventType("lan_party")).toBe("LAN-Party");
    expect(formatEventType("expo")).toBe("Messe / Expo");
  });

  test("ältere Schreibweisen ohne Unterstrich landen beim richtigen Begriff", () => {
    expect(normalizeEventType("clubevening")).toBe("club_evening");
    expect(formatEventType("clubevening")).toBe("Vereinsabend");
    expect(formatEventType("LanParty")).toBe("LAN-Party");
  });

  test("der Standardtyp sagt nichts, Unbekanntes wird lesbar", () => {
    expect(formatEventType("general")).toBe("");
    expect(formatEventType("")).toBe("");
    expect(formatEventType("board_game_night")).toBe("Board game night");
  });
});

describe("News-Kategorien", () => {
  test("Kategorien auf Deutsch, Unbekanntes lesbar", () => {
    expect(formatNewsCategory("events")).toBe("Events");
    expect(formatNewsCategory("announcement")).toBe("Ankündigung");
    expect(formatNewsCategory("recap")).toBe("Rückblick");
    expect(formatNewsCategory("press_release")).toBe("Press release");
    expect(formatNewsCategory(null)).toBe("");
  });
});

describe("Ortsangaben", () => {
  test("Ort und Stadt nur einmal, wenn sie gleich sind", () => {
    expect(placeParts("Telfs", "Telfs")).toEqual(["Telfs"]);
    expect(placeParts("Vereinsheim", "Telfs")).toEqual(["Vereinsheim", "Telfs"]);
    expect(placeParts(" innsbruck ", "Innsbruck", "Österreich")).toEqual(["innsbruck", "Österreich"]);
    expect(placeParts(null, "", undefined)).toEqual([]);
  });
});

describe("Zeit im Chat", () => {
  const now = new Date("2026-09-15T18:30:00+02:00"); // 15.09.2026, 18:30 in Wien

  test("heute nur die Uhrzeit, gestern mit Hinweis, sonst Datum und Uhrzeit", () => {
    expect(formatChatTime("2026-09-15T14:05:00+02:00", now)).toBe("14:05");
    expect(formatChatTime("2026-09-14T23:59:00+02:00", now)).toBe("gestern 23:59");
    expect(formatChatTime("2026-05-20T09:00:00+02:00", now)).toBe("Mi 20. Mai · 09:00");
  });

  test("die Tage zählen in Wien: zehn nach Mitternacht ist schon heute", () => {
    expect(formatChatTime("2026-09-15T00:10:00+02:00", now)).toBe("00:10"); // in UTC noch der 14.
    expect(formatChatTime("2026-09-14T00:10:00+02:00", now)).toBe("gestern 00:10");
    expect(formatChatTime("2026-09-13T23:50:00+02:00", now)).toBe("So 13. September · 23:50");
    expect(formatChatTime("2026-09-16T00:10:00+02:00", now)).toBe("morgen 00:10");
  });

  test("ohne oder mit kaputtem Wert kommt nichts Erfundenes", () => {
    expect(formatChatTime(null, now)).toBe("");
    expect(formatChatTime("kein datum", now)).toBe("kein datum");
  });
});

describe("Nachrichten gruppieren", () => {
  const at = (minute: number) => new Date(2026, 8, 15, 10, minute).toISOString();

  test("kurz aufeinanderfolgende Nachrichten desselben Absenders teilen sich den Kopf", () => {
    expect(continuesMessageGroup({ user_id: "u-1", created_at: at(0) }, { user_id: "u-1", created_at: at(4) })).toBe(true);
    expect(continuesMessageGroup({ sender_id: "u-1", created_at: at(0) }, { sender_id: "u-1", created_at: at(5) })).toBe(true);
  });

  test("anderer Absender, zu große Pause oder fehlende Zeit: eigener Kopf", () => {
    expect(continuesMessageGroup({ user_id: "u-1", created_at: at(0) }, { user_id: "u-2", created_at: at(1) })).toBe(false);
    expect(continuesMessageGroup({ user_id: "u-1", created_at: at(0) }, { user_id: "u-1", created_at: at(6) })).toBe(false);
    expect(continuesMessageGroup({ user_id: "u-1" }, { user_id: "u-1", created_at: at(1) })).toBe(false);
    expect(continuesMessageGroup(null, { user_id: "u-1", created_at: at(1) })).toBe(false);
  });

  // #1049: Zeiten ohne Zone sind Wiener Uhr (asInstant), mit Zone gilt die Zone - auch gemischt und über Zonen hinweg.
  // Der CI-Rechner läuft in UTC; lokal zusätzlich mit $env:TZ="UTC" bzw. "America/Los_Angeles" (PowerShell) prüfen.
  test("ohne Zone gilt Wiener Uhr: gemischte Werte und mehrere Zonen", () => {
    const pair = (before: string, after: string) => continuesMessageGroup({ user_id: "u-1", created_at: before }, { user_id: "u-1", created_at: after });
    expect(pair("2026-10-07T14:00:00", "2026-10-07T14:04:00")).toBe(true);
    expect(pair("2026-10-07T14:00:00", "2026-10-07T12:03:00Z")).toBe(true);
    expect(pair("2026-10-07T12:00:00Z", "2026-10-07T14:04:00")).toBe(true);
    expect(pair("2026-10-07T14:00:00+02:00", "2026-10-07T07:03:00-05:00")).toBe(true);
    expect(pair("2026-01-15T14:00:00", "2026-01-15T13:04:00Z")).toBe(true);
    expect(pair("2026-10-07T14:00:00", "2026-10-07T14:00:00Z")).toBe(false);
    expect(pair("2026-10-07T12:03:00Z", "2026-10-07T14:00:00")).toBe(false);
    expect(pair("kein datum", "2026-10-07T14:00:00")).toBe(false);
  });
});

// Wann etwas ist (#1139): dieselbe Schreibweise wie die Website (frontend/src/lib/datetime.test.js → formatWhen).
test("formatWhen: heute, morgen, Wochentag mit Monat, Jahr nur außerhalb des laufenden - in Wiener Zeit", () => {
  const now = new Date("2026-05-20T10:00:00Z");
  expect(formatWhen("2026-05-23T16:00:00Z", { now })).toBe("Sa 23. Mai · 18:00");
  expect(formatWhen("2026-01-04T18:30:00Z", { now })).toBe("So 4. Jänner · 19:30");
  expect(formatWhen("2026-05-20T16:00:00Z", { now })).toBe("heute 18:00");
  expect(formatWhen("2026-05-21T16:00:00Z", { now })).toBe("morgen 18:00");
  expect(formatWhen("2026-05-20T22:01:00Z", { now })).toBe("morgen 00:01");
  expect(formatWhen("2025-05-23T16:00:00Z", { now })).toBe("Fr 23. Mai 2025 · 18:00");
  expect(formatWhen(null, { now, fallback: "Noch kein Termin" })).toBe("Noch kein Termin");
});

test("Ausgeschieden (#1553): ausgetreten und disqualifiziert auf Deutsch wie im Web (tournamentLabels.js)", () => {
  expect(formatStatus("withdrawn")).toBe("Ausgetreten");
  expect(formatStatus("disqualified")).toBe("Disqualifiziert");
  // Ein fertiger Text behält Namen und Großbuchstaben (#2597), ein Rohwert wird lesbar.
  expect(formatStatus("Plan A · noch offen")).toBe("Plan A · noch offen");
  expect(formatStatus("waiting_for_GP3")).toBe("Waiting for GP3");
});

// Nachzug #2173: der Teammodus heißt wie TEAM_MODE_LABELS im Web - kein „Squad“ oder „Duo“ mehr.
test("Teammodus wie im Web: Einzelspieler oder Team", () => {
  expect(formatTeamMode("solo")).toBe("Einzelspieler");
  expect(formatTeamMode(null)).toBe("Einzelspieler");
  expect(formatTeamMode("squad")).toBe("Team");
  expect(formatTeamMode("duo")).toBe("Team");
  expect(formatTeamMode("team")).toBe("Team");
  expect(formatTeamMode("mixed_mode")).toBe("mixed mode");
});

test("Mitglied seit: nur so genau, wie es bekannt ist - wie formatMemberSince im Web (#1307)", () => {
  expect(formatMemberSince("2023-01-01", "year")).toBe("2023");
  expect(formatMemberSince("2023-03-01", "month")).toBe("März 2023");
  expect(formatMemberSince("2023-03-01", "day")).toBe("Mi 1. März 2023");
  expect(formatMemberSince("2023-03-01")).toBe("Mi 1. März 2023");
  expect(formatMemberSince("")).toBe("–");
  expect(formatMemberSince("2023-02-30", "day")).toBe("2023-02-30");
});

const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder der Liga-Verwaltung (#2733, docs/handbuch/liga.md): Saisonabschluss, Eingang mit offenen Punkten, Eingang der Verfahren,
// Vorschau „Spiele nachtragen“ und die Weiterleitung eines alten Staffel-Links. Server nachgestellt, nur erfundene Namen.

test.beforeEach(async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  await page.emulateMedia({ reducedMotion: "reduce" });
});

const LEITUNG = { id: "admin-1", username: "leitung", display_name: "Leitung", role: "superadmin", areas: ["tournaments", "leagues"], mfa_enabled: true, auth_mfa_verified: true };
const RULES = { match_points: { win: 3, draw: 0, loss: 0 }, table_tiebreakers: ["head_to_head", "score_diff", "score_for", "lead_decision"],
  head_to_head_criteria: ["points", "score_diff", "score_for"], allow_draws: false, forfeit_score: "best_of", exit_rule: "all_for_opponents" };
const day = (offset) => new Date(Date.UTC(2026, 10, 10 + offset)).toISOString().slice(0, 10);
const CALENDAR = { weeks: Array.from({ length: 10 }, (_, index) => ({ number: index + 1, start_day: day(index * 7), end_day: day(index * 7 + 6), blocked: false })),
  blocked_weeks: [], active_weeks: 10, max_teams_per_staffel: 8, rounds_needed: 7, end_date: "2027-01-18T22:59:59+00:00" };
const GAME = { id: "g1", name: "Probe Shooter", slug: "probe-shooter",
  modes: [{ mode: "snd", label: "Suchen & Zerstören" }, { mode: "stellung", label: "Stellung" }, { mode: "kontrolle", label: "Kontrolle" }] };
const SEASON = {
  id: "s1", league_id: "l1", number: 1, name: "Season 1", slug: "season-1", start_date: "2026-11-09T23:00:00+00:00", weeks_total: 10,
  matchday_days: 7, default_match_weekday: 6, default_match_time: "20:00", round_robin_legs: 1, max_staffel_size: 8, best_of: 3, team_size: 4,
  min_squad_size: 3, max_squad_size: 50, game_mode_order: [], scoring_rules: RULES, result_confirm_hours: 48, lineup_amend_hours: 48,
  match_schedule_response_hours: 72, rules_text: "", visibility: "admins", status: "active", entry_policy: "all", application_waitlist: true,
  application_opens_at: "2026-10-31T23:00:00+00:00", application_closes_at: "2026-11-07T22:59:00+00:00", application_slots: 8,
  updated_at: "2026-11-02T10:00:00Z", blocked_periods: [],
};
const seasonPage = (capabilities, status = "active") => ({
  capabilities, league: { id: "l1", name: "Probe-Liga", slug: "probe-liga", accent_color: null }, season: { ...SEASON, status }, game: GAME,
  calendar: CALENDAR, library: [], map_pool: null, default_pool: null, look: { emblem_url: null },
  divisions: [{ id: "d1", level: 1, overrides: {}, label: "Liga 1", status: "active", calendar: CALENDAR,
    settings: { best_of: 3, team_size: 4, min_squad_size: 3, max_staffel_size: 8, scoring_rules: RULES },
    staffeln: [{ tournament_id: "t1", staffel: "A", status: "live", participant_count: 4, max_participants: 8 }] }],
});
const ALL = ["manage", "season", "applications", "roster", "matches", "results", "disputes", "sanctions", "rules"];

/** Antworten der Season-Seite: was nicht dabei ist, bleibt leer (grundServer). */
async function seasonServer(page, bodies) {
  const json = await grundServer(page, LEITUNG);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/api/changes**", (route) => route.abort());
  const base = {
    "/admin/leagues/seasons/s1/desk": { season: { id: "s1" }, groups: [], total: 0, mine: 0, can_broadcast: true },
    "/admin/leagues/seasons/s1/desk/log": { items: [], page: 1, pages: 1, total: 0 },
    "/admin/leagues/seasons/s1/roster": { fields: [], rules: {}, squads: [], season: {} },
    "/admin/leagues/seasons/s1/map-pool/versions": { versions: [] },
    ...bodies,
  };
  for (const [where, body] of Object.entries(base)) await page.route(`**/api${where}`, json(body));
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

// --- Saisonabschluss (F.1): Staffel A mit offenen Punkten, B bereit, C abgeschlossen mit Verlauf -------------------------------
const TEAMS = ["Nordlicht · Nordlicht A", "Sturmfalken · Falken Rot", "Eisbären · Eisbären B", "Wüstenfüchse · Füchse A"];
const row = (index, rank, won, lost, mapsFor, mapsAgainst, form, extra = {}) => ({ registration_id: `r${index}`, display_name: TEAMS[index - 1], team_id: `team-${index}`,
  rank, played: won + lost, won, drawn: 0, lost, score_for: mapsFor, score_against: mapsAgainst, score_diff: mapsFor - mapsAgainst, points: won * 3, form,
  previous_rank: null, forfeit_won: 0, forfeit_lost: 0, deducted_points: 0, exit: null, tiebreak: null, lead_decision: null, contested: 0, ...extra });
const ROWS = [row(1, 1, 3, 0, 6, 1, ["W", "W", "W"]), row(2, 2, 2, 1, 5, 3, ["L", "W", "W"]), row(3, 3, 1, 2, 3, 5, ["L", "L", "W"]), row(4, 4, 0, 3, 1, 6, ["L", "L", "L"])];
const DECISION = { id: "d1", reason: "Am 10.01. mit 2:1 gewonnen", method: "playoff", decided_at: "2027-01-10T20:00:00+00:00" };
const TIED = [row(1, 1, 2, 0, 4, 1, ["W", "W"]), row(2, 1, 2, 0, 4, 1, ["W", "W"]), row(3, 3, 0, 2, 1, 4, ["L", "L"]), row(4, 3, 0, 2, 1, 4, ["L", "L"])];
const DECIDED = [row(1, 1, 2, 0, 4, 1, ["W", "W"], { tiebreak: "lead_decision", lead_decision: DECISION }),
  row(2, 2, 2, 0, 4, 1, ["W", "W"], { tiebreak: "lead_decision", lead_decision: DECISION }),
  row(3, 3, 1, 2, 3, 4, ["L", "L", "W"]), row(4, 4, 0, 3, 1, 6, ["L", "L", "L"])];
const TABLE_RULES = { allow_draws: false, tiebreakers: RULES.table_tiebreakers, match_points: RULES.match_points, match_points_mode: "result" };
const FINAL = { id: "f2", version: 2, closed_at: "2027-01-12T19:30:00+00:00", closed_by_name: "Zweite Leitung", rules_label: "Fassung 1.2",
  champion: { registration_id: "r1", display_name: TEAMS[0], team_id: "team-1" },
  decisions: [{ names: [TEAMS[0], TEAMS[1]], reason: DECISION.reason, method: "playoff", method_label: "Entscheidungsspiel" }] };
const HISTORY = [
  { id: "f2", version: 2, active: true, closed_at: "2027-01-12T19:30:00+00:00", closed_by_name: "Zweite Leitung", reopened_at: null, champion: TEAMS[0], teams: 4, rules_label: "Fassung 1.2" },
  { id: "f1", version: 1, active: false, closed_at: "2027-01-09T18:00:00+00:00", closed_by_name: "Erste Leitung", reopened_at: "2027-01-10T09:15:00+00:00",
    reopened_by_name: "Zweite Leitung", reopen_reason: "Ergebnis von Spieltag 2 war vertauscht eingetragen", champion: TEAMS[1], teams: 4, rules_label: "Fassung 1.2" },
];
const staffel = (letter, extra) => ({ tournament_id: `t${letter}`, title: `Probe-Liga · Season 1 · Liga 1 · Staffel ${letter}`, slug: `probe-${letter.toLowerCase()}`, staffel: letter,
  division_label: "Liga 1", status: "live", champion_place: true, own_team: false, history: [], closed: false, final: null, standings: ROWS, table_rules: TABLE_RULES,
  blockers: [], ties: [], can_decide: true, champion: { registration_id: "r1", display_name: TEAMS[0] }, can_close: true, closed_by_me: false, can_reopen: false, ...extra });
const CLOSING = { season: { id: "s1", name: "Season 1", status: "active", closed: false }, can_act: true, superadmin: false, responsible: "„Season konfigurieren“",
  methods: { playoff: "Entscheidungsspiel", lot: "Los", lead: "Entscheid der Leitung" },
  staffeln: [
    staffel("A", { can_close: false, champion: null, standings: TIED,
      ties: [{ rank: 1, registration_ids: ["r1", "r2"], names: [TEAMS[0], TEAMS[1]], points: 6, own_team: false }],
      blockers: [
        { code: "open_matches", label: "Offene Spiele", count: 1, text: "Jedes Spiel braucht ein Ergebnis oder eine Entscheidung der Leitung (Ergebnis eintragen, kampflos werten, absagen).",
          items: [{ text: `Spieltag 3: ${TEAMS[2]} – ${TEAMS[3]}`, url: "/matches/m9" }] },
        { code: "procedures", label: "Offene Verfahren", count: 1, text: "Beanstandung, Protest oder Einspruch sind noch nicht entschieden.",
          items: [{ text: `Protest · Spieltag 2: ${TEAMS[0]} – ${TEAMS[2]}`, url: "/matches/m4#verfahren-p1" }] },
        { code: "deadlines", label: "Laufende Fristen", count: 1, text: "Solange eine Protest- oder Einspruchsfrist läuft, kann sich das Ergebnis noch ändern.",
          items: [{ text: `Protestfrist · Spieltag 2: ${TEAMS[1]} – ${TEAMS[3]}`, url: "/matches/m8", until: "2027-01-14T19:00:00+00:00" }] },
        { code: "champion_tie", label: "Gleichstand auf Platz 1", count: 1,
          text: "Der Meister steht nicht fest: Vor dem Abschluss braucht es einen begründeten Entscheid (Entscheidungsspiel, Los oder Leitung).",
          items: [{ text: `${TEAMS[0]} – ${TEAMS[1]}`, url: "/admin/leagues/seasons/s1#abschluss" }] },
      ] }),
    staffel("B", {}),
    staffel("C", { closed: true, status: "completed", final: FINAL, history: HISTORY, standings: DECIDED, can_close: false, can_reopen: true }),
  ] };

test("Saisonabschluss: Staffel mit offenen Punkten, bereit und abgeschlossen", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2027-01-13T10:00:00Z"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await seasonServer(page, { "/admin/leagues/seasons/s1": seasonPage(ALL), "/admin/leagues/seasons/s1/closing": CLOSING });
  await page.goto("/admin/leagues/seasons/s1#abschluss");
  const panel = page.getByTestId("season-close");
  await expect(panel.getByTestId("close-state-tA")).toHaveText("4 offen");
  await expect(panel.getByTestId("close-state-tB")).toHaveText("Bereit zum Abschluss");
  await expect(panel.getByTestId("close-history-tC")).toContainText("Ergebnis von Spieltag 2 war vertauscht eingetragen");
  await noSideScroll(page);
  await dokuBild(panel, "docs/assets/liga/abschluss-cockpit-pc.png");
});

// --- Eingang der Anmeldungen mit „Offene Punkte“ (#2313) -----------------------------------------------------------------------
const APPLICATION = {
  id: "a1", status: "submitted", squad_id: "sq1", team_id: "tm1", display_name: "Loewen · Rudel Alpha", submitted_at: "2026-11-09T18:00:00+00:00",
  applied_by_name: "Mila Mustermann", rules_version: 2, rules_at: "2026-11-09T18:00:00+00:00", privacy_at: "2026-11-09T18:00:00+00:00", member_count: 5,
  captain_name: "Mila Mustermann", vice_name: "Tom Beispiel", problems: [],
  shortfall: "Nur 2 von 5 Spielern sind spielberechtigt, die Season verlangt mindestens 3. Bis zum ersten Spiel im Profil nachtragen – sonst kann das Team nicht einchecken.",
  warnings: ["Ida Beispiel: Activision-ID fehlt im Profil.", "Jonas Probe: Geburtsdatum fehlt. Die Person trägt es im eigenen Profil ein.",
    "Tom Beispiel: Diese Season ist nur für PC – angegeben ist PlayStation."],
  shared_with: [], own_team: false, history: [{ status: "submitted", at: "2026-11-09T18:00:00+00:00", by_name: "Mila Mustermann" }],
};
const INBOX = {
  configured: true, window: "open", stats: { slots: 8, taken: 2, free: 6, open: 2, waiting: 0, unassigned: 0, full: false },
  divisions: [{ id: "d1", label: "Liga 1", staffeln: [{ tournament_id: "t1", staffel: "A", participant_count: 2, max_participants: 8 }] }],
  items: [APPLICATION, { ...APPLICATION, id: "a2", squad_id: "sq2", team_id: "tm2", display_name: "Falken · Horst", applied_by_name: "Falke Eins",
    captain_name: "Falke Eins", vice_name: "Falke Zwei", shortfall: null, warnings: [], history: [{ status: "submitted", at: "2026-11-09T18:00:00+00:00", by_name: "Falke Eins" }] }],
};

test("Eingang der Anmeldungen: offene Punkte halten das Annehmen nicht auf", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-11-10T10:00:00Z"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await seasonServer(page, { "/admin/leagues/seasons/s1": seasonPage(["applications"], "draft"), "/admin/leagues/seasons/s1/applications": INBOX });
  await page.goto("/admin/leagues/seasons/s1#anmeldungen");
  const inbox = page.getByTestId("season-applications");
  await expect(page.getByTestId("application-open-points-a1")).toContainText("Offene Punkte · 3 Spieler");
  await expect(page.getByTestId("application-open-points-a2")).toHaveCount(0);
  await expect(page.getByTestId("application-accept-a1")).toBeEnabled();
  await noSideScroll(page);
  await dokuBild(inbox, "docs/assets/liga/liga-eingang-offene-punkte-1440.png");
});

// --- Reiter Proteste: Eingang der Verfahren (E.2) ------------------------------------------------------------------------------
const PROTEST_VALUES = {
  protest_hours: 48, statement_hours: 48, protest_target_hours: 72, protest_escalate_hours: 24, appeal_hours: 48, moss_upload_hours: 24, evidence_keep_days: 30, contested_result_mode: "counts",
  protest_reasons: [["wrong_result", "Falsches Ergebnis"], ["rule_violation", "Regelverstoß"], ["equipment", "Ausrüstung", true], ["technical", "Technik"], ["other", "Sonstiges"]]
    .map(([key, label, ask]) => ({ key, label, ask_notified: Boolean(ask) })),
};
const NOW = new Date("2026-11-10T13:00:00Z");
const PROCEDURES = { open: 2, items: [
  { id: "p1", match_id: "m1", staffel: "Probe-Liga Season 1 · Liga 1 · Staffel A", sides: ["Rudel Alpha mit langem Namen", "Horst der Falken"], side_name: "Horst der Falken",
    kind_label: "Protest", reason_label: "Falsches Ergebnis", state: "open", conflict: false, assignee: { name: "Leitung" }, target_at: new Date(NOW.getTime() + 29 * 3600 * 1000).toISOString() },
  { id: "p2", match_id: "m2", staffel: "Probe-Liga Season 1 · Liga 1 · Staffel A", sides: ["Rudel Beta", "Horst der Falken"], kind_label: "Beanstandung", state: "open", conflict: true },
  { id: "p3", match_id: "m3", staffel: "Probe-Liga Season 1 · Liga 1 · Staffel A", sides: ["Rudel Alpha mit langem Namen", "Nordlichter"], side_name: "Nordlichter",
    kind_label: "Einspruch", state: "decided", conflict: false, resolved_at: "2026-11-09T18:30:00Z" },
] };

test("Reiter Proteste: Eingang der Verfahren mit Stand, Zuständigem und Sprung zum Spiel", async ({ page }) => {
  await page.clock.setFixedTime(NOW);
  await page.setViewportSize({ width: 1440, height: 900 });
  await seasonServer(page, {
    "/admin/leagues/seasons/s1": seasonPage(ALL),
    "/admin/leagues/seasons/s1/protest-settings": { settings: PROTEST_VALUES, active: true, defaults: PROTEST_VALUES, limits: {}, reasons_max: 20,
      fixed_reasons: ["wrong_result", "rule_violation", "technical", "other"], staffeln: 1 },
    "/admin/leagues/seasons/s1/procedures": PROCEDURES,
  });
  await page.goto("/admin/leagues/seasons/s1#proteste");
  await expect(page.getByTestId("season-tab-proteste")).toHaveAttribute("aria-selected", "true");
  const panel = page.getByTestId("season-panel-proteste");
  await expect(panel).toContainText("Protest · Falsches Ergebnis");
  await expect(panel).toContainText("Beanstandung");
  await expect(panel).toContainText("Einspruch");
  await expect(panel.getByTestId("season-protest-settings")).toBeVisible();
  await noSideScroll(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await dokuBild(page, "docs/assets/liga/protest-eingang-1440.png");
});

// --- Nachmeldung: Vorschau „Spiele nachtragen“ (#2422) --------------------------------------------------------------------------
const LATE = { registration_id: "r9", tournament_id: "t1", name: "Blitzmarder · Blitzmarder Co", staffel: "A", state: "open", from_week: 3, active: true, created: 0, missing: 0 };
const PREVIEW = {
  from_week: 3, legs: 1, fingerprint: "probe", own_team: false, superadmin: true, notes: [],
  pairings: [
    { matchday: 3, week: 3, opponent_id: "r2", kind: "bye", reason: "Steinböcke · Steinböcke Co hat in dieser Woche spielfrei.",
      home_name: "Blitzmarder · Blitzmarder Co", away_name: "Steinböcke · Steinböcke Co", default_at: "2026-11-22T19:00:00Z" },
    { matchday: 4, week: 4, opponent_id: "r3", kind: "reserve", reason: "Reservewoche nach dem letzten Spieltag.",
      home_name: "Donnerdachse · Donnerdachse Co", away_name: "Blitzmarder · Blitzmarder Co", default_at: "2026-11-29T19:00:00Z" },
  ],
  missing: [{ opponent_id: "r4", text: "Gegen Schattenraben · Schattenraben Co kein Spiel mehr möglich." }],
};

test("Nachmeldung: Vorschau mit zwei Paarungen und einem Spiel, das entfällt", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-11-18T10:00:00Z"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await seasonServer(page, {
    "/admin/leagues/seasons/s1": seasonPage(ALL),
    "/admin/leagues/seasons/s1/applications": { ...INBOX, items: [] },
    "/admin/leagues/seasons/s1/late-entries": { items: [LATE] },
    "/admin/leagues/staffeln/t1/late-entries/r9": PREVIEW,
  });
  await page.goto("/admin/leagues/seasons/s1#nachmeldungen");
  await expect(page.getByTestId("late-entry-r9")).toContainText("ab Woche 3");
  await page.getByTestId("late-entry-open-r9").click();
  const sheet = page.getByTestId("late-entry-sheet");
  await expect(sheet.getByTestId("late-entry-pairings")).toContainText("Woche 3");
  await expect(sheet.getByTestId("late-entry-pairings")).toContainText("Woche 4");
  await expect(sheet.getByTestId("late-entry-missing")).toContainText("kein Spiel mehr möglich.");
  await expect(sheet.getByTestId("late-entry-confirm")).toHaveText("2 Spiele anlegen");
  await noSideScroll(page);
  await dokuBild(page, "docs/assets/liga/nachmeldung-vorschau-1440.png");
});

// --- Alter Link einer Staffel: /admin/tournaments/<id>?tab=participants landet im Reiter Teilnehmer (#2262) ----------------------
const STAFFEL_CAPS = ["applications", "manage", "matches", "results", "roster", "sanctions", "season"];
const STAFFEL = {
  id: "t1", slug: "probe-liga-season-1-liga-1-a", title: "Probe-Liga Season 1 · Liga 1 · Staffel A", status: "draft",
  format: "league", team_mode: "team", team_size: 4, min_participants: 2, max_participants: 8, best_of: 3, game_id: "g1",
  start_date: "2026-11-09T23:00:00+00:00", matchday_days: 7, default_match_weekday: 6, default_match_time: "20:00",
  league_context: { league_id: "l1", season_id: "s1", division_id: "d1", staffel: "A" },
  league_links: { league_name: "Probe-Liga", season_name: "Season 1", division_label: "Liga 1", staffel: "A", league_id: "l1",
    season_admin_path: "/admin/leagues/seasons/s1", public_path: "/liga/probe-liga/season-1", staffel_admin_path: "/admin/leagues/staffeln/t1" },
  league_capabilities: STAFFEL_CAPS, can_edit_staffel: true, can_manage_participants: true, can_manage_structure: true, can_use_staff_tools: true,
};

test("Alter Staffel-Link am Handy: landet im Reiter Teilnehmer der Staffel-Seite", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-11-02T10:00:00Z"));
  await page.setViewportSize({ width: 390, height: 844 });
  const json = await grundServer(page, { id: "lead-1", username: "ligaleitung", display_name: "Ligaleitung", role: "user", areas: ["leagues"], mfa_enabled: true, auth_mfa_verified: true });
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const where of ["partners", "events**", "tournaments/t1/matches-v2"]) await page.route(`**/api/${where}`, json([]));
  await page.route("**/api/admin/my-leagues**", json({ leagues: [{ id: "l1", capabilities: STAFFEL_CAPS }] }));
  await page.route("**/api/tournaments/t1/registrations", json([
    { id: "r1", status: "approved", display_name: "Nebelwölfe · Rudel", team_id: "tm1", squad_id: "sq1" },
    { id: "r2", status: "approved", display_name: "Sturmfalken · Horst", team_id: "tm2", squad_id: "sq2" },
  ]));
  await page.route("**/api/admin/leagues/seasons/s1/sanctions", json({ items: [] }));
  await page.route(/\/api\/tournaments\/t1(\?.*)?$/, json(STAFFEL));
  await page.goto("/admin/tournaments/t1?tab=participants");
  await expect(page).toHaveURL(/\/admin\/leagues\/staffeln\/t1#teilnehmer$/);
  await expect(page.getByTestId("staffel-title")).toContainText("Liga 1 · Staffel A");
  await expect(page.getByTestId("staffel-tab-teilnehmer")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText("Nebelwölfe · Rudel").filter({ visible: true }).first()).toBeVisible();
  await noSideScroll(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await dokuBild(page, "docs/assets/liga/staffel-weiterleitung-390.png");
});

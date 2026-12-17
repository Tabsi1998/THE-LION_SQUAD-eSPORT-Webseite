const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder fürs Handbuch Turniere (#2733): die Rangliste im Schweizer System mit Erklärung zur Punktgleichheit
// (wie e2e/tournament-swiss-tiebreak.spec.js) und das Liga-Meldeformular mit Ergebnisregel je Map
// (wie e2e/league-result-rules.spec.js). Die API ist nachgestellt, alle Namen sind erfunden.

const SWISS = {
  id: "t-swiss", slug: "nebel-open", title: "Nebel Open", status: "live", format: "swiss", team_mode: "solo",
  swiss_settings: { end_rule: "rounds", rounds: 3, top_n: 4, wins_to_advance: 3, losses_to_exit: 3, auto_next_round: true,
    tiebreakers: ["median_buchholz", "buchholz", "head_to_head", "wins"] },
};
const swissRow = (name, rank, points, won, lost, buchholz, median, extra = {}) => ({ registration_id: `r-${rank}`, display_name: name, rank,
  played: 3, won, drawn: 0, lost, points, buchholz, median_buchholz: median, form: [], ...extra });
const SWISS_ROWS = [
  swissRow("Nordlicht", 1, 3, 3, 0, 4, 2, { swiss_status: "advanced", form: ["W", "W", "W"] }),
  swissRow("Steinbock", 2, 2, 2, 1, 6, 2, { swiss_status: "advanced", tiebreak: "median_buchholz", form: ["W", "W", "L"] }),
  swissRow("Eisfuchs", 3, 2, 2, 1, 5, 1, { swiss_status: "advanced", tiebreak: "buchholz", form: ["W", "L", "W"] }),
  swissRow("Morgenstern", 4, 2, 2, 1, 3, 1, { swiss_status: "advanced", tiebreak: "buchholz", form: ["W", "L", "W"] }),
  swissRow("Flusskiesel", 5, 1, 1, 2, 5, 2, { tiebreak: "median_buchholz", form: ["L", "W", "L"] }),
  swissRow("xX_Nebelwolf_Xx.Rudel", 6, 1, 1, 2, 4, 1, { tiebreak: "buchholz", form: ["L", "L", "W"] }),
  swissRow("Dachsbau", 7, 1, 1, 2, 3, 1, { tiebreak: "buchholz", form: ["L", "W", "L"] }),
  swissRow("Kranich", 8, 0, 0, 3, 6, 2, { form: ["L", "L", "L"] }),
];

const SIDES = [{ registration_id: "a", name: "Loewen Langername · Rudel Alpha" }, { registration_id: "b", name: "Falken mit sehr langem Namen · Horst" }];
const LEAGUE = {
  best_of: 3, needed: 2, team_size: 1, mode_order: ["stellung", "suchen"], sides: SIDES, own_registration_id: "a",
  pool: { modes: [
    { mode: "stellung", label: "Stellung", maps: [{ map_id: "hafen", name: "Hafenkante" }, { map_id: "nebel", name: "Nebelwerk am Fluss" }] },
    { mode: "suchen", label: "Suchen & Zerstören", maps: [{ map_id: "turm", name: "Turm" }, { map_id: "nebel", name: "Nebelwerk am Fluss" }] },
  ] },
  roster: [{ id: "u1", name: "Mila Mustermann" }], rosters: {}, games: [], lineups_missing: [], own_games: [], proposal_games: [],
  can_amend_lineup: false, not_played: [],
  result_rules: { stellung: { kind: "score", target: 250, time_limit_minutes: 10 }, suchen: { kind: "rounds", target: 6, round_limit: 11 } },
  scores_required: true,
};
const MATCH_PAGE = {
  tournament: { id: "t1", slug: "probe-liga-a", title: "Probe-Liga Season 1 · Liga 1 · Staffel A" },
  participants: [{ slot: 1, status: "filled", registration_id: "a", display_name: SIDES[0].name }, { slot: 2, status: "filled", registration_id: "b", display_name: SIDES[1].name }],
  matchday_label: "Spieltag 1", schedule_proposals: [], collection: "matches_v2", can_act: true, can_report_score: true, can_player_report_result: true,
  can_submit_result: false, can_staff_submit_result: false, can_propose_schedule: false, can_manage_schedule: false, can_dispute: false, can_forfeit: false,
  allows_draw: false, event_mode: "online", result_entry_mode: "player_confirmed", schedule_mode: "player_proposal", acting_registration_id: "a",
  match: { id: "m1", match_key: "L1", status: "in_progress", slots: [{ slot: 1, registration_id: "a" }, { slot: 2, registration_id: "b" }] },
  league: LEAGUE, report_state: { status: "open" },
};

test.describe("Doku-Bilder: Turniere und Liga", () => {
  test.beforeEach(({ page: _page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  });

  test("Rangliste im Schweizer System: Gleichstand erklärt", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1200 });
    const json = await grundServer(page);
    await page.route(/\/api\/tournaments\/[^/]+\/(bracket|matchdays|planning-check)$/, json({}));
    await page.route("**/api/tournaments/nebel-open", json(SWISS));
    await page.route("**/api/tournaments/t-swiss", json(SWISS));
    await page.route("**/api/tournaments/t-swiss/standings", json(SWISS_ROWS));
    await page.goto("/tournaments/nebel-open/standings");
    const rules = page.getByTestId("standings-rules");
    await expect(rules).toContainText("Gespielt werden 3 Runden. Die besten 4 kommen weiter.");
    await expect(rules).toContainText("Reihenfolge: Punkte → Median-Buchholz → Buchholz → Direkter Vergleich → Mehr Siege");
    await expect(page.getByTestId("standing-notes-r-2")).toContainText("Median-Buchholz");
    // Die Punkte zählen beim ersten Sichtbarwerden hoch - erst am Ziel stimmt das Bild.
    await expect(page.getByTestId("standing-row-r-1").locator("td[data-col='points']")).toHaveText("3");
    await expect(page.getByTestId("standing-row-r-2").locator("td[data-col='points']")).toHaveText("2");
    const area = page.getByRole("heading", { level: 1, name: /Rangliste/i }).locator("xpath=ancestor::div[contains(@class, 'max-w-4xl')][1]");
    await expect(area).toContainText("Kranich");
    await dokuBild(area, "docs/handbuch/bilder/turnier-tabelle-gleichstand.png");
  });

  test("Liga-Meldeformular: Ergebnisregel je Map, Prüfung vor dem Absenden", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 900 });
    const json = await grundServer(page, { id: "u1", username: "mila", display_name: "Mila Mustermann", role: "player" });
    await page.route("**/api/matches/m1/page", json(MATCH_PAGE));
    await page.route("**/api/matches/m1/chat", json([]));
    await page.goto("/matches/m1");
    await expect(page.getByTestId("league-game-1-rule")).toHaveText("Gewertet: bis 250 Punkte · 10 Min.");
    await page.getByTestId("league-game-1-map-hafen").click();
    await page.getByTestId("league-game-1-lineup-u1").click();
    await page.getByTestId("league-game-1-score-a").fill("250");
    await page.getByTestId("league-game-1-score-b").fill("180");
    await expect(page.getByTestId("league-game-1-winner-auto")).toContainText("Loewen Langername");
    await expect(page.getByTestId("league-game-2-rule")).toHaveText("Gewertet: 6 Runden, höchstens 11");
    await page.getByTestId("league-game-2-map-turm").click();
    await page.getByTestId("league-game-2-score-a").fill("7");
    await page.getByTestId("league-game-2-score-b").fill("5");
    await page.getByTestId("match-report-submit").click();
    await expect(page.getByTestId("match-report-error")).toHaveText("Map 2: höchstens 11 Runden – 7:5 sind 12.");
    // Feste Leisten (Kopf, Sprunglink, Leiste unten) lägen sonst mitten im Ausschnitt.
    await page.addStyleTag({ content: "header, .fixed, .sticky, a[href^='#'] { visibility: hidden !important; }" });
    await dokuBild(page.getByTestId("match-report-form"), "docs/handbuch/bilder/liga-ergebnisregeln-melden.png");
  });
});

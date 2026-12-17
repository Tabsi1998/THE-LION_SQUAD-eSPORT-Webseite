const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");
const { ROUND_1, SERIES_PAGE, STATISTICS } = require("../fixtures/roundResults");

// Doku-Bilder (#2733) der öffentlichen Serienseiten aus docs/handbuch/inhalte.md, Server nachgestellt: Rennliga mit
// Rennraster, Teamwertung, Garage und Handy-Ansicht, Rennraster mit Flaggen, Ergebnisseite einer Runde (PC und Handy),
// Reiter Statistik und die Turnierserie mit Finalgrenze (PC und Handy). Nur erfundene Namen.

const ORT = "docs/assets/serien";

test.beforeEach(async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  // Punkte und Zeiten zählen sonst beim Aufnehmen noch hoch.
  await page.emulateMedia({ reducedMotion: "reduce" });
});

const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });

/** Flaggen laden sonst erst beim Scrollen (loading="lazy") - für das Bild alle sofort. Die mitlaufende Kopfleiste
 *  und die Fußleiste am Handy lägen sonst über dem Ausschnitt. */
async function bilderLaden(page) {
  await page.addStyleTag({ content: "[data-testid='site-header'], [data-testid='bottom-nav'] { visibility: hidden !important; }" });
  await page.evaluate(() => document.querySelectorAll("img[loading='lazy']").forEach((img) => { img.loading = "eager"; }));
  await page.waitForFunction(() => [...document.images].every((img) => img.complete));
}

/** Ausschnitt so groß wie das Fenster: Kopf- und Fußleiste der Website aus, `ziel` oben (mit `abstand` Luft). */
async function fenster(page, ziel, datei, abstand = 16) {
  await bilderLaden(page);
  await ziel.evaluate((node, luft) => window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - luft), abstand);
  await dokuBild(page, datei);
}

// ---------------------------------------------------------------------------------------------------------------
// Rennliga „Probe Rennliga 2026 · F1“: fünf Rennen geplant, R3 abgesagt, vier gewertet - Werte wie im alten Bild.
const SCHEME = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];
const RACES = ["r1", "r2", "r4", "r5"];
const VENUES = ["Probering", "Testkurs", "Musterberg", "Nordschleife Probe", "Hafenkurs", "Zielgerade"];
const LIGA_ROUNDS = VENUES.map((venue, index) => ({
  id: `r${index + 1}`, position: index + 1, code: `R${index + 1}`, venue, club_day: `2026-10-${String(1 + index * 7).padStart(2, "0")}`,
  time: "20:30", kind: "regular", counts: true, weekend: index + 1,
  state: index === 2 ? "cancelled" : index === 5 ? "planned" : "scored", status: index === 2 ? "cancelled" : index === 5 ? "planned" : "scored",
}));
LIGA_ROUNDS[5].club_day = "2026-11-12";

// [Kennung, Name, Team, Plätze in R1/R2/R4/R5 (Zahl, "dnf", "dns"), schnellste Runde in, Platz davor]
const LIGA_DRIVERS = [
  ["nachteule", "Nachteule", "Team Nordlicht", [1, 2, 3, 1], "r1", 2],
  ["lena", "Probe Lena", "Probe Löwen", [2, 1, 2, 3], "r4", 1],
  ["bergziege", "Bergziege", "Team Nordlicht", [3, 4, 1, 4], "r5", 3],
  ["toni", "Probe Toni", "Probe Junioren", [6, 3, 7, 2], "r2", 5],
  ["max", "Probe Max", "Probe Löwen", [5, 5, 4, 5], null, 4],
  ["wellenreiter", "Wellenreiter", "Team Brandung", [4, 6, 5, 7], null, 6],
  ["robin", "Gast Robin", "Probe Junioren", [8, 7, 6, 8], null, 7],
  ["morgentau", "Morgentau", "Team Steinbock", [7, 9, 10, 6], null, 8],
  ["funkenflug", "Funkenflug", "Team Steinbock", [9, 8, 11, 10], null, 9],
  ["versteckt", null, "Team Brandung", [10, "dnf", 8, 12], null, 10],
  ["polarstern", "Polarstern", "Team Polar", ["dnf", 10, 12, 9], null, 12],
  ["eisbrecher", "Eisbrecher", "Team Polar", [11, "dns", 9, 11], null, 11],
];
const CLUB = ["lena", "toni", "max"];

function raceResult(round, value, fastest) {
  if (typeof value === "string") return { round_id: round, place: null, points: 0, marks: [value], counted: true, dropped: false };
  const bonus = fastest && value <= 10 ? 1 : 0;
  return { round_id: round, place: value, points: (SCHEME[value - 1] || 0) + bonus, marks: fastest ? ["fastest_lap"] : [], counted: true, dropped: false };
}

const LIGA_ROWS = LIGA_DRIVERS.map(([key, name, , places, fastest, previous]) => {
  const results = RACES.map((round, index) => raceResult(round, places[index], fastest === round));
  const computed = results.reduce((sum, item) => sum + item.points, 0);
  // Probe Lena: laut Veranstalter 3 Punkte weniger (Strafe) - die Abweichung steht klein daneben.
  const official = key === "lena" ? computed - 3 : computed;
  return {
    key, name, name_hidden: !name, club_member: CLUB.includes(key), profile_slug: CLUB.includes(key) ? `probe-${key}` : null,
    points: official, computed_points: computed, official_points: official, deviation: official - computed, previous_rank: previous, results,
  };
}).sort((a, b) => b.points - a.points).map((row, index) => ({ ...row, rank: index + 1 }));

const LIGA_TEAM_NAMES = ["Team Nordlicht", "Probe Löwen", "Probe Junioren", "Team Brandung", "Team Steinbock", "Team Polar"];
const LIGA_TEAMS = LIGA_TEAM_NAMES.map((team) => {
  const members = LIGA_DRIVERS.filter((driver) => driver[2] === team).map((driver) => driver[0]);
  const rows = LIGA_ROWS.filter((row) => members.includes(row.key));
  const results = RACES.map((round) => ({ round_id: round, drivers: members, points: rows.reduce((sum, row) => sum + (row.results.find((item) => item.round_id === round)?.points || 0), 0) }));
  const points = results.reduce((sum, item) => sum + item.points, 0);
  return { key: team, team, points, computed_points: points, official_points: points, deviation: 0, previous_rank: null, drivers: members, results,
    driver_points: Object.fromEntries(rows.map((row) => [row.key, row.computed_points])), adjustments: [], adjustment_points: 0 };
}).sort((a, b) => b.points - a.points).map((row, index) => ({ ...row, rank: index + 1 }));

const LIGA = {
  lineage: { title: "Probe Rennliga", slug: "probe-rennliga", kind: "racing", label: "F1", organizer: "Probe Liga", game_name: "Probe Rennspiel" },
  series: { season: "2026", tier: "F1", title: null, season_slug: "2026-f1", status: "active" },
  rules: { points_mode: "scheme", points_by_place: SCHEME, count_mode: "all", count_n: 0, final_top_n: null, tiebreakers: ["countback", "latest_result"],
    bonuses: { fastest_lap: { points: 1, max_place: 10 }, pole: { points: 0 } }, activity_points: { points: 0, from_round: 1 } },
  successor: null, rule_changes: [], today: "2026-11-06",
  progress: { total: 5, scored: 4, cancelled: 1, remaining: 1, next: LIGA_ROUNDS[5] },
  rounds: LIGA_ROUNDS, standings: { round_id: "r5", rows: LIGA_ROWS }, final: null,
  racing: {
    seasons: [
      { season: "2026", tier: "F1", season_slug: "2026-f1", status: "active", current: true },
      { season: "2026", tier: "F2", season_slug: "2026-f2", status: "active", current: false },
      { season: "2025", tier: "F1", season_slug: "2025-f1", status: "completed", current: false },
    ],
    team_scoring: { enabled: true, counting_drivers: 2, guests_count: true, mode: "per_race" },
    teams: { round_id: "r5", source: "computed", rows: LIGA_TEAMS },
    drivers: Object.fromEntries(LIGA_DRIVERS.map(([key, , team]) => [key, {
      team, guest: key === "robin", team_since: null, round_teams: Object.fromEntries(RACES.map((round) => [round, team])),
    }])),
    club_teams: ["Probe Löwen", "Probe Junioren"], club_drivers: CLUB, qualifying: [],
  },
};

async function ligaServer(page) {
  await grundServer(page);
  await page.clock.setFixedTime(new Date("2026-11-06T10:00:00Z"));
  await page.route("**/api/reference-series/public/probe-rennliga/2026-f1", json(LIGA));
}

test("Rennliga: Fahrerwertung, Teamwertung (PC)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 1000 });
  await ligaServer(page);
  await page.goto("/references/series/probe-rennliga/2026-f1");
  const drivers = page.getByTestId("racing-drivers");
  await expect(drivers.getByTestId("series-row")).toHaveCount(12);
  await expect(drivers.getByTestId("series-table").getByTestId("racing-deviation")).toContainText("eigene Summe 77");
  await expect(drivers).toContainText("Name ausgeblendet");
  await expect(drivers).toContainText("Nur Vereinsfahrer");
  await bilderLaden(page);
  await dokuBild(drivers, `${ORT}/serien-seite-rennliga.png`);

  const teams = page.getByTestId("racing-teams");
  await expect(teams.getByTestId("series-row")).toHaveCount(6);
  await expect(teams.getByTestId("series-row").first()).toContainText("Team Nordlicht");
  await expect(teams).toContainText("Gäste zählen fürs Team");
  await bilderLaden(page);
  await dokuBild(teams, `${ORT}/serien-seite-rennliga-teams.png`);
});

test("Rennliga am Handy: Umschalter, Garage, Fahrer-Detail und Karten", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 2290 });
  await ligaServer(page);
  await page.goto("/references/series/probe-rennliga/2026-f1?fahrer=lena");
  await expect(page.getByTestId("racing-seasons")).toContainText("2026 · F2");
  const garage = page.getByTestId("racing-garage");
  await expect(garage).toContainText("Probe Löwen");
  await expect(garage).toContainText("Gastfahrer");
  await expect(page.getByTestId("racing-driver")).toContainText("Probe Lena");
  await expect(page.getByTestId("racing-drivers").getByTestId("series-card").first()).toContainText("Nachteule");
  await fenster(page, page.getByTestId("series-page").getByText("F1 · Probe Liga · Probe Rennspiel"), `${ORT}/serien-seite-rennliga-handy.png`);
});

// ---------------------------------------------------------------------------------------------------------------
// Rennraster mit Flaggen: 19 Rennen im Kalender, 5 gewertet, 20 Fahrer, Fahrer des Tages (Stern), schnellste Runde.
const FLAGS = ["AU", "CN", "JP", "BH", "SA", "US", "IT", "MC", "ES", "CA", "AT", "GB", "BE", "HU", "NL", "IT", "AZ", "SG", "US"];
const FLAG_ROUNDS = FLAGS.map((country, index) => ({
  id: `f${index + 1}`, position: index + 1, code: `R${index + 1}`, venue: null, country_code: country,
  club_day: new Date(Date.UTC(2026, 8, 3 + index * 7)).toISOString().slice(0, 10), time: "20:30", kind: "regular", counts: true, weekend: index + 1,
  state: index < 5 ? "scored" : "planned", status: index < 5 ? "scored" : "planned",
}));
const FLAG_SCHEME = [35, 30, 26, 23, 20, 17, 15, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1];
const FLAG_PEOPLE = [
  ["Ida Boxen", "Nordlicht GP"], ["Lea Apex", "Probe-DarkFriday"], ["Xia Reifen", "Fremd Racing"], ["Mira Stahl", "Probe Löwen"],
  ["Tom Schikane", "Nordlicht GP"], ["Udo Flagge", "Kometen Team"], ["Sue Pylon", "Kometen Team"], ["Pia Kerbs", "Sturmvogel"],
  ["Vic Ritzel", "Blitz Werk"], ["Max Turbo", "Vulkan Motorsport"], ["Nik Gischt", "Eisbär Racing"], ["Eva Slip", "Vulkan Motorsport"],
  ["Ada Kurve", "Probe Löwen Academy"], ["Kai Funke", "Probe Löwen"], ["Ole Kiesel", "Eisbär Racing"], ["Jon Wirbel", "Probe Löwen Academy"],
  ["Wim Nocke", "Blitz Werk"], ["Zoe Diffusor", "Fremd Racing"], ["Raf Turm", "Sturmvogel"], ["Ben Drift", "Probe-DarkFriday"],
];
// Platz je Rennen R1…R5 (0 = Ausfall), je Fahrer in Tabellenreihenfolge.
const FLAG_PLACES = [
  [8, 4, 7, 4, 1], [19, 16, 5, 1, 2], [9, 2, 10, 2, 18], [13, 1, 15, 11, 4], [15, 18, 1, 13, 3], [1, 11, 13, 8, 9], [11, 7, 2, 0, 5],
  [4, 9, 3, 12, 15], [5, 14, 14, 3, 11], [12, 10, 4, 17, 6], [2, 8, 17, 18, 8], [10, 5, 9, 7, 19], [6, 3, 0, 16, 13], [3, 0, 19, 9, 7],
  [14, 17, 8, 5, 12], [18, 6, 6, 14, 0], [17, 13, 11, 6, 16], [7, 15, 18, 10, 17], [16, 12, 12, 15, 14], [0, 19, 16, 19, 10],
];
const FASTEST = { 0: 3, 6: 4, 11: 1, 13: 0, 14: 2 };
const DOTD = { 8: 4, 9: 2, 11: 0, 17: 3, 18: 1 };
const PREVIOUS = [2, 5, 1, 7, 10, 4, 9, 13, 6, 13, 10, 16, 14, 16, 14, 15, 17, 18, 19, 20];
const FLAG_CLUB = { 3: "mira", 13: "kai", 15: "jon", 19: "ben" };
const FLAG_ROWS = FLAG_PEOPLE.map(([name], index) => {
  const results = FLAG_PLACES[index].map((place, race) => ({
    round_id: `f${race + 1}`, place: place || null, points: place ? FLAG_SCHEME[place - 1] : 0, marks: [place ? null : "dnf", FASTEST[index] === race ? "fastest_lap" : null].filter(Boolean),
    driver_of_the_day: DOTD[index] === race, counted: true, dropped: false,
  }));
  const points = results.reduce((sum, item) => sum + item.points, 0);
  return { key: `d${index + 1}`, name, name_hidden: false, club_member: Boolean(FLAG_CLUB[index]), profile_slug: FLAG_CLUB[index] ? `probe-${FLAG_CLUB[index]}` : null,
    points, computed_points: points, previous_rank: PREVIOUS[index], results };
}).map((row, index) => ({ ...row, rank: index + 1 }));

const FLAGGEN = {
  lineage: { title: "Probe Rennliga", slug: "probe-rennliga", kind: "racing", label: "F1", organizer: "Probe Liga", game_name: "Probe Rennspiel" },
  series: { season: "2026", tier: "Liga 1", title: null, season_slug: "2026-liga-1", status: "active" },
  rules: { points_mode: "scheme", points_by_place: FLAG_SCHEME, count_mode: "all", count_n: 0, final_top_n: null, tiebreakers: ["countback"],
    bonuses: { fastest_lap: { points: 1, max_place: 10 }, pole: { points: 0 } }, activity_points: { points: 0, from_round: 1 } },
  successor: null, rule_changes: [], today: "2026-10-05",
  progress: { total: 19, scored: 5, cancelled: 0, remaining: 14, next: FLAG_ROUNDS[5] },
  rounds: FLAG_ROUNDS, standings: { round_id: "f5", rows: FLAG_ROWS }, final: null,
  racing: {
    seasons: [], team_scoring: { enabled: false }, teams: null,
    drivers: Object.fromEntries(FLAG_PEOPLE.map(([, team], index) => [`d${index + 1}`, { team, guest: index === 12, team_since: null, round_teams: {} }])),
    club_teams: [], club_drivers: [], qualifying: [],
  },
};

test("Rennraster mit Flaggen, Stern und Stoppuhr (PC)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 1000 });
  await grundServer(page);
  await page.clock.setFixedTime(new Date("2026-10-05T10:00:00Z"));
  await page.route("**/api/reference-series/public/probe-rennliga/2026-liga-1", json(FLAGGEN));
  await page.goto("/references/series/probe-rennliga/2026-liga-1");
  const drivers = page.getByTestId("racing-drivers");
  await expect(drivers.getByTestId("series-row")).toHaveCount(20);
  await expect(drivers.getByTestId("series-round-flag")).toHaveCount(19);
  await expect(drivers.getByTestId("series-table").getByTestId("race-dotd")).toHaveCount(5);
  await expect(drivers.getByTestId("series-table").getByTestId("race-fastest")).toHaveCount(5);
  await bilderLaden(page);
  await dokuBild(drivers, `${ORT}/serien-rennraster-flaggen.png`);
});

// ---------------------------------------------------------------------------------------------------------------
// Ergebnisseite einer Runde und Reiter Statistik - Daten aus e2e/fixtures/roundResults.js (wie e2e/round-results).
const RUNDE = "/references/series/probe-rennliga/season-2026";

async function rundeServer(page) {
  await grundServer(page);
  await page.clock.setFixedTime(new Date("2026-10-21T10:00:00Z"));
  await page.route("**/api/reference-series/public/probe-rennliga/season-2026", json(SERIES_PAGE));
  await page.route("**/api/reference-series/public/probe-rennliga/season-2026/statistics", json(STATISTICS));
  await page.route("**/api/reference-series/public/probe-rennliga/season-2026/rounds/1", json(ROUND_1));
}

for (const [breite, hoehe, datei] of [[1180, 970, "serien-runde-ergebnis.png"], [390, 1010, "serien-runde-handy.png"]]) {
  test(`Ergebnis einer Runde (${breite} px)`, async ({ page }) => {
    await page.setViewportSize({ width: breite, height: hoehe });
    await rundeServer(page);
    await page.goto(`${RUNDE}/runde/1`);
    await expect(page.getByTestId("round-head")).toContainText("Aserbaidschan");
    await expect(page.getByTestId("round-tab-rennen")).toHaveAttribute("aria-selected", "true");
    await expect(page.getByTestId("round-fact-winner")).toContainText("Probe Löwen");
    const rows = breite > 800 ? page.getByTestId("round-table").getByTestId("round-row") : page.getByTestId("round-list").getByTestId("round-item");
    await expect(rows).toHaveCount(20);
    await expect(rows.first()).toContainText("31:55,056");
    await expect(page.locator("[data-counting='true']")).toHaveCount(0);
    await fenster(page, page.getByTestId("round-page"), `${ORT}/${datei}`, 0);
  });
}

test("Reiter Statistik (PC)", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 760 });
  await rundeServer(page);
  await page.goto(`${RUNDE}?ansicht=statistik`);
  const stats = page.getByTestId("season-stats");
  await expect(stats).toContainText("Meiste Poles");
  await expect(stats.getByTestId("season-stats-row")).toHaveCount(20);
  await expect(stats.getByTestId("season-stats-row").first()).toContainText("Lena Brandt");
  await fenster(page, stats, `${ORT}/serien-statistik.png`);
});

// ---------------------------------------------------------------------------------------------------------------
// Turnierserie „Probe Monatscup 2026“: Q3 abgesagt, ein Streichergebnis, Finalgrenze Top 8, Finalrechner, Finale.
const CUP_DAYS = ["2026-10-01", "2026-10-08", "2026-10-15", "2026-10-22", "2026-10-29", "2026-11-05"];
const CUP_ROUNDS = CUP_DAYS.map((day, index) => ({
  id: `q${index + 1}`, position: index + 1, code: `Q${index + 1}`, venue: "Online", club_day: day, time: "20:00", kind: "regular", counts: true,
  weekend: index + 1, state: index === 2 ? "cancelled" : index === 5 ? "planned" : "scored", status: index === 2 ? "cancelled" : index === 5 ? "planned" : "scored",
}));
const CUP_FINAL = { id: "finale", position: 7, code: "Finale", venue: "Probehalle", club_day: "2026-11-26", time: "19:00", kind: "final", counts: true, state: "planned", status: "planned" };
// [Name, Verein, Punkte Q1/Q2/Q4/Q5 (null = nicht dabei), gestrichen (Index), Platz davor]
const CUP_PEOPLE = [
  ["Nachteule", false, [25, null, 12, 18], null, 2], ["Probe Delta", true, [15, 4, 25, 12], 1, 1], ["Probe Charlie", true, [18, 25, 1, 1], 3, 2],
  ["Probe Bravo", true, [6, 10, 6, 25], 2, 4], ["Bergziege", false, [4, 12, null, 15], null, 4], ["Sturmvogel", false, [8, 8, 0, 10], 2, 4],
  ["Morgentau", false, [12, 0, 10, 0], 3, 9], ["Wellenreiter", false, [0, 15, 2, 4], 0, 8], ["Funkenflug", false, [0, 18, 0, 0], 3, 7],
  ["Eisbrecher", false, [1, 0, 15, 0], 3, 10], ["Kaltfront", false, [null, null, 4, 8], null, 10], [null, false, [2, 1, null, 6], null, 13],
  ["Nordlicht", false, [0, 0, 8, 0], 3, 12], ["Steinbock", false, [0, 2, null, null], null, 15],
];
const CUP_ROWS = CUP_PEOPLE.map(([name, club, points, dropped, previous], index) => {
  const results = ["q1", "q2", "q4", "q5"].map((round, at) => (points[at] === null ? null : {
    round_id: round, place: null, points: points[at], marks: [], counted: at !== dropped, dropped: at === dropped,
  })).filter(Boolean);
  const total = results.filter((item) => !item.dropped).reduce((sum, item) => sum + item.points, 0);
  return { key: `s${index + 1}`, name, name_hidden: !name, club_member: club, profile_slug: club ? `probe-${index}` : null,
    points: total, computed_points: total, previous_rank: previous, results, rank: index + 1 };
});
const CUP = {
  lineage: { title: "Probe Monatscup", slug: "probe-monatscup", kind: "series", label: "1vs1", organizer: "Probe Liga", game_name: "Probespiel" },
  series: { season: "2026", tier: null, title: null, season_slug: "2026", status: "active" },
  rules: { points_mode: "scheme", points_by_place: SCHEME, count_mode: "drop_n", count_n: 1, final_top_n: 8, tiebreakers: ["countback", "latest_result"] },
  successor: null, rule_changes: [], today: "2026-11-01",
  progress: { total: 5, scored: 4, cancelled: 1, remaining: 1, next: CUP_ROUNDS[5] },
  rounds: [...CUP_ROUNDS, CUP_FINAL], standings: { round_id: "q5", round_seq: 4, rows: CUP_ROWS },
  final: { round: CUP_FINAL, rows: [] }, racing: null, team_league: null, map_pool: null,
};

for (const [breite, hoehe, datei] of [[1024, 1470, "serien-seite-turnierserie.png"], [390, 1850, "serien-seite-turnierserie-handy.png"]]) {
  test(`Turnierserie mit Finalgrenze (${breite} px)`, async ({ page }) => {
    await page.setViewportSize({ width: breite, height: hoehe });
    await grundServer(page);
    await page.clock.setFixedTime(new Date("2026-11-01T10:00:00Z"));
    await page.route("**/api/reference-series/public/probe-monatscup/2026", json(CUP));
    await page.goto("/references/series/probe-monatscup/2026");
    await expect(page.getByTestId("series-progress")).toContainText("4 von 5 Runden gewertet");
    await expect(page.getByTestId(breite > 800 ? "series-table" : "series-cards").getByTestId("series-cutline")).toContainText("Finalgrenze");
    await expect(page.getByTestId("series-final-calc-result")).toContainText("Innerhalb der Finalgrenze");
    await expect(page.getByTestId("series-final")).toContainText("Die Endplatzierung steht hier nach dem Finale.");
    if (breite > 800) await expect(page.getByTestId("series-row")).toHaveCount(14);
    else await expect(page.getByTestId("series-expand")).toContainText("(14)");
    await fenster(page, page.getByTestId("series-page"), `${ORT}/${datei}`, 40);
  });
}

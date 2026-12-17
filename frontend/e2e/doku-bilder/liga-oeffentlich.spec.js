const path = require("node:path");
const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder der Liga aus Sicht von Gästen und Captains (#2733): Anmeldung mit offenen Punkten, gesperrter Check-in,
// drei Termine zur Auswahl, Ligaseite und Spieltage, Liga-Hinweis auf der Startseite. API nachgestellt, Namen erfunden,
// Bilder (Emblem, Banner, Maps, Modus-Symbole) als schlichte SVG-Flächen ohne fremde Logos.

const CAPTAIN = { id: "u1", username: "mila", display_name: "Mila Mustermann", role: "player", consent_required: false };
const BRAND = path.join(__dirname, "..", "..", "public", "assets", "brand");

/** Schlichtes Platzhalterbild: Fläche mit Verlauf und Kürzel - ersetzt Map-, Modus- und Logo-Bilder. */
function svg(text, from, to, { width = 320, height = 180, size = 56 } = {}) {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`
    + `<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${from}"/><stop offset="1" stop-color="${to}"/></linearGradient></defs>`
    + `<rect width="100%" height="100%" fill="url(#g)"/>`
    + `<text x="50%" y="55%" text-anchor="middle" dominant-baseline="middle" font-family="sans-serif" font-weight="700" font-size="${size}" fill="#ffffff" fill-opacity="0.85">${text}</text></svg>`;
}

const IMAGES = {
  "doku-emblem.svg": svg("AL", "#1f6f6a", "#0f3936", { width: 160, height: 160, size: 64 }),
  "doku-banner.svg": svg("ALPENLIGA", "#1d2b36", "#3c5a4a", { width: 1600, height: 500, size: 150 }),
  "doku-mode-stellung.svg": svg("ST", "#2a8f83", "#145049", { width: 96, height: 96, size: 36 }),
  "doku-mode-suchen.svg": svg("SZ", "#d9822b", "#7a3f10", { width: 96, height: 96, size: 36 }),
  "doku-mode-kontrolle.svg": svg("KO", "#8a63d2", "#43297a", { width: 96, height: 96, size: 36 }),
  "doku-map-hafenkante.svg": svg("Hafenkante", "#335c7a", "#1a2c3a", { size: 34 }),
  "doku-map-nebelwerk.svg": svg("Nebelwerk", "#6b6f78", "#2c2f35", { size: 34 }),
  "doku-map-salzmine.svg": svg("Salzmine", "#4f7a55", "#24392a", { size: 34 }),
  "doku-map-kaimauer.svg": svg("Kaimauer", "#7a5a3a", "#3a2a1a", { size: 34 }),
  "doku-team-fp.svg": svg("FP", "#355e7a", "#1b3346", { width: 96, height: 96, size: 40 }),
  "doku-team-nw.svg": svg("NW", "#5c6b7a", "#2b333c", { width: 96, height: 96, size: 40 }),
  "doku-team-ss.svg": svg("SS", "#2f4f6f", "#162a3d", { width: 96, height: 96, size: 40 }),
  "doku-team-gf.svg": svg("GF", "#2e8b57", "#164a2d", { width: 96, height: 96, size: 40 }),
};

async function bilder(page) {
  await page.route("**/api/static/uploads/doku-*", (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop();
    return route.fulfill({ status: 200, contentType: "image/svg+xml", body: IMAGES[name] || IMAGES["doku-emblem.svg"] });
  });
}

const upload = (name) => `/api/static/uploads/${name}`;

/** Alles einmal durchscrollen und Bilder laden: gestaffelte Teile blenden erst beim Sehen ein. */
async function settle(page) {
  await page.evaluate(async () => {
    for (const img of document.images) img.loading = "eager";
    for (let y = 0; y < document.documentElement.scrollHeight; y += 400) {
      window.scrollTo(0, y);
      await new Promise((done) => setTimeout(done, 60));
    }
    await Promise.all([...document.images].map((img) => (img.complete ? null : new Promise((done) => { img.onload = done; img.onerror = done; }))));
    window.scrollTo(0, 0);
  });
  await page.waitForTimeout(800);
}

/**
 * Fenster so hoch wie die Seite: Die feste Leiste unten (Handy) und der Kopf stehen dann nicht mitten im Bild,
 * sondern am Rand der Seite - wie beim Lesen ganz oben bzw. ganz unten.
 */
async function ganzesFenster(page) {
  const { width } = page.viewportSize();
  for (let round = 0; round < 2; round += 1) {
    const full = await page.evaluate(() => document.documentElement.scrollHeight);
    await page.setViewportSize({ width, height: full });
    await page.waitForTimeout(300);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
}

// ---------- Ligaseite „Alpenliga“ ----------

const MODES = [
  { mode: "stellung", label: "Stellung", icon_url: upload("doku-mode-stellung.svg") },
  { mode: "suchen", label: "Suchen & Zerstören", icon_url: upload("doku-mode-suchen.svg") },
  { mode: "kontrolle", label: "Kontrolle", icon_url: upload("doku-mode-kontrolle.svg") },
];
const MAPS = ["Hafenkante", "Nebelwerk", "Salzmine", "Kaimauer"];
const mapRow = (name) => ({ map_id: name.toLowerCase(), name, image_url: upload(`doku-map-${name.toLowerCase()}.svg`) });
const SEASON = {
  league: { id: "l1", slug: "alpenliga", name: "Alpenliga", game: { name: "Call of Duty", modes: MODES } },
  season: {
    name: "Season 1", slug: "season-1", start_date: "2026-11-23T23:00:00+00:00", end_date: "2027-02-01T22:59:59+00:00",
    matchday_days: 7, default_match_weekday: 3, default_match_time: "20:00", best_of: 3, team_size: 4, weeks_total: 10,
    round_robin_legs: 1, map_repeat: "other_mode", result_confirm_hours: 48, registration_deadline: "2026-11-20",
    game_mode_order: ["stellung", "suchen", "kontrolle"],
    match_points: { win: 3, draw: 1, loss: 0 }, table_tiebreakers: ["head_to_head", "score_diff", "score_for", "lead_decision"],
    result_rules: { stellung: { kind: "score", target: 250, time_limit_seconds: 600 },
      suchen: { kind: "rounds", target: 6, round_limit: 11 }, kontrolle: { kind: "rounds", target: 3, round_limit: 5 } },
    schedule_rules: { home_rule: true, home_rule_hours: 72, reschedule_notice_hours: 24, reschedule_max: 1, reschedule_same_week: true },
    blocked_periods: [{ start_date: "2027-01-05", end_date: "2027-01-18", label: "Weihnachtspause" }],
  },
  look: { emblem_url: upload("doku-emblem.svg"), banner: { url: upload("doku-banner.svg"), x: 50, y: 50, mobile_x: 50, mobile_y: 50 }, accent_color: null },
  rules: { version: 1, label: "Version 1", valid_from: "2026-11-10", url: "/liga/alpenliga/season-1/regeln", pdf_url: "/api/x.pdf" },
  map_pool: { id: "p1", modes: MODES.map((row) => ({ mode: row.mode, label: row.label, icon_url: row.icon_url, maps: MAPS.map(mapRow) })) },
  loadout_bans: { entries: [] },
  divisions: [
    { id: "d1", level: 1, label: "Liga 1", staffeln: [{ tournament_id: "t1", slug: "a", staffel: "A", status: "live" }] },
    { id: "d2", level: 2, label: "Liga 2", staffeln: [{ tournament_id: "t2", slug: "l2-a", staffel: "A", status: "live" }] },
  ],
};

const TEAMS = [
  { id: "r1", name: "Sturmvögel · Sturmvögel Schwarm", team_id: "tm-ss", logo: "doku-team-ss.svg" },
  { id: "r2", name: "Glutfüchse · Glutfüchse Bau", team_id: "tm-gf", logo: "doku-team-gf.svg" },
  { id: "r3", name: "Frostluchse · Frostluchse Pfote", team_id: "tm-fp", logo: "doku-team-fp.svg" },
  { id: "r4", name: "Nebelwölfe · Nebelwölfe Rudel", team_id: "tm-nw", logo: "doku-team-nw.svg" },
];
const side = (index, score = null) => ({ registration_id: TEAMS[index].id, name: TEAMS[index].name, team_id: TEAMS[index].team_id, score });
const day = (offset) => new Date(Date.UTC(2026, 10, 24 + offset)).toISOString().slice(0, 10);
const game = (position, mode, map, winner, extra = {}) => ({
  position, mode, mode_label: MODES.find((row) => row.mode === mode).label, mode_icon_url: MODES.find((row) => row.mode === mode).icon_url,
  map_name: map, map_image_url: upload(`doku-map-${map.toLowerCase()}.svg`), winner_registration_id: winner, ...extra,
});
const WEEK_ONE = [
  { id: "m1-0", matchday: 1, done: true, status: "completed", home: side(2, 2), away: side(3, 1), winner_registration_id: "r3",
    games: [game(1, "stellung", "Hafenkante", "r3"), game(2, "suchen", "Nebelwerk", "r4", { status: "replayed" }), game(3, "kontrolle", "Salzmine", "r3")] },
  { id: "m1-1", matchday: 1, done: true, status: "completed", forfeit: true, home: side(0, 1), away: side(1, 0), winner_registration_id: "r1", games: [] },
];
const open = (matchday, offset) => [[0, 2], [1, 3]].map(([a, b], pair) => ({
  id: `m${matchday}-${pair}`, matchday, done: false, status: "scheduled", scheduled_at: `${day(offset + 1)}T19:00:00+00:00`,
  schedule_source: "default", home: side(a), away: side(b), in_clarification: matchday === 2 && pair === 0,
}));
const WEEKS = [
  { week: 1, kind: "matchday", matchday: 1, label: "Spieltag 1", matches: WEEK_ONE },
  { week: 2, kind: "matchday", matchday: 2, label: "Spieltag 2", matches: open(2, 7) },
  { week: 3, kind: "matchday", matchday: 3, label: "Spieltag 3", matches: open(3, 14) },
  { week: 4, kind: "reserve", label: "Reserve", matches: [] },
  { week: 5, kind: "reserve", label: "Reserve", matches: [] },
  { week: 6, kind: "reserve", label: "Reserve", matches: [] },
  { week: 7, kind: "pause", label: "Weihnachtspause", matches: [] },
  { week: 8, kind: "pause", label: "Weihnachtspause", matches: [] },
].map((row) => ({ ...row, first_day: day((row.week - 1) * 7), last_day: day((row.week - 1) * 7 + 6) }));
const STANDINGS = [
  { reg: 0, rank: 1, played: 1, won: 1, lost: 0, points: 3, score_for: 2, score_against: 0, form: ["W"], forfeits_won: 1 },
  { reg: 2, rank: 2, played: 1, won: 1, lost: 0, points: 3, score_for: 2, score_against: 1, form: ["W"] },
  { reg: 3, rank: 3, played: 1, won: 0, lost: 1, points: 0, score_for: 1, score_against: 2, form: ["L"] },
  { reg: 1, rank: 4, played: 1, won: 0, lost: 1, points: 0, score_for: 0, score_against: 2, form: ["L"], forfeits_lost: 1 },
].map(({ reg, ...row }) => ({ registration_id: TEAMS[reg].id, display_name: TEAMS[reg].name, team_id: TEAMS[reg].team_id, drawn: 0,
  score_diff: row.score_for - row.score_against, ...row }));
const STAFFEL = {
  staffel: { staffel: "A", division_label: "Liga 1", status: "live", table_rules: { tiebreakers: SEASON.season.table_tiebreakers } },
  current: 2, weeks: WEEKS, standings: STANDINGS,
  teams: TEAMS.map((row) => ({ id: row.id, display_name: row.name, team_id: row.team_id, logo_url: upload(row.logo) })),
};

async function ligaServer(page) {
  await grundServer(page);
  await bilder(page);
  await page.route("**/api/leagues/alpenliga/season-1", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(SEASON) }));
  await page.route("**/api/leagues/alpenliga/season-1/staffeln/**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(STAFFEL) }));
}

// ---------- Matchseite (Check-in, Terminabstimmung) ----------

const at = (iso) => new Date(iso).toISOString();
const MATCH_PAGE = {
  tournament: { id: "t1", slug: "probe-liga-a", title: "Probe-Liga Season 1 · Liga 1 · Staffel A" },
  participants: [
    { slot: 1, status: "filled", registration_id: "a", display_name: "Loewen · Rudel Alpha" },
    { slot: 2, status: "filled", registration_id: "b", display_name: "Falken · Horst" },
  ],
  matchday_label: "Spieltag 2", collection: "matches_v2", can_act: true, can_report_score: false, can_player_report_result: false,
  can_submit_result: false, can_staff_submit_result: false, can_propose_schedule: false, can_manage_schedule: false, can_dispute: false,
  can_forfeit: false, allows_draw: false, event_mode: "online", result_entry_mode: "player_confirmed", schedule_mode: "player_proposal",
  acting_registration_id: "a", report_state: null, schedule_proposals: [], schedule_block: null,
  match: { id: "m1", match_key: "L2", status: "ready", slots: [{ slot: 1, registration_id: "a" }, { slot: 2, registration_id: "b" }] },
};

async function matchServer(page, payload) {
  await grundServer(page, CAPTAIN);
  const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
  await page.route("**/api/settings/public", json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
  await page.route("**/api/matches/m1/page", json(payload));
  await page.route("**/api/matches/m1/chat", json([]));
}

test.describe("Doku-Bilder: Liga für Gäste und Captains", () => {
  test("Anmeldung mit Co-Team: Schritt „Passt alles?“ mit offenen Punkten (390 px)", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.clock.setFixedTime(new Date("2026-11-09T19:00:00+01:00"));
    await page.setViewportSize({ width: 390, height: 844 });
    const block = { state: "open", opens_at: "2026-11-01T17:00:00+00:00", closes_at: "2026-11-20T19:00:00+00:00", slots: 8, slots_free: 3,
      waitlist: true, waitlist_full: false, entry_policy: "all" };
    const view = {
      league: { id: "l1", slug: "probe-liga", name: "Probe-Liga", game: { name: "Probe Shooter" } },
      season: { id: "s1", name: "Season 1", slug: "season-1", start_date: "2026-11-23T23:00:00+00:00", end_date: "2027-02-01T22:59:59+00:00",
        matchday_days: 7, best_of: 3, team_size: 4, match_points: { win: 3, draw: 1, loss: 0 }, blocked_periods: [] },
      look: {}, prizes: [], map_pool: null, divisions: [], rules: null, application: block,
    };
    const squad = {
      squad_id: "sq1", squad_name: "Rudel Alpha", team_id: "t1", team_name: "Loewen", display_name: "Loewen · Rudel Alpha", member_count: 5,
      can_apply: true, state: "open", application: null, problems: [], can_submit: true,
      shortfall: "Nur 2 von 5 Spielern sind spielberechtigt, die Season verlangt mindestens 3. Bis zum ersten Spiel im Profil nachtragen – sonst kann das Team nicht einchecken.",
      warnings: ["Ida Beispiel: Activision-ID fehlt im Profil.", "Jonas Probe: Geburtsdatum fehlt. Die Person trägt es im eigenen Profil ein.",
        "Tom Beispiel: Diese Season ist nur für PC – angegeben ist PlayStation."],
    };
    const mine = {
      application: block, season_problems: [], hint: null, squads: [squad],
      platform: { field_label: "Plattform", allowed: ["PC"], crossplay: false, input_device: "controller", divisions: [] },
      rules: { version_id: "v1", version: 2, label: "Version 2", title: "Regelwerk der Probe-Liga", valid_from: "2026-11-01", url: "/liga/probe-liga/season-1/regeln" },
      privacy: { text: "Für die Anmeldung speichert der Verein die Angaben deines Co-Teams.", url: "/privacy" },
    };
    await grundServer(page, CAPTAIN);
    const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
    await page.route("**/api/leagues/probe-liga/season-1", json(view));
    await page.route("**/api/leagues/probe-liga/season-1/application", json(mine));
    await page.goto("/liga/probe-liga/season-1/anmelden");
    await page.getByTestId("apply-squad-sq1").check();
    await page.getByTestId("apply-next").click();
    await expect(page.getByTestId("apply-check-ok")).toContainText("kann angemeldet werden");
    await expect(page.getByTestId("apply-platform")).toContainText("Plattform in dieser Season");
    await expect(page.getByTestId("apply-shortfall")).toContainText("Nur 2 von 5 Spielern");
    await expect(page.getByTestId("apply-warnings")).toContainText("Activision-ID fehlt");
    await expect(page.getByTestId("apply-next")).toBeEnabled();
    await settle(page);
    await ganzesFenster(page);
    await dokuBild(page, "docs/assets/liga/liga-anmeldung-hinweise-390.png");
  });

  test("Check-in gesperrt: eigener Grund, zu wenige Spielberechtigte (390 px)", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    const now = new Date("2026-11-09T16:57:00+01:00");
    await page.clock.setFixedTime(now);
    await page.setViewportSize({ width: 390, height: 1600 });
    const min = (minutes) => new Date(now.getTime() + minutes * 60 * 1000).toISOString();
    const short = "Nur 2 Spieler dürfen aus eurem Kader gerade spielen, mindestens 3 müssen anwesend sein – so könnt ihr nicht einchecken. "
      + "Wer grau steht, trägt die fehlende Angabe im eigenen Profil nach, dann geht es sofort.";
    const checkin = {
      rules: { opens_minutes_before: 15, closes_minutes_after: 15, min_present: 3, remind_minutes_before_close: 5 },
      state: "open", scheduled_at: min(5), window: { opens_at: min(-10), closes_at: min(20) }, ready_at: null, started_at: null,
      sides: [
        { registration_id: "a", name: "Loewen · Rudel Alpha", own: true, checked_in: false, present: [], present_count: 0, consent_open: false },
        { registration_id: "b", name: "Falken · Horst", own: false, checked_in: true, at: min(-3), present_count: 3,
          present: [{ id: "f1", name: "Falke Eins" }, { id: "f2", name: "Falke Zwei" }, { id: "f3", name: "Falke Drei" }], consent_open: false },
      ],
      own_registration_id: "a", can_checkin: false, checkin_hint: short, roster_hint: short, eligible_count: 2, min_present: 3, can_start: false,
      start_hint: "Starten geht erst, wenn beide Seiten eingecheckt sind.", proposal: null, lead: null,
      roster: [
        { id: "u1", name: "Mila Mustermann", blocked: "Geburtsdatum fehlt. Die Person trägt es im eigenen Profil ein." },
        { id: "u2", name: "Tom Beispiel", blocked: null }, { id: "u3", name: "Ida Beispiel", blocked: null },
        { id: "u4", name: "Jonas Probe", blocked: "Activision-ID fehlt im Profil." },
      ],
      me: { reason: "Dein Geburtsdatum fehlt im Profil.", state: "age_missing", fix_url: "/profile?tab=basic" },
    };
    await matchServer(page, { ...MATCH_PAGE, match: { ...MATCH_PAGE.match, status: "scheduled", schedule_status: "accepted",
      schedule_source: "accepted", scheduled_at: min(5) }, checkin });
    await page.goto("/matches/m1");
    const panel = page.getByTestId("checkin-panel");
    await expect(page.getByTestId("checkin-headline")).toHaveText("Check-in offen");
    await expect(page.getByTestId("checkin-me")).toContainText("Du kannst so nicht einchecken");
    await expect(page.getByTestId("checkin-hint")).toContainText("Nur 2 Spieler");
    await expect(page.getByTestId("checkin-roster-u1")).toBeDisabled();
    await expect(page.getByTestId("checkin-submit")).toHaveCount(0);
    await settle(page);
    await ganzesFenster(page);
    await dokuBild(panel, "docs/assets/liga/liga-checkin-gesperrt-390.png");
  });

  test("Terminabstimmung: Gegenseite sieht drei Termine zur Auswahl (390 px)", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.clock.setFixedTime(new Date("2026-11-09T12:00:00+01:00"));
    await page.setViewportSize({ width: 390, height: 900 });
    const times = ["2026-11-12T20:00:00+01:00", "2026-11-13T19:30:00+01:00", "2026-11-15T18:00:00+01:00"];
    await matchServer(page, {
      ...MATCH_PAGE, can_propose_schedule: true, can_manage_schedule: true,
      participants: [
        { slot: 1, status: "filled", registration_id: "a", display_name: "Loewen · Rudel Alpha" },
        { slot: 2, status: "filled", registration_id: "b", display_name: "Falken mit Langem Namen · Horst" },
      ],
      match: { ...MATCH_PAGE.match, schedule_status: "proposed" },
      schedule_proposals: times.map((moment, index) => ({
        id: `f${index + 1}`, status: "pending", kind: "proposal", group_id: "g-falken", actor_registration_id: "b", actor_user_id: "f1",
        scheduled_at: at(moment), note: "Unter der Woche erst ab 19 Uhr, am Wochenende flexibel.",
        created_at: at("2026-11-09T10:00:00+01:00"), actor: { display_name: "Falke mit Langem Namen" },
      })),
    });
    await page.goto("/matches/m1");
    const card = page.getByTestId("match-proposal-group-g-falken");
    await expect(card).toContainText("3 Termine zur Auswahl");
    await expect(card.getByRole("button", { name: /annehmen$/ })).toHaveCount(3);
    await expect(page.getByTestId("match-proposal-group-decline-g-falken")).toBeVisible();
    const box = page.getByTestId("match-scheduling");
    await settle(page);
    await ganzesFenster(page);
    await dokuBild(box, "docs/assets/liga/termine-mehrere-auswahl-390.png");
  });

  test("Ligaseite am Handy: Kopf, Was gespielt wird, Tabelle der Liga 1 (390 px)", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.clock.setFixedTime(new Date("2026-12-02T12:00:00+01:00"));
    await page.setViewportSize({ width: 390, height: 844 });
    await ligaServer(page);
    await page.goto("/liga/alpenliga/season-1");
    await expect(page.getByTestId("league-head-banner")).toBeVisible();
    const play = page.getByTestId("season-play");
    await expect(play.getByTestId("season-mode-stellung-rule")).toContainText("bis 250 Punkte");
    await expect(play.getByTestId("season-map-order").getByRole("listitem")).toHaveCount(3);
    await expect(page.getByTestId("league-division-1").locator(".tls-standing-row").first()).toBeVisible();
    await settle(page);
    // Bis zur Tabelle der Liga 1: das Fenster so hoch, dass Kopf, Was gespielt wird und Tabelle darin stehen.
    const bottom = await page.getByTestId("league-division-1").locator(".tls-league-table").first()
      .evaluate((node) => node.getBoundingClientRect().bottom + window.scrollY);
    await page.setViewportSize({ width: 390, height: Math.ceil(bottom) + 90 });
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/liga/season-seite-handy.png");
  });

  test("Spieltage am PC: Liga wählen, Wochenleiste, Spieltag 1 mit Maps (1440 px)", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.clock.setFixedTime(new Date("2026-12-02T12:00:00+01:00"));
    await page.setViewportSize({ width: 1440, height: 900 });
    await ligaServer(page);
    await page.goto("/liga/alpenliga/season-1/spieltage?staffel=a&woche=1");
    await expect(page.getByTestId("season-staffel-picker").getByRole("button")).toHaveCount(2);
    const week = page.getByTestId("league-weekpanel-1");
    await expect(week.locator("[data-done='true']")).toHaveCount(2);
    await expect(week).toContainText("kampflos");
    await expect(week.getByTestId("league-match-m1-0-replayed")).toBeVisible();
    await settle(page);
    await dokuBild(page.locator(".tls-season").first(), "docs/assets/liga/season-spieltage-1440.png");
  });

  test("Startseite: Hinweis „Liga · Anmeldung offen“ (1440 px)", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    const now = new Date("2026-11-09T19:25:00+01:00");
    await page.clock.setFixedTime(now);
    await page.setViewportSize({ width: 1440, height: 900 });
    await grundServer(page);
    // Die Startseite erwartet bei den übrigen Abrufen Listen (Streams, Clips …), nur einige Abrufe liefern ein Objekt.
    const objects = ["/api/settings/public", "/api/home/about", "/api/chats/unread", "/api/seasonal/active", "/api/friends"];
    await page.route("**/api/**", (route) => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === "/api/auth/me") return route.fulfill({ status: 401, contentType: "application/json", body: "{}" });
      return route.fulfill({ contentType: "application/json", body: objects.includes(pathname) ? "{}" : "[]" });
    });
    const files = { "probe-banner.png": path.join(BRAND, "og-default.png"), "probe-emblem.png": path.join(BRAND, "tls-favicon.png") };
    await page.route("**/api/static/uploads/probe-*", (route) => route.fulfill({ path: files[new URL(route.request().url()).pathname.split("/").pop()] }));
    const closes = "2026-11-21T19:25:00+01:00";
    const season = {
      id: "s1", kind: "league", slug: "probe-liga", title: "Probe-Liga Tirol · Season 1", league_name: "Probe-Liga Tirol", season_name: "Season 1",
      url: "/liga/probe-liga/season-1", apply_url: "/liga/probe-liga/season-1/anmelden",
      start_date: "2026-11-25T00:00:00+01:00", end_date: "2027-02-03T00:00:00+01:00", sort_at: closes,
      public_phase: { state: "registration_open", label: "Anmeldung offen", target_at: closes, countdown_kind: "registration_closes" },
      application: { state: "open", opens_at: "2026-11-04T19:25:00+01:00", closes_at: closes, slots: 16, slots_free: 3, waitlist: true, waitlist_full: false, entry_policy: "all" },
      emblem_url: "/api/static/uploads/probe-emblem.png",
      banner: { url: "/api/static/uploads/probe-banner.png", x: 50, y: 50, mobile_x: 50, mobile_y: 50 }, accent_color: null,
    };
    await page.route("**/api/home/state", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
      has_live: false, live: {}, today: {}, soon: {}, upcoming: {}, leagues: [season], news: [], featured_news: [], stats: {} }) }));
    await page.goto("/");
    const promo = page.getByTestId("home-league-promo-probe-liga");
    await expect(promo).toContainText("Probe-Liga Tirol · Season 1");
    await expect(page.getByTestId("home-league-promo-seats-probe-liga")).toHaveText("3 von 16 Startplätzen frei");
    await expect(page.getByTestId("home-league-promo-apply-probe-liga")).toHaveAttribute("href", "/liga/probe-liga/season-1/anmelden");
    await promo.scrollIntoViewIfNeeded();
    await settle(page);
    await promo.scrollIntoViewIfNeeded();
    await dokuBild(promo, "docs/assets/liga/startseite-liga-hinweis-1440.png");
  });
});

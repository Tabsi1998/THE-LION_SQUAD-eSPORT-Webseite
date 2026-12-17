const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) der Serien-Verwaltung aus docs/handbuch/inhalte.md, Server nachgestellt: Seite einer Saison,
// Reihenfolge der Stufen, Saison abschließen und der Kopf danach, Kalender mit offenen Terminen, Termin mit erkanntem
// Land, Turniertage (Ergebnisblatt und Regeln), Anpassungen, Teilnehmer bearbeiten und zusammenführen, Zuordnung mit
// unbekannten Namen. Nur erfundene Namen.

const ORT = "docs/assets/serien";
const BOARD = { id: "vorstand-1", username: "vorstand", display_name: "Probe Vorstand", role: "club_admin", areas: ["content"], mfa_enabled: true, auth_mfa_verified: true };
const SCHEME = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];
const BASE_RULES = {
  points_mode: "scheme", points_by_place: SCHEME, count_mode: "all", count_n: 0, final_top_n: null, tiebreakers: ["countback", "latest_result"],
  bonuses: { fastest_lap: { points: 0 }, pole: { points: 0 } }, activity_points: { points: 0, from_round: 1 }, dnf_points: 0, dns_points: 0, dsq_points: 0,
  team_scoring: { enabled: false }, match_points: { win: 3, draw: 1, loss: 0 }, table_tiebreakers: [], min_participants: null,
};

test.beforeEach(async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.clock.setFixedTime(new Date("2026-10-20T10:00:00Z"));
});

const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });

function saison(id, lineage, extra = {}) {
  return {
    id, lineage_id: lineage.id, season: "2026", tier: null, status: "active", rules_version: 1, rules: BASE_RULES, own_teams: [], visibility: "public",
    publish_mode: "review", lineage, access: { role: "board", can_publish: true }, ...extra,
  };
}

/** Saison `series` mit Kalender, Teilnehmern, Captains und Abschluss; `mehr` ergänzt oder ersetzt Pfade unter der Saison. */
async function verwaltung(page, series, mehr = {}) {
  await grundServer(page, BOARD);
  const base = `**/api/reference-series/admin/series/${series.id}`;
  const pfade = {
    "": series,
    "/calendar": { version: 1, today: "2026-10-20", counts: {}, hints: [], archived: [], rounds: [] },
    "/staff": { staff: [] },
    "/close": { entries: [], current: null, candidates: [], cancelled: false, open_rounds: 0 },
    "/participants": { participants: [], counts: { member: 0, guest: 0, external: 0, open: 0, club: 0 }, profiles: [] },
    ...mehr,
  };
  for (const [pfad, body] of Object.entries(pfade)) await page.route(`${base}${pfad}`, json(body));
  await page.route("**/api/reference-series/admin", json({ lineages: [{ ...series.lineage, series: [series] }], points_schemes: [], default_rules: BASE_RULES }));
}

// ---------------------------------------------------------------------------------------------------------------
test("Seite einer Saison mit Regeln, Version und Hinweis (PC)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const lineage = { id: "spur-1", title: "Probe Racing", kind: "racing", slug: "probe-racing" };
  await verwaltung(page, saison("serie-1", lineage, {
    tier: "Division 1", rules_version: 2, rules_note: "Zwei Streichergebnisse ab sofort",
    rules: { ...BASE_RULES, count_mode: "drop_n", count_n: 2, tiebreakers: ["countback", "latest_result"] },
  }));
  await page.goto("/admin/reference-series/serie-1");
  const rules = page.getByTestId("series-detail-rules");
  await expect(rules).toContainText("Regeln · Version 2");
  await expect(rules).toContainText("2 Streichergebnisse");
  await expect(rules).toContainText("Hinweis zur letzten Änderung: Zwei Streichergebnisse ab sofort");
  await expect(page.getByTestId("series-calendar")).toBeVisible();
  await dokuBild(page, `${ORT}/serien-saison-seite.png`);
});

test("Spur bearbeiten: Reihenfolge der Stufen (PC)", async ({ page }) => {
  // Das Blatt ist so hoch wie das Fenster - hoch genug, dass Titel und Stufen zugleich zu sehen sind.
  await page.setViewportSize({ width: 1440, height: 1400 });
  await grundServer(page, BOARD);
  const lineage = {
    id: "spur-4", title: "Probe Liga 4vs4", kind: "series", label: "4vs4", organizer: "Probe Veranstalter", slug: "probe-liga-4vs4", visibility: "public",
    order_index: 0, tier_order: ["Gold", "Liga 1", "Liga 2"],
    series: [
      { id: "s-gold", season: "2026", tier: "Gold", status: "active" },
      { id: "s-l1", season: "2026", tier: "Liga 1", status: "active" },
      { id: "s-l2", season: "2026", tier: "Liga 2", status: "active" },
    ],
  };
  await page.route("**/api/reference-series/admin", json({ lineages: [lineage], points_schemes: [], default_rules: BASE_RULES }));
  await page.goto("/admin/reference-series");
  await page.getByTestId("lineage-edit-spur-4").click();
  const sheet = page.getByTestId("lineage-sheet");
  await expect(sheet.getByTestId("lineage-title")).toHaveValue("Probe Liga 4vs4");
  const order = sheet.getByTestId("lineage-tier-order");
  await expect(order.locator("li")).toHaveText([/Gold/, /Liga 1/, /Liga 2/]);
  await expect(sheet.getByTestId("lineage-tier-reset")).toBeInViewport();
  await dokuBild(page, `${ORT}/serien-stufen-reihenfolge.png`);
});

// ---------------------------------------------------------------------------------------------------------------
const LIGA = { id: "spur-2", title: "Probe Rennliga", kind: "racing", slug: "probe-rennliga" };
const ABSCHLUSS = saison("serie-2", LIGA, { season: "Season 3", tier: "Division 2", rules: { ...BASE_RULES, points_mode: "organizer" } });
const ENDSTAND = [{
  key: "team-probe-loewen", kind: "team", team_name: "Probe Löwen", placement: 6, team_count: 8, placement_label: "Teamwertung",
  members: [{ name: "Probe Nachtfalke" }, { name: "Probe Beta" }, { name: "Probe Silberpfeil" }, { name: "Probe Kiesel" }],
}];

test("Saison abschließen am Handy", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await verwaltung(page, ABSCHLUSS, {
    "/close": { entries: ENDSTAND, current: null, candidates: [{ id: "ref-alt", title: "Probe Liga Season 3 (alt)", season: "Season 3" }], target_id: "ref-alt", cancelled: false, open_rounds: 1 },
  });
  await page.goto("/admin/reference-series/serie-2");
  await page.getByTestId("series-detail-close").click();
  const sheet = page.getByTestId("season-close");
  await expect(sheet.getByTestId("season-close-open")).toContainText("1 Termin ohne Ergebnis");
  await expect(sheet.getByTestId("season-close-entry-team-probe-loewen")).toContainText("Platz 6 von 8 Teams · Teamwertung");
  await expect(sheet.getByTestId("season-close-save")).toHaveText(/Referenz aktualisieren/);
  await dokuBild(page, `${ORT}/serien-saison-abschliessen.png`);
});

test("Kopf der Saison mit Referenz am Handy", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await verwaltung(page, { ...ABSCHLUSS, status: "completed" }, {
    "/close": { entries: ENDSTAND, current: { id: "ref-1", title: "Probe Rennliga Season 3", placement: 6, of: 8 }, candidates: [], cancelled: false, open_rounds: 0 },
  });
  await page.goto("/admin/reference-series/serie-2");
  await expect(page.getByTestId("series-detail-reference")).toContainText("Referenz: Platz 6 von 8 · ansehen");
  await expect(page.getByTestId("series-detail-close")).toBeVisible();
  await dokuBild(page, `${ORT}/serien-saison-kopf-referenz.png`);
});

// ---------------------------------------------------------------------------------------------------------------
const TFT = { id: "spur-3", title: "Probe TFT Masters", kind: "series", slug: "probe-tft" };
const TAGE_RULES = {
  ...BASE_RULES, points_by_place: [35, 30, 26, 23, 20, 18, 16, 14, 12, 10, 9, 8, 7, 6, 5, 4], count_mode: "best_n", count_n: 6,
  day_rounds: { count: 5, points_by_place: [8, 7, 6, 5, 4, 3, 2, 1] }, custom_bonuses: [{ key: "bingo", label: "Bingo", points: 3 }],
};
const TAGE = saison("serie-3", TFT, { season: "2026/27", rules: TAGE_RULES, default_weekday: 3, default_time: "19:00", planned_rounds: 9 });
const termin = (number, day) => ({ id: `t${number}`, position: number, code: `T${number}`, club_day: day, time: "19:00", kind: "regular", counts: true,
  state: day ? "scored" : "planned", status: day ? "scored" : "planned", weekend: number });
const TERMINE = [
  termin(1, "2026-09-17"), termin(2, "2026-09-24"), termin(3, "2026-10-01"), termin(4, "2026-10-08"), ...[5, 6, 7, 8, 9].map((number) => termin(number, null)),
];
const TAGE_KALENDER = { version: 5, today: "2026-10-20", counts: { scored: 4, planned: 5 }, hints: [], archived: [], rounds: TERMINE, planned: { planned: 9, count: 9, missing: 0 } };

test("Kalender einer TFT-Saison mit offenen Terminen (PC)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await verwaltung(page, TAGE, { "/calendar": TAGE_KALENDER });
  await page.goto("/admin/reference-series/serie-3");
  const calendar = page.getByTestId("series-calendar");
  await expect(calendar.getByTestId("calendar-round")).toHaveCount(9);
  await expect(calendar.getByTestId("series-calendar-planned")).toContainText("9 von 9");
  await expect(calendar.getByTestId("calendar-round").nth(4)).toContainText("Termin offen · 19:00");
  await dokuBild(calendar, `${ORT}/serien-termine-offen.png`);
});

const SPIELER = ["Lenz Lorem", "Nils Nachbau", "Dario Demo#TLS", "Hugo Probe", "Ada Ausgedacht", "Bea Beispiel", "Cem Muster", "Dan Demo",
  "Eli Entwurf", "Fay Fiktiv", "Gil Gedacht", "Hal Hypothese", "Ivo Imaginär", "Jil Jux", "Kim Kulisse", "Lou Lorem"];
const RUNDEN = [[2, 8, 7, 8, 7], [5, 5, 7, 7, 6], [6, 4, 8, 3, 8], [4, 8, 6, 4, 6], [8, 6, 5, 6, 3], [7, 3, 4, 5, 5], [3, 7, 3, 2, 7], [6, 5, 2, 3, 4],
  [1, 6, 5, 1, 4], [5, 2, 1, 6, 2], [4, 1, 6, 2, 1], [3, 3, 2, 1, 3], [2, 4, 3, 2, 1], [1, 2, 4, 1, 2], [7, 1, 1, 4, 1], [8, 2, 1, 1, 1]];

test("Ergebnisblatt eines Turniertags mit R1 bis R5 (PC)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const participants = SPIELER.map((name, index) => ({ id: `p${index + 1}`, name, start_number: "", default_team: "" }));
  const sums = RUNDEN.map((runden) => runden.reduce((sum, value) => sum + value, 0));
  const rows = participants.map((person, index) => ({
    participant_id: person.id, place: sums.filter((sum) => sum > sums[index]).length + 1, points_source: "scheme", marks: [],
    day_points: sums[index], day_rounds: RUNDEN[index].map((points) => ({ points })),
  })).sort((a, b) => a.place - b.place);
  await verwaltung(page, TAGE, {
    "/calendar": TAGE_KALENDER,
    "/rounds/t2/results": {
      round: TERMINE[1], series: { id: "serie-3", kind: "series", rules: TAGE_RULES }, access: { role: "board", can_publish: true }, version: 1, target: "sheet",
      participants, sheet: { status: "published", version: 1, rows, matches: [], official_table: [], official_totals: {} },
    },
    "/rounds/t2/results/preview": { version: 1, target: "sheet", can_save: true, errors: [], warnings: [], rows: [], unknown_names: [], standings: null, final: null, latest: null },
  });
  await page.goto("/admin/reference-series/serie-3");
  await page.getByTestId("results-round").filter({ hasText: "T2" }).getByTestId("results-open").click();
  const sheet = page.getByTestId("result-sheet");
  await expect(sheet.getByTestId("result-row")).toHaveCount(16);
  await expect(sheet.getByTestId("result-row").first().getByTestId("result-row-round")).toHaveCount(5);
  await expect(sheet.getByTestId("result-double-up-toggle")).toBeVisible();
  await dokuBild(sheet, `${ORT}/serien-turniertage-ergebnisblatt.png`);
});

test("Regeln der Saison: Turniertage am Handy", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await verwaltung(page, TAGE, { "/calendar": TAGE_KALENDER });
  await page.goto("/admin/reference-series/serie-3");
  await page.getByTestId("series-detail-edit").click();
  const days = page.getByTestId("series-rules-days-section");
  await expect(days).toContainText("Turniertage");
  await expect(days.locator("input[value='Bingo']")).toBeVisible();
  await days.scrollIntoViewIfNeeded();
  await dokuBild(days, `${ORT}/serien-turniertage-regeln.png`);
});

// ---------------------------------------------------------------------------------------------------------------
const RENNLIGA = { id: "spur-5", title: "Probe Rennliga", kind: "racing", slug: "probe-rennliga" };

test("Termin bearbeiten: Land aus der Strecke am Handy", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const round = { id: "r1", position: 1, code: "R1", venue: "Australien", country_code: "AU", country_auto: true, club_day: "2026-03-05", time: "20:00",
    kind: "regular", counts: true, state: "planned", status: "planned", weekend: 1 };
  await verwaltung(page, saison("serie-5", RENNLIGA, { default_time: "20:00" }), {
    "/calendar": { version: 1, today: "2026-10-20", counts: { planned: 1 }, hints: [], archived: [], rounds: [round] },
  });
  await page.goto("/admin/reference-series/serie-5");
  await page.getByTestId("series-calendar").getByTestId("round-edit").click();
  const sheet = page.getByTestId("round-sheet");
  await expect(sheet.getByTestId("round-venue")).toHaveValue("Australien");
  await expect(sheet.getByTestId("round-country-detected")).toContainText("Erkannt: Australien");
  await dokuBild(page, `${ORT}/serien-termin-land.png`);
});

test("Anpassungen in der Verwaltung am Handy", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const people = [["p-lion1", "Probe Lion Eins", "member"], ["p-ext2", "Fremd Zwei", "external"], ["p-lion2", "Probe Lion Zwei", "member"]];
  await verwaltung(page, saison("serie-6", RENNLIGA, {
    own_teams: [{ name: "Probe Löwen", aliases: [] }], team_name: "Probe Löwen",
    rules: { ...BASE_RULES, team_scoring: { enabled: true, counting_drivers: 2, guests_count: true, mode: "current_lineup" } },
    adjustments: [
      { id: "a1", kind: "participant", participant_id: "p-lion1", team: null, points: -5, reason: "Nichtteilnahme nach Anmeldung", day: "2026-10-12", round_id: "r2" },
      { id: "a2", kind: "participant", participant_id: "p-ext2", team: null, points: -5, reason: "Video fehlt", day: "2026-10-26", round_id: "r4" },
      { id: "a3", kind: "team", participant_id: null, team: "Probe Löwen", points: 4, reason: "Korrektur laut Veranstalter", day: "2026-10-27", round_id: null },
    ],
  }), {
    "/calendar": { version: 1, today: "2026-10-20", counts: {}, hints: [], archived: [], rounds: [1, 2, 3, 4].map((number) => ({
      id: `r${number}`, position: number, code: `R${number}`, venue: "Probering", club_day: `2026-10-${String(5 + number * 7).padStart(2, "0")}`, time: "20:30",
      kind: "regular", counts: true, state: "scored", status: "scored", weekend: number })) },
    "/participants": { participants: people.map(([id, name, link]) => ({ id, name, default_team: link === "member" ? "Probe Löwen" : "Fremd Rot", link, link_status: "decided" })),
      counts: { member: 2, guest: 0, external: 1, open: 0, club: 2 }, profiles: [] },
  });
  await page.goto("/admin/reference-series/serie-6");
  const section = page.getByTestId("series-adjustments-admin");
  await expect(section.getByTestId("adjustment-row")).toHaveCount(3);
  await expect(section.getByTestId("adjustment-row").first()).toContainText("Probe Lion Eins");
  await section.scrollIntoViewIfNeeded();
  await page.addStyleTag({ content: "div:has(> [data-testid='admin-menu-open']), .tls-skip-link { visibility: hidden !important; }" });
  await dokuBild(section, `${ORT}/serien-sonderregeln-anpassungen.png`);
});

// ---------------------------------------------------------------------------------------------------------------
const FAHRER = Array.from({ length: 20 }, (_, index) => `Probe Fahrer ${String(index + 1).padStart(2, "0")}`);
const TEAMS = ["Probe Löwen", "Fremd Rot", "Fremd Blau"];
const TEILNEHMER = FAHRER.map((name, index) => ({
  id: `t${index + 1}`, name, start_number: String(index + 2), default_team: index < 3 ? TEAMS[0] : TEAMS[1 + (index % 2)],
  link: index < 3 ? "guest" : "external", link_status: "decided", guest_name: index < 3 ? name : null, profile_id: null, profile_name: null, in_results: index < 18,
}));

async function teilnehmerSeite(page) {
  await page.setViewportSize({ width: 390, height: 844 });
  await verwaltung(page, saison("serie-7", RENNLIGA, { tier: "F1", team_name: "Probe Löwen" }), {
    "/participants": { participants: TEILNEHMER, counts: { member: 0, guest: 3, external: 17, open: 0, club: 0 }, profiles: [{ id: "p-anna", name: "Anna Probe" }] },
  });
  await page.goto("/admin/reference-series/serie-7");
  const section = page.getByTestId("series-participants");
  await expect(section.getByTestId("series-participants-counts")).toHaveText("0 Mitglieder · 3 Gäste · 17 Extern · 0 offen");
  return section;
}

test("Teilnehmer bearbeiten am Handy", async ({ page }) => {
  const section = await teilnehmerSeite(page);
  await section.getByTestId("participant-edit-t1").click();
  const sheet = page.getByTestId("participant-edit");
  await expect(sheet.getByTestId("participant-edit-name")).toHaveValue("Probe Fahrer 01");
  await expect(sheet.getByTestId("participant-edit-in-results")).toBeVisible();
  await dokuBild(page, `${ORT}/serien-teilnehmer-bearbeiten.png`);
});

test("Zwei Teilnehmer zusammenführen am Handy", async ({ page }) => {
  const section = await teilnehmerSeite(page);
  await section.getByTestId("participant-select-t19").check();
  await section.getByTestId("participant-select-t20").check();
  await section.getByTestId("participants-bulk-merge").click();
  const merge = page.getByTestId("participant-merge");
  await expect(merge.getByTestId("participant-merge-keep-t19")).toBeChecked();
  await expect(merge).toContainText("Probe Fahrer 20");
  await dokuBild(page, `${ORT}/serien-teilnehmer-zusammenfuehren.png`);
});

// ---------------------------------------------------------------------------------------------------------------
const ZUORDNUNG = saison("serie-8", { id: "spur-8", title: "Probe Zuordnung", kind: "racing", slug: "probe-zuordnung" }, { season: "2025", status: "planned" });
const OFFEN = [
  ["z1", "[TLS] Probe_EA", "member", "decided", "Probe Mitglied"], ["z2", "Fremd Probe", "external", "decided"], ["z3", "Gast Probe", "guest", "decided"],
  ["z4", "ProbeTag", null, "open"], ["z5", "ProbeTag2", null, "open"],
];

async function zuordnung(page) {
  await page.setViewportSize({ width: 1440, height: 1060 });
  await verwaltung(page, ZUORDNUNG, {
    "/participants": {
      participants: OFFEN.map(([id, name, link, status, profile]) => ({ id, name, link, link_status: status, profile_id: profile ? "m1" : null, profile_name: profile || null, guest_name: link === "guest" ? name : null })),
      counts: { member: 1, guest: 1, external: 1, open: 2, club: 1 }, profiles: [],
    },
    "/unknown-names": {
      profiles: [{ id: "m1", name: "Probe Mitglied" }, { id: "m2", name: "Probe Zweite" }],
      items: [
        { participant: { id: "z1", name: "[TLS] Probe_EA" }, suggestions: [{ target: "member", profile_id: "m1", label: "Probe Mitglied", reason: "Spiel-ID passt (EA-ID) – ohne Clan-Tag", strong: true }] },
        { participant: { id: "z2", name: "Fremd Probe" }, suggestions: [] },
        { participant: { id: "z3", name: "Gast Probe" }, suggestions: [] },
        { participant: { id: "z4", name: "ProbeTag" }, suggestions: [{ target: "member", profile_id: "m2", label: "Probe Zweite", reason: "Name im Profil passt", strong: false }] },
        { participant: { id: "z5", name: "ProbeTag2" }, suggestions: [] },
      ],
    },
  });
  await page.goto("/admin/reference-series/serie-8");
  const section = page.getByTestId("series-participants");
  await expect(section.getByTestId("series-participants-counts")).toHaveText("1 Mitglied · 1 Gast · 1 Extern · 2 offen");
  return section;
}

test("Teilnehmer einer Saison als Mitglied, Gast, Extern oder offen (PC)", async ({ page }) => {
  const section = await zuordnung(page);
  await expect(section.getByTestId("participant-link-z1")).toHaveText("Mitglied · Probe Mitglied");
  await expect(section.getByTestId("participant-link-z4")).toHaveText("Offen");
  await expect(section.getByTestId("series-unknown-open")).toContainText("Unbekannte Namen (2)");
  await dokuBild(page, `${ORT}/serien-zuordnung-liste.png`);
});

test("Dialog Unbekannte Namen mit Vorschlag (PC)", async ({ page }) => {
  const section = await zuordnung(page);
  await section.getByTestId("series-unknown-open").click();
  const sheet = page.getByTestId("unknown-names");
  await expect(sheet.getByTestId("unknown-names-list").locator(":scope > li")).toHaveCount(5);
  await expect(sheet.getByTestId("unknown-z1-suggestions")).toContainText("Spiel-ID passt");
  await expect(sheet.getByTestId("unknown-z1-confirm")).toBeEnabled();
  await dokuBild(page, `${ORT}/serien-zuordnung-unbekannte-namen.png`);
});

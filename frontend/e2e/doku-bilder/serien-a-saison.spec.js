const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) der Seite einer Saison in der Verwaltung (docs/handbuch/inhalte.md, Serien): Captains, Kalender
// (Verwaltung, Liste einfügen, Flaggen), Map-Pool und Partner-Plattform. Server nachgestellt, nur erfundene Namen.

const ADMIN = { id: "admin-1", username: "probe-admin", display_name: "Probe Admin", role: "superadmin", areas: ["content", "leagues", "tournaments", "club", "system"], mfa_enabled: true, auth_mfa_verified: true };
const RULES = { points_mode: "scheme", points_by_place: [25, 18, 15, 12, 10, 8, 6, 4, 2, 1], count_mode: "all", tiebreakers: ["countback", "latest_result"] };
const EMPTY_CALENDAR = { version: 1, today: "2026-10-20", counts: {}, hints: [], archived: [], rounds: [] };

function series(id, lineage, extra = {}) {
  return {
    id, season: "2026", status: "active", rules_version: 1, rules: RULES, publish_mode: "review", default_weekday: 3, default_time: "20:30",
    lineage: { id: `spur-${id}`, slug: `probe-${id}`, ...lineage }, access: { role: "board", can_publish: true }, ...extra,
  };
}

/** Saison `item` mit leeren Abschnitten - einzelne Abschnitte füllt der Test selbst. */
async function saisonServer(page, item, calendar = EMPTY_CALENDAR) {
  const json = await grundServer(page, ADMIN);
  const base = `**/api/reference-series/admin/series/${item.id}`;
  await page.route(base, json(item));
  await page.route(`${base}/calendar`, json(calendar));
  await page.route(`${base}/staff`, json({ staff: [], publish_mode: item.publish_mode }));
  await page.route(`${base}/participants`, json({ participants: [], profiles: [], counts: { member: 0, guest: 0, external: 0, open: 0, club: 0 } }));
  return json;
}

async function pc(page) {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.clock.setFixedTime(new Date("2026-10-20T10:00:00+02:00"));
}

/** Bilder mit loading="lazy" laden erst im Bild - für einen Ausschnitt sofort laden und abwarten. */
async function bilderGeladen(locator) {
  await locator.evaluate(async (root) => {
    const images = [...root.querySelectorAll("img")];
    for (const image of images) image.loading = "eager";
    await Promise.all(images.map((image) => (image.complete ? null : new Promise((done) => { image.onload = done; image.onerror = done; }))));
  });
}

test.beforeEach(async ({ page: _page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
});

test("Captains einer Saison", async ({ page }) => {
  await pc(page);
  const item = series("captain", { title: "Probe Captain Liga", kind: "racing" });
  const json = await saisonServer(page, item);
  await page.route("**/api/reference-series/admin/series/captain/staff", json({
    publish_mode: "review",
    staff: [{ id: "st-1", user_id: "u-1", name: "Probe Captain", valid_until: "2027-12-31", is_valid: true, can_publish: false, publishes_directly: false, mfa_enabled: true, account_active: true, is_member: true }],
  }));
  await page.goto("/admin/reference-series/captain");
  const section = page.getByTestId("series-staff");
  await expect(section.getByTestId("series-staff-list")).toContainText("Probe Captain");
  await expect(section.getByTestId("series-staff-list")).toContainText("Einträge sind Entwürfe, der Vorstand gibt frei");
  await expect(section.getByTestId("series-staff-submit")).toBeVisible();
  await dokuBild(section, "docs/assets/serien/serien-captains.png");
});

const KALENDER = series("kalender", { title: "Probe Kalender", kind: "racing", label: "F1" }, { season: "2026/27", planned_rounds: 5 });
const ROUNDS = [
  { id: "r1", position: 1, code: "R1", club_day: "2026-11-05", time: "20:30", venue: "Probering", status: "planned", state: "planned", counts: true, kind: "regular" },
  { id: "r2", position: 2, code: "R2", club_day: "2026-11-12", time: "19:00", venue: "Teststadt", status: "planned", state: "planned", counts: true, kind: "regular" },
  { id: "r3", position: 3, code: "R3", club_day: "2026-11-21", time: "20:30", venue: "Beispielpark", status: "postponed", state: "postponed", original_club_day: "2026-11-19", counts: true, kind: "regular" },
  { id: "r4", position: 4, code: "R4", club_day: "2027-01-07", time: "20:30", venue: "Musterkurs", status: "cancelled", state: "cancelled", counts: true, kind: "regular" },
  { id: "r5", position: 5, code: "R5", club_day: "2027-01-14", time: "20:30", venue: "Nordring", status: "planned", state: "planned", counts: true, kind: "final" },
];

test("Kalender der Saison: verschoben und abgesagt", async ({ page }) => {
  await pc(page);
  await saisonServer(page, KALENDER, { ...EMPTY_CALENDAR, version: 5, rounds: ROUNDS, counts: { planned: 3, postponed: 1, cancelled: 1 } });
  await page.goto("/admin/reference-series/kalender");
  const rounds = page.getByTestId("calendar-round");
  await expect(rounds).toHaveCount(5);
  await expect(rounds.nth(2)).toContainText("ursprünglich");
  await expect(rounds.nth(2).getByTestId("round-state")).toHaveText("Verschoben");
  await expect(rounds.nth(3).getByTestId("round-state")).toHaveText("Abgesagt");
  await expect(rounds.nth(4)).toContainText("Finale");
  await dokuBild(page, "docs/assets/serien/serien-kalender-verwaltung.png");
});

test("Terminliste einfügen mit Vorschau", async ({ page }) => {
  await pc(page);
  const json = await saisonServer(page, KALENDER);
  await page.route("**/api/reference-series/admin/series/kalender/rounds/paste", json({
    errors: [], count: 4, rows: [
      { line: 1, code: "R1", day: "2026-11-05", time: "20:30", venue: "Probering" },
      { line: 2, code: "R2", day: "2026-11-12", time: "19:00", venue: "Teststadt" },
      { line: 3, code: "R3", day: "2026-11-19", time: "20:30", venue: "Beispielpark", derived_day: true },
      { line: 4, code: "R4", day: "2027-01-07", time: "20:30", venue: "Musterkurs" },
    ],
  }));
  await page.goto("/admin/reference-series/kalender");
  await expect(page.getByTestId("calendar-empty")).toBeVisible();
  await page.getByTestId("calendar-paste").click();
  await page.getByTestId("paste-text").fill("R1 · 05.11. · Probering\nR2 · 12.11. 19:00 · Teststadt\nR3 Beispielpark\nR4 · 07.01. · Musterkurs");
  await page.getByTestId("paste-submit").click();
  const preview = page.getByTestId("paste-preview");
  await expect(preview).toContainText("aus dem Wochentag");
  await expect(preview).toContainText("Musterkurs");
  await expect(page.getByTestId("paste-submit")).toHaveText("4 Termine übernehmen");
  await dokuBild(page, "docs/assets/serien/serien-kalender-einfuegen.png");
});

const GP = [
  ["Australien", "AU"], ["China (Shanghai)", "CN"], ["Suzuka", "JP"], ["Bahrain", "BH"], ["Saudi-Arabien", "SA"], ["USA (Miami)", "US"],
  ["Imola", "IT"], ["Monaco", "MC"], ["Spanien (Barcelona)", "ES"], ["Kanada", "CA"], ["Österreich", "AT"], ["Silverstone", "GB"],
  ["Spa-Francorchamps", "BE"], ["Ungarn", "HU"], ["Zandvoort", "NL"], ["Monza", "IT"], ["Aserbaidschan", "AZ"], ["Singapur", "SG"],
  ["COTA", "US"], ["Mexiko", "MX"], ["Interlagos", "BR"], ["Las Vegas", "US"], ["Lusail", "QA"], ["Yas Marina", "AE"],
];

test("Kalender einer Rennliga mit 24 Flaggen", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.clock.setFixedTime(new Date("2026-04-09T10:00:00+02:00"));
  const item = series("flaggen", { title: "Probe Rennliga", kind: "racing", label: "F1" }, { default_time: "20:00", planned_rounds: 24 });
  const start = Date.UTC(2026, 2, 5);
  const rounds = GP.map(([venue, country], index) => {
    const state = index < 5 ? "scored" : index === 5 ? "today" : "planned";
    return {
      id: `g${index + 1}`, position: index + 1, code: `R${index + 1}`, club_day: new Date(start + index * 7 * 86400000).toISOString().slice(0, 10),
      time: "20:00", venue, country_code: country, country_auto: true, status: state === "scored" ? "scored" : "planned", state, counts: true, kind: "regular",
    };
  });
  await saisonServer(page, item, { ...EMPTY_CALENDAR, today: "2026-04-09", rounds, counts: { today: 1, planned: 18, scored: 5 } });
  await page.goto("/admin/reference-series/flaggen");
  const section = page.getByTestId("series-calendar");
  await expect(section.getByTestId("calendar-round")).toHaveCount(24);
  await expect(section.getByTestId("calendar-round").nth(5).getByTestId("round-state")).toHaveText("Heute");
  await expect(section.getByTestId("calendar-round").nth(23)).toContainText("Yas Marina");
  await expect(section.getByTestId("country-flag")).toHaveCount(24);
  await bilderGeladen(section);
  await dokuBild(section, "docs/assets/serien/serien-kalender-flaggen.png");
});

/** Vorschaubild einer erfundenen Map: Himmel und Silhouette in einer Farbe (als data:-Adresse, ohne Server). */
function mapBild(color) {
  const towers = [8, 14, 6, 18, 11, 16, 7, 13, 9, 17, 10, 15].map((height, index) => `<rect x="${index * 13}" y="${90 - height * 4}" width="11" height="${height * 4}"/>`).join("");
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90"><rect width="160" height="90" fill="#101418"/><g fill="${color}" opacity="0.75">${towers}</g></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

test("Map-Pool der Saison", async ({ page }) => {
  await pc(page);
  const MODI = { hafen: ["stellung", "snd"], glut: ["stellung", "kontrolle"], kupfer: ["stellung", "snd", "kontrolle"], nebel: ["snd", "kontrolle"], sturm: ["snd"] };
  const item = series("maps", { title: "Probe Liga 4vs4", kind: "team_league", game_id: "spiel-1" }, { stage: "Division 1" });
  const json = await saisonServer(page, item);
  const library = [
    { id: "hafen", name: "Hafenkante", color: "#2f7fa8" }, { id: "glut", name: "Glutsenke", color: "#b0442c" },
    { id: "kupfer", name: "Kupfermine", color: "#b8742c" }, { id: "nebel", name: "Nebelwerk", color: "#8a8f96" }, { id: "sturm", name: "Sturmdeck", color: "#4256b0" },
  ].map(({ color, ...map }) => ({ ...map, slug: map.id, image_url: mapBild(color), status: "active", modes: MODI[map.id] }));
  const byId = Object.fromEntries(library.map((map) => [map.id, map]));
  const group = (mode, label, ids) => ({ mode, label, maps: ids.map((id) => ({ map_id: id, slug: id, name: byId[id].name, image_url: byId[id].image_url })) });
  await page.route("**/api/map-pools/reference-series/maps", json({
    game: { id: "spiel-1", name: "Probe Shooter", modes: [{ mode: "stellung", label: "Stellung" }, { mode: "snd", label: "Suchen & Zerstören" }, { mode: "kontrolle", label: "Kontrolle" }] },
    library,
    pool: { id: "pool-1", version: 2, saved_at: "2026-10-20T18:00:00Z", origin: "reference_series", modes: [
      group("stellung", "Stellung", ["hafen", "glut", "kupfer"]), group("snd", "Suchen & Zerstören", ["nebel", "hafen", "sturm", "kupfer"]), group("kontrolle", "Kontrolle", ["glut", "nebel"]),
    ] },
    previous: { id: "pool-0", version: 1, origin: "reference_series", source_season: "2025", modes: [group("snd", "Suchen & Zerstören", ["hafen", "nebel"])] },
    default_pool: null,
  }));
  await page.goto("/admin/reference-series/maps");
  const section = page.getByTestId("series-map-pool");
  await expect(section).toContainText("Map-Pool der Saison");
  await expect(section).toContainText("Version 2");
  for (const name of ["Hafenkante", "Glutsenke", "Kupfermine", "Nebelwerk", "Sturmdeck"]) await expect(section.getByText(name).first()).toBeVisible();
  await bilderGeladen(section);
  await dokuBild(section, "docs/assets/serien/serien-map-pool-saison.png");
});

// Partner-Plattform einer Turnierserie (#1964): Quelle einrichten, Vorschau mit Abweichungen, nach dem Übernehmen.
const MASTERS = series("masters", { title: "Probe Masters", kind: "series" }, { season: "2026/27" });
const SOURCE = { platform: "tft_dashboard", base_url: "https://tft.pineapps.at", series_ref: "7", series_name: "Probe Masters 2026/27", partner_id: "partner-a" };
const rounds = (points) => points.map((value) => ({ points: value }));
const placed = (points) => points.map((value, index) => ({ points: value, place: (index % 4) + 1, lobby: (index % 2) + 1 }));
const VORSCHAU = [
  { ref: "901", name: "Turnier 1 - Probe Masters - Online", club_day: "2026-09-25", double_up: false, finished: true, state: "changed", action: "assign",
    round: { id: "t1", code: "T1", position: 1 }, sheet: { status: "published", version: 2 }, expected_version: 2, target: "pending_draft", fingerprint: "f901",
    counts: { players: 6, rounds: 3, lobbies: 4, bots: 1, guests: 1 }, unknown_names: [{ name: "Dario Demo#1234" }, { name: "Ella Erfunden" }, { name: "Finn Fiktiv#EUW" }],
    errors: [], warnings: [], error: null, changes: [
      { participant_id: "p-ada", name: "Ada Ausgedacht", kind: "changed", fields: { day_points: [null, 23], day_rounds: [rounds([8, 7, 8]), placed([8, 7, 8])] } },
      { participant_id: "p-bruno", name: "Bruno Beispiel", kind: "changed", fields: { day_points: [null, 21], day_rounds: [rounds([7, 6, 8]), placed([7, 6, 8])] } },
      { participant_id: "neu:dario", name: "Dario Demo#1234", kind: "added" },
      { participant_id: "p-cleo", name: "Cleo Muster#TLS", kind: "changed", fields: { place: [3, 4], day_points: [null, 18], day_rounds: [rounds([6, 6, 6]), placed([6, 6, 6])] } },
      { participant_id: "neu:ella", name: "Ella Erfunden", kind: "added" },
      { participant_id: "neu:finn", name: "Finn Fiktiv#EUW", kind: "added" },
    ] },
  { ref: "902", name: "Turnier 2 - DOUBLE UP - Probe Halle", club_day: "2026-10-16", double_up: true, finished: true, state: "new", action: "new", round: null, sheet: null,
    expected_version: 0, target: "sheet", fingerprint: "f902", counts: { players: 8, rounds: 2, lobbies: 2, bots: 0, guests: 1 },
    unknown_names: ["Gina", "Hugo", "Ines", "Jan", "Kai"].map((name) => ({ name: `${name} Probe` })), changes: [], errors: [], warnings: [], error: null },
  { ref: "903", name: "Turnier 3 - Probe Masters - Finale", club_day: "2026-12-11", double_up: false, finished: false, state: "new_round", action: "new", round: null, sheet: null,
    expected_version: 0, target: null, fingerprint: "f903", counts: null, unknown_names: [], changes: [], errors: [], warnings: [], error: null },
];
const UEBERNOMMEN = [
  { ...VORSCHAU[0], state: "same", target: null, changes: [], unknown_names: [] },
  { ...VORSCHAU[1], state: "same", target: null, round: { id: "t2", code: "T2", position: 2 }, unknown_names: [] },
  { ...VORSCHAU[2], state: "waiting", round: { id: "t3", code: "T3", position: 3 } },
];

async function partnerServer(page, source) {
  const json = await saisonServer(page, MASTERS);
  const url = "**/api/reference-series/admin/series/masters/partner-source";
  const state = { applied: false };
  await page.route(url, json({
    source, partners: [{ id: "partner-a", name: "Probe Ananas", role: "organizer" }, { id: "partner-b", name: "Probe Kokos", role: "contributor" }],
    choices: [{ key: "tft_dashboard", label: "TFT-Dashboard", provider: "PineApps", base_urls: ["https://tft.pineapps.at"] }],
  }));
  await page.route(`${url}/series**`, json({ items: [{ ref: "7", name: "Probe Masters 2026/27" }, { ref: "6", name: "Probe Masters 2025/26" }] }));
  await page.route(`${url}/preview`, (route) => json({ items: state.applied ? UEBERNOMMEN : VORSCHAU })(route));
  await page.route(`${url}/apply`, (route) => {
    state.applied = true;
    return json({ items: [{ ref: "901", status: "saved" }, { ref: "902", status: "saved" }, { ref: "903", status: "saved" }], created_participants: [], open_unknown: false })(route);
  });
  return state;
}

test("Partner-Plattform: Quelle einrichten", async ({ page }) => {
  await pc(page);
  await partnerServer(page, null);
  await page.goto("/admin/reference-series/masters");
  const section = page.getByTestId("series-partner-source");
  await section.getByTestId("partner-source-platform").selectOption("tft_dashboard");
  await expect(section.getByTestId("partner-source-series").locator("option", { hasText: "Probe Masters 2026/27" })).toHaveCount(1);
  await section.getByTestId("partner-source-series").selectOption("7");
  await expect(section.getByTestId("partner-source-base")).toHaveValue("https://tft.pineapps.at");
  await expect(section.getByTestId("partner-source-partner")).toHaveValue("partner-a");
  await expect(section.getByTestId("partner-source-save")).toBeEnabled();
  await dokuBild(section, "docs/assets/serien/serien-partner-plattform-einrichten.png");
});

for (const [width, height, datei] of [[1440, 900, "serien-partner-plattform-vorschau"], [390, 844, "serien-partner-plattform-handy"]]) {
  test(`Partner-Plattform: Vorschau mit Abweichungen (${width} px)`, async ({ page }) => {
    // Am Handy ein hohes Fenster: so passt der ganze Abschnitt unter die feste Kopfleiste.
    await page.setViewportSize({ width, height: width < 600 ? 1400 : height });
    await page.clock.setFixedTime(new Date("2026-10-20T10:00:00+02:00"));
    await partnerServer(page, SOURCE);
    await page.goto("/admin/reference-series/masters");
    const section = page.getByTestId("series-partner-source");
    await section.getByTestId("partner-source-fetch").click();
    const items = section.getByTestId("partner-item");
    await expect(items).toHaveCount(3);
    await expect(items.nth(0)).toContainText("Abweichungen");
    await items.nth(0).getByTestId("partner-item-pick").check();
    await items.nth(0).getByTestId("partner-item-changes").locator("summary").click();
    await expect(items.nth(0).getByTestId("partner-item-changes")).toContainText("Cleo Muster#TLS");
    await expect(items.nth(1)).toContainText("Double Up");
    await expect(items.nth(2)).toContainText("Neuer Termin");
    await expect(section.getByTestId("partner-source-apply")).toHaveText("Übernehmen (3)");
    await section.evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY - 80));
    await dokuBild(section, `docs/assets/serien/${datei}.png`);
  });
}

test("Partner-Plattform: nach dem Übernehmen", async ({ page }) => {
  await pc(page);
  const state = await partnerServer(page, SOURCE);
  await page.goto("/admin/reference-series/masters");
  const section = page.getByTestId("series-partner-source");
  await section.getByTestId("partner-source-fetch").click();
  await section.getByTestId("partner-source-apply").click();
  const items = section.getByTestId("partner-item");
  await expect(items.nth(0)).toContainText("Übernommen");
  await expect(items.nth(1)).toContainText("Übernommen");
  await expect(items.nth(2)).toContainText("Noch offen");
  expect(state.applied).toBe(true);
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(0, { timeout: 10_000 });
  await dokuBild(section, "docs/assets/serien/serien-partner-plattform-uebernommen.png");
});

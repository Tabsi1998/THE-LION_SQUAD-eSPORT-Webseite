const fs = require("node:fs");
const path = require("node:path");
const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) der öffentlichen Seiten zu Serien (docs/handbuch/inhalte.md): „Läuft gerade“ und „Serien & Ligen“
// auf der Referenzen-Übersicht, Kopf der Serienseite mit Partner und Logo, Vereins-Garage, Vollbild der Original-Bilder
// und „Ligen und Serien mit uns“ auf der Partnerseite. Server nachgestellt, nur erfundene Namen und selbst gezeichnete
// Logos bzw. Ergebnis-Bilder.

test.beforeEach(async ({ page: _page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
});

/** Selbst gezeichnetes Logo als data:-Adresse - kein Server, keine fremde Marke. */
function svgLogo(body, width, height) {
  return `data:image/svg+xml;utf8,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${body}</svg>`)}`;
}
const SPUR_LOGO = svgLogo('<rect width="120" height="48" rx="24" fill="#e8642a"/><text x="60" y="32" font-family="Arial" font-weight="700" font-size="22" fill="#fff" text-anchor="middle">PKL</text>', 120, 48);
const SAISON_LOGO = svgLogo('<circle cx="40" cy="40" r="36" fill="#7c5cff"/><text x="40" y="54" font-family="Arial" font-weight="700" font-size="40" fill="#fff" text-anchor="middle">2</text><text x="88" y="52" font-family="Arial" font-weight="700" font-size="26" fill="#7c5cff">SEASON</text>', 200, 80);
const ANANAS_LOGO = svgLogo('<rect x="2" y="4" width="20" height="28" rx="9" fill="#f2b705"/><path d="M8 4 L12 -2 L16 4" stroke="#3a7d44" stroke-width="3" fill="none"/><text x="28" y="24" font-family="Arial" font-weight="700" font-size="14" fill="#f2b705">ANANAS</text>', 96, 34);

/** Ausschnitt der Seite von der Oberkante von `oben` bis zur Unterkante von `unten` (dokuBild kennt nur ganze Elemente). */
async function dokuAusschnitt(page, oben, unten, datei, { rand = 16 } = {}) {
  await oben.waitFor({ state: "visible" });
  await unten.waitFor({ state: "visible" });
  await page.evaluate(() => document.fonts.ready);
  if (process.env.DOKU_BILDER !== "1") return;
  await oben.evaluate((element) => element.scrollIntoView({ block: "center" }));
  await page.addStyleTag({ content: "[data-sonner-toaster], [data-testid='scroll-top-btn'] { display: none !important; }" });
  const top = await oben.boundingBox();
  const bottom = await unten.boundingBox();
  const viewport = page.viewportSize();
  const x = Math.max(0, Math.min(top.x, bottom.x) - rand);
  const y = Math.max(0, top.y - rand);
  const clip = { x, y, width: Math.min(viewport.width - x, Math.max(top.x + top.width, bottom.x + bottom.width) - x + rand), height: bottom.y + bottom.height - y + rand };
  const out = path.resolve(__dirname, "../../..", datei);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await page.screenshot({ path: out, clip, animations: "disabled" });
}

// ---------------------------------------------------------------- Referenzen-Übersicht

async function referenzenServer(page, { running = [], lineages = [] }) {
  const json = await grundServer(page, null);
  await page.route("**/api/references", json({ items: [], summary: {}, showcase: null }));
  await page.route("**/api/reference-series/public/running", json({ today: "2026-10-16", items: running }));
  await page.route("**/api/reference-series/public/lineages", json({ items: lineages }));
}

test("Läuft gerade: drei laufende Saisons, eine davon heute", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.clock.setFixedTime(new Date("2026-10-16T10:00:00+02:00"));
  await referenzenServer(page, { running: [
    { lineage: { title: "Probe Masters Serie", slug: "probe-masters", kind: "series", label: null, game_name: "Probe Taktik" }, game: { name: "Probe Taktik", short_name: "PT" },
      series: { season: "Saison 3", tier: null, title: null, season_slug: "saison-3" }, progress: { total: 5, scored: 2 },
      next: { code: "R3", title: null, club_day: "2026-10-16", time: "20:00", state: "today" }, today: true, club: { rank: 5, of: 12 } },
    { lineage: { title: "Probe Liga Teamspiel", slug: "probe-liga", kind: "team_league", label: "4vs4", game_name: "Probe Shooter" }, game: { name: "Probe Shooter", short_name: "PS" },
      series: { season: "2026", tier: "Division 2", title: null, season_slug: "2026-division-2" }, progress: { total: 7, scored: 3 },
      next: { code: "ST4", title: null, club_day: "2026-10-22", time: null, state: "planned" }, today: false, club: { rank: 3, of: 8 } },
    { lineage: { title: "Probe Racing F1", slug: "probe-racing", kind: "racing", label: "F1", game_name: "Probe Racer" }, game: { name: "Probe Racer", short_name: "PR" },
      series: { season: "2026", tier: "Liga 1", title: null, season_slug: "2026-liga-1" }, progress: { total: 10, scored: 6 },
      next: { code: "R7", title: null, club_day: "2026-10-23", time: "20:00", state: "planned" }, today: false, club: { rank: 2, of: 8 } },
  ] });
  await page.goto("/references");
  const section = page.getByTestId("references-running");
  await expect(section).toContainText("Läuft gerade");
  await expect(section).toContainText("3 laufende Saisons");
  await expect(section.getByTestId("running-today-badge")).toHaveCount(1);
  await expect(section.getByTestId("running-card-probe-racing-2026-liga-1")).toContainText("6 von 10 Rennen gewertet");
  await dokuBild(section, "docs/assets/serien/serien-laeuft-gerade.png");
});

test("Serien & Ligen: Karte mit Logo der Spur, daneben eine Spur ohne Logo", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.clock.setFixedTime(new Date("2026-10-16T10:00:00+02:00"));
  await referenzenServer(page, { lineages: [
    { lineage: { title: "Probe Ball Cup", slug: "probe-ball-cup", kind: "series", label: null, organizer: "Probe Verband", game_name: "Probe Ball" }, game: null, seasons: [
      { season: "2025", tier: "Gesamt", title: null, season_slug: "2025", status: "completed", club: null, reference_ids: [] },
      { season: "2026", tier: "Gesamt", title: null, season_slug: "2026", status: "active", club: null, reference_ids: [] },
    ] },
    { lineage: { title: "Probe Kiwi Liga", slug: "probe-kiwi-liga", kind: "racing", label: "F1", organizer: "Probe Feige", game_name: "Probe Racer", logo_url: SPUR_LOGO,
      organizers: [{ id: "partner-feige", slug: "probe-feige", name: "Probe Feige" }], tier_order: ["Liga 1", "Liga 2"] }, game: null, seasons: [
      { season: "Season 1", tier: "Liga 2", title: null, season_slug: "season-1-liga-2", status: "completed", club: null, reference_ids: [] },
      { season: "Season 2", tier: "Liga 1", title: null, season_slug: "season-2-liga-1", status: "active", club: null, reference_ids: [] },
    ] },
  ] });
  await page.goto("/references");
  const section = page.getByTestId("references-series");
  const kiwi = section.getByTestId("references-lineage-probe-kiwi-liga");
  await expect(kiwi.getByTestId("references-lineage-logo")).toBeVisible();
  await expect(kiwi).toContainText("Aufstieg");
  await expect(kiwi.getByTestId("partner-host-badge")).toContainText("Probe Feige");
  await expect(section.getByTestId("references-lineage-probe-ball-cup").getByTestId("references-lineage-logo")).toHaveCount(0);
  await dokuBild(section, "docs/assets/serien/serien-logo-uebersicht.png");
});

// ---------------------------------------------------------------- Partnerseite

test("Partnerseite: Ligen und Serien mit uns", async ({ page }) => {
  // Schmales Fenster: der Abschnitt ist eine Spalte - so steht er ohne leere Fläche daneben im Bild.
  await page.setViewportSize({ width: 540, height: 900 });
  await page.clock.setFixedTime(new Date("2026-10-16T10:00:00+02:00"));
  const json = await grundServer(page, null);
  await page.route("**/api/partners/probe-ananas", json({
    id: "partner-ananas", slug: "probe-ananas", name: "Probe Ananas", kind: "Partner", since: "2025", logo_url: ANANAS_LOGO,
    about: "Erfundener Partner für die Doku.", links: [], tools: [], news: [], twitch: { configured: false, live: false }, discord: { enabled: false },
    shared: { events: [], tournaments: [], references: [], series: [{
      lineage: { title: "Probe Ananas Liga", slug: "probe-ananas-liga", kind: "series", label: null, game_name: "Probespiel" }, role: "organizer", running: true,
      seasons: [
        { season: "2026", tier: "Division 1", title: null, season_slug: "2026-division-1", status: "active", running: true, club: { rank: 2, of: 18 } },
        { season: "2025", tier: "Division 1", title: null, season_slug: "2025-division-1", status: "completed", running: false, club: { rank: 3, of: 16 } },
      ],
    }] },
  }));
  await page.goto("/partners/probe-ananas");
  const section = page.getByTestId("partner-series");
  await expect(section).toContainText("Probe Ananas Liga");
  await expect(section).toContainText("2026 · Division 1");
  await expect(section).toContainText("2025 · Division 1");
  await section.evaluate((element) => element.scrollIntoView({ block: "center" }));
  await dokuBild(section, "docs/assets/serien/serien-partner-partnerseite.png");
});

// ---------------------------------------------------------------- Serienseite

/** Serienseite öffnen; `routen` richtet weitere Antworten ein (nach der Grundlage, damit sie Vorrang haben). */
async function serienSeite(page, lineageSlug, seasonSlug, body, routen = null) {
  const json = await grundServer(page, null);
  await page.route(`**/api/reference-series/public/${lineageSlug}/${seasonSlug}`, json(body));
  if (routen) await routen();
  await page.goto(`/references/series/${lineageSlug}/${seasonSlug}`);
  await expect(page.getByTestId("series-page")).toBeVisible();
}

test("Serienseite: veranstaltet von Partner mit Logo, darunter die Mitwirkenden", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.clock.setFixedTime(new Date("2026-10-12T10:00:00+02:00"));
  const rounds = Array.from({ length: 6 }, (_, index) => ({
    id: `t${index + 1}`, position: index + 1, code: `R${index + 1}`, venue: index === 3 ? "Testkurs" : null,
    club_day: new Date(Date.UTC(2026, 8, 25 + index * 7)).toISOString().slice(0, 10), time: "20:30", state: index < 3 ? "scored" : "planned", kind: "regular", counts: true,
  }));
  await serienSeite(page, "probe-ananas-liga", "2026-division-1", {
    lineage: { title: "Probe Ananas Liga", slug: "probe-ananas-liga", kind: "series", label: "1vs1", organizer: "Probe Ananas", game_name: "Probespiel" },
    series: { season: "2026", tier: "Division 1", title: null, season_slug: "2026-division-1", status: "active" },
    partners: {
      organizers: [{ id: "partner-ananas", slug: "probe-ananas", name: "Probe Ananas", logo_url: ANANAS_LOGO }],
      contributors: [{ id: "partner-kokos", slug: "probe-kokos", name: "Probe Kokos" }, { id: "partner-mango", slug: "probe-mango-getraenke", name: "Probe Mango Getränke" }],
    },
    rules: { points_mode: "scheme", points_by_place: [25, 18, 15, 12, 10, 8, 6, 4, 2, 1], count_mode: "all", tiebreakers: ["countback"] },
    today: "2026-10-12", progress: { total: 6, scored: 3, cancelled: 0, remaining: 3, next: rounds[3] }, rounds, standings: { round_id: "t3", rows: [] }, final: null,
  });
  const organizers = page.getByTestId("series-organizers");
  await expect(organizers).toContainText("Probe Ananas");
  await expect(organizers.getByTestId("series-organizer-logo")).toBeVisible();
  await expect(page.getByTestId("series-contributors")).toContainText("Probe Mango Getränke");
  await expect(page.getByTestId("series-progress")).toContainText("3 von 6");
  await dokuAusschnitt(page, page.locator("[data-testid='series-page'] h1").locator(".."), page.getByTestId("series-next").or(page.getByTestId("series-progress")).last(), "docs/assets/serien/serien-partner-kopf.png");
});

test("Serienseite am Handy: Saison-Logo im Kopf", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.clock.setFixedTime(new Date("2026-03-10T10:00:00+01:00"));
  const rounds = [["R1", "2026-03-08", "scored"], ["R2", "2026-03-15", "planned"], ["R3", "2026-03-22", "planned"]].map(([code, day, state], index) => ({
    id: `k${index + 1}`, position: index + 1, code, venue: "Probe Bahn", club_day: day, time: "20:00", state: index === 0 ? "cancelled" : state, kind: "regular", counts: true,
  }));
  await serienSeite(page, "probe-kiwi-liga", "season-2-liga-1", {
    lineage: { title: "Probe Kiwi Liga", slug: "probe-kiwi-liga", kind: "racing", label: "F1", organizer: "Probe Feige", game_name: "Probe Racer", logo_url: SPUR_LOGO },
    series: { season: "Season 2", tier: "Liga 1", title: null, season_slug: "season-2-liga-1", status: "active", logo_url: SAISON_LOGO },
    partners: { organizers: [{ id: "partner-feige", slug: "probe-feige", name: "Probe Feige" }], contributors: [] },
    rules: { points_mode: "scheme", points_by_place: [25, 18, 15, 12, 10, 8, 6, 4, 2, 1], count_mode: "all", tiebreakers: ["countback"] },
    today: "2026-03-10", progress: { total: 2, scored: 0, cancelled: 1, remaining: 2, next: rounds[1] }, rounds, standings: { round_id: null, rows: [] }, final: null,
    racing: {
      seasons: [
        { season: "Season 2", tier: "Liga 1", title: null, season_slug: "season-2-liga-1", status: "active", current: true },
        { season: "Season 1", tier: "Liga 2", title: null, season_slug: "season-1-liga-2", status: "completed", current: false },
      ],
      team_scoring: { enabled: false }, teams: null, drivers: {}, club_teams: ["Probe Löwen"], club_drivers: [],
    },
  });
  const logo = page.getByTestId("series-page-logo");
  await expect(logo).toBeVisible();
  await expect(page.locator("[data-testid='series-page'] h1")).toContainText("Probe Kiwi Liga");
  await expect(page.getByRole("navigation", { name: "Saisons und Ligen" })).toContainText("Season 1 · Liga 2");
  await dokuBild(page, "docs/assets/serien/serien-logo-serienseite.png");
});

// ---------------------------------------------------------------- Rennliga mit 24 Rennen, fünf gewertet

const GP = [
  ["Probering Nord", "AU"], ["Shanghai", "CN"], ["Suzuka", "JP"], ["Bahrain", "BH"], ["Dschidda", "SA"], ["Miami", "US"], ["Imola", "IT"], ["Monaco", "MC"],
  ["Barcelona", "ES"], ["Montreal", "CA"], ["Spielberg", "AT"], ["Silverstone", "GB"], ["Spa", "BE"], ["Budapest", "HU"], ["Zandvoort", "NL"], ["Monza", "IT"],
  ["Baku", "AZ"], ["Singapur", "SG"], ["Austin", "US"], ["Mexiko-Stadt", "MX"], ["Interlagos", "BR"], ["Las Vegas", "US"], ["Lusail", "QA"], ["Yas Marina", "AE"],
];
const SCHEME = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];
// Fahrer: Schlüssel, Name, Team, Vereinsmitglied. Gäste fahren für ein Vereinsteam, sind aber keine Mitglieder.
const FAHRER = [
  ["mira", "Mira Stahl", "Probe Löwen", true], ["kai", "Kai Funke", "Probe Löwen", true],
  ["gast1", "Gast Eins", "Probe-DarkFriday", false], ["ben", "Ben Drift", "Probe-DarkFriday", true],
  ["gast2", "Gast Zwei", "Probe Löwen Academy", false], ["jon", "Jon Wirbel", "Probe Löwen Academy", true],
  ...["Falke Motorsport", "Rotor Racing", "Blaupfeil GP", "Kometen Team", "Nordlicht F1", "Eisbär Racing", "Sturm GP"].flatMap((team, index) => [
    [`f${index}a`, `Fremd ${String.fromCharCode(65 + index)}1`, team, false], [`f${index}b`, `Fremd ${String.fromCharCode(65 + index)}2`, team, false],
  ]),
];
// Platz je gewertetem Rennen (Index in FAHRER → Platz) und Startplatz: Mira gewinnt R2, verliert in R1 und R4 Plätze.
const ZIEL = [
  [13, 15, 2, 20, 4, 11, 12, 1, 3, 5, 6, 7, 8, 9, 10, 14, 16, 17, 18, 19],
  [1, 8, 5, 18, 9, 14, 2, 3, 4, 6, 7, 10, 11, 12, 13, 15, 16, 17, 19, 20],
  [15, 6, 4, 12, 13, 16, 1, 2, 3, 5, 7, 8, 9, 10, 11, 14, 17, 18, 19, 20],
  [11, 9, 3, 17, 14, 10, 1, 2, 4, 5, 6, 7, 8, 12, 13, 15, 16, 18, 19, 20],
  [4, 13, 1, 20, 11, 16, 2, 3, 5, 6, 7, 8, 9, 10, 12, 14, 15, 17, 18, 19],
];
const START = [[5, 12], [5, 3], [20, 4], [3, 9], [10, 9]];

function rennligaBody({ originals = null } = {}) {
  const rounds = GP.map(([venue, country], index) => ({
    id: `r${index + 1}`, position: index + 1, code: `R${index + 1}`, venue, country_code: country,
    club_day: new Date(Date.UTC(2026, 2, 5 + index * 7)).toISOString().slice(0, 10), time: "20:00", state: index < 5 ? "scored" : "planned", kind: "regular", counts: true,
  }));
  const rows = FAHRER.map(([key, name, , member], driver) => {
    const results = ZIEL.map((places, race) => {
      const place = places[driver];
      const grid = driver < 2 ? START[race][driver] : null;
      return { round_id: `r${race + 1}`, place, points: SCHEME[place - 1] || 0, marks: [], counted: true, dropped: false, grid };
    });
    return { key, name, name_hidden: false, club_member: member, profile_slug: member ? `probe-${key}` : null, previous_rank: null, results, points: results.reduce((sum, item) => sum + item.points, 0) };
  }).sort((a, b) => b.points - a.points).map((row, index) => ({ ...row, rank: index + 1 }));
  const drivers = Object.fromEntries(FAHRER.map(([key, , team, member]) => [key, { team, guest: !member && team.startsWith("Probe"), round_teams: Object.fromEntries(rounds.slice(0, 5).map((round) => [round.id, team])) }]));
  const teams = [...new Set(FAHRER.map(([, , team]) => team))].map((team) => {
    const members = rows.filter((row) => drivers[row.key].team === team);
    return { key: team, team, points: members.reduce((sum, row) => sum + row.points, 0), drivers: members.map((row) => row.key), driver_points: Object.fromEntries(members.map((row) => [row.key, row.points])),
      results: rounds.slice(0, 5).map((round) => ({ round_id: round.id, points: members.reduce((sum, row) => sum + (row.results.find((item) => item.round_id === round.id)?.points || 0), 0), drivers: members.map((row) => row.key) })) };
  }).sort((a, b) => b.points - a.points).map((row, index) => ({ ...row, rank: index + 1, computed_points: row.points, official_points: null, deviation: null, previous_rank: index + 1 }));
  return {
    lineage: { title: "Probe Rennliga", slug: "probe-rennliga", kind: "racing", label: "F1", organizer: "Probe Verband", game_name: "Probe Racer" },
    series: { season: "2026", tier: "Liga 1", title: null, season_slug: "2026-liga-1", status: "active" },
    rules: { points_mode: "scheme", points_by_place: SCHEME, count_mode: "all", tiebreakers: ["countback"], bonuses: {} },
    today: "2026-04-09", progress: { total: 24, scored: 5, cancelled: 0, remaining: 19, next: rounds[5] }, rounds, final: null,
    standings: { round_id: "r5", rows }, originals,
    racing: {
      seasons: [{ season: "2026", tier: "Liga 1", title: null, season_slug: "2026-liga-1", status: "active", current: true }],
      team_scoring: { enabled: true, counting_drivers: 2, guests_count: true }, teams: { round_id: "r5", rows: teams }, drivers,
      club_teams: ["Probe Löwen", "Probe-DarkFriday", "Probe Löwen Academy"], club_drivers: FAHRER.filter(([, , , member]) => member).map(([key]) => key),
    },
  };
}

test("Vereins-Garage: drei eigene Teams und Fahrer-Detail mit Plätzen und Flaggen", async ({ page }) => {
  // Hohes Fenster: die ganze Garage passt unter die feste Kopfleiste.
  await page.setViewportSize({ width: 1440, height: 1300 });
  await page.clock.setFixedTime(new Date("2026-04-08T10:00:00+02:00"));
  await serienSeite(page, "probe-rennliga", "2026-liga-1", rennligaBody());
  const garage = page.getByTestId("racing-garage");
  await expect(garage.getByTestId("racing-garage-team")).toHaveCount(3);
  await expect(garage).toContainText("Gastfahrer");
  const detail = page.getByTestId("racing-driver");
  await expect(detail.getByRole("heading", { level: 3 })).toHaveText("Mira Stahl");
  await expect(detail.getByTestId("racing-driver-stats")).toContainText("verloren");
  await expect(detail.getByTestId("racing-driver-race")).toHaveCount(24);
  await expect(detail.getByTestId("country-flag")).toHaveCount(24);
  await detail.evaluate(async (root) => {
    const images = [...root.querySelectorAll("img")];
    for (const image of images) image.loading = "eager";
    await Promise.all(images.map((image) => (image.complete && image.naturalWidth ? null : new Promise((done) => { image.onload = done; image.onerror = done; }))));
  });
  await garage.evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY - 120));
  await dokuBild(garage, "docs/assets/serien/serien-garage-plaetze.png");
});

/** Ein „Bild des Veranstalters“ als PNG: die Tabelle als HTML in einem eigenen Tab gezeichnet. */
async function veranstalterBild(page, { title, columns, rows }) {
  const tab = await page.context().newPage();
  try {
    await tab.setViewportSize({ width: 1280, height: 720 });
    const head = columns.map((column) => `<th>${column}</th>`).join("");
    const body = rows.map((cells) => `<tr>${cells.map((cell) => `<td${cell.color ? ` style="color:${cell.color};font-style:italic"` : ""}>${cell.text ?? cell}</td>`).join("")}</tr>`).join("");
    await tab.setContent(`<html><body style="margin:0;background:#15181f;font-family:Arial,sans-serif;color:#f2f2f2">
      <div style="margin:24px 32px;background:#1d2129;padding:24px 28px;font-size:30px;font-weight:700">${title}</div>
      <table style="margin:0 32px;width:calc(100% - 64px);border-collapse:collapse;font-size:20px">
        <thead><tr style="color:#9aa3b2;font-size:15px;text-align:left">${head}</tr></thead><tbody>${body}</tbody></table>
      <style>th,td{padding:9px 12px;border-bottom:1px solid #2c313b}</style></body></html>`);
    return await tab.screenshot({ type: "png" });
  } finally {
    await tab.close();
  }
}

const TEAM_FARBE = { "Falke Motorsport": "#2ec4b6", "Rotor Racing": "#e63946", "Blaupfeil GP": "#5b6ee1", "Kometen Team": "#f4a261", "Nordlicht F1": "#7bd389" };
const FELD = [
  ["Lena Lenkrad", 8, "Falke Motorsport"], ["Otto Ostwind", 7, "Rotor Racing"], ["Mia Motorhaube", 98, "Blaupfeil GP"], ["Karl Kupplung", 50, "Kometen Team"],
  ["Pia Pitstop", 26, "Nordlicht F1"], ["Jonas Jagdmann", 18, "Falke Motorsport"], ["Ida Innenspur", 24, "Rotor Racing"], ["Felix Fahrwerk", 73, "Blaupfeil GP"],
  ["Rosa Rennlinie", 67, "Kometen Team"], ["Ben Bremspunkt", 9, "Nordlicht F1"],
];

async function originalBilder(page) {
  const zeiten = (offset) => FELD.map(([name, number, team], index) => [index + 1, number, name, { text: team, color: TEAM_FARBE[team] }, `1:${31 + offset + Math.floor(index / 3)},${String(770 + index * 97).slice(-3)}`, index ? `+${(index * 0.41).toFixed(3).replace(".", ",")}` : "–"]);
  return {
    quali: await veranstalterBild(page, { title: "Probering Nord · Qualifying", columns: ["POS", "NR.", "NAME", "TEAM", "TIME", "GAP"], rows: zeiten(0) }),
    rennen: await veranstalterBild(page, { title: "Probering Nord · Rennen", columns: ["POS", "NR.", "NAME", "TEAM", "TIME", "GAP"], rows: zeiten(1) }),
    score: await veranstalterBild(page, { title: "Probering Nord · Scoreboard", columns: ["TEAM", "RUNDEN", "BESTE RUNDE"], rows: Object.keys(TEAM_FARBE).map((team, index) => [{ text: team, color: TEAM_FARBE[team] }, 24 - (index % 2), `1:3${1 + index},${200 + index * 37}`]) }),
    tabelle: await veranstalterBild(page, { title: "Fahrerwertung nach Runde 1", columns: ["#", "NAME", "TEAM", "PKT"], rows: FELD.map(([name, , team], index) => [index + 1, name, { text: team, color: TEAM_FARBE[team] }, [60, 56, 52, 48, 44, 40, 36, 32, 28, 24][index]]) }),
  };
}

for (const [width, height, datei, blaettern] of [[1440, 900, "serien-originale-vollbild", 0], [390, 844, "serien-originale-vollbild-handy", 3]]) {
  test(`Vollbild der Original-Bilder (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.clock.setFixedTime(new Date("2026-04-08T10:00:00+02:00"));
    const bilder = await originalBilder(page);
    const url = "/api/reference-series/public/probe-rennliga/2026-liga-1/originals";
    const original = (id, kind) => ({ id, kind, url: `${url}/${id}`, width: 1280, height: 720 });
    const body = rennligaBody({ originals: { r1: [original("quali", "qualifying"), original("rennen", "race"), original("score", "scoreboard"), original("tabelle", "table")] } });
    await serienSeite(page, "probe-rennliga", "2026-liga-1", body, () => page.route((address) => address.pathname.startsWith(`${url}/`),
      (route) => route.fulfill({ contentType: "image/png", body: bilder[route.request().url().split("/originals/")[1].split("?")[0]] })));
    const button = page.getByTestId("racing-round-originals").first();
    await button.scrollIntoViewIfNeeded();
    await button.click();
    const viewer = page.getByTestId("original-viewer");
    await expect(viewer.getByTestId("original-viewer-count")).toHaveText("1 / 4");
    for (let step = 0; step < blaettern; step += 1) await viewer.getByTestId("original-viewer-next").click();
    await expect(viewer.getByTestId("original-viewer-count")).toHaveText(`${blaettern + 1} / 4`);
    await expect(viewer).toContainText("Probering Nord");
    await expect(viewer.getByTestId("original-viewer-label")).toContainText(blaettern ? "Tabelle" : "Qualifying");
    await expect.poll(() => viewer.getByTestId("original-viewer-image").evaluate((image) => image.complete && image.naturalWidth)).toBeTruthy();
    await viewer.locator("img").evaluateAll((images) => Promise.all(images.map((image) => {
      image.loading = "eager";
      return image.complete && image.naturalWidth ? null : new Promise((done) => { image.onload = done; image.onerror = done; });
    })));
    await dokuBild(page, `docs/assets/serien/${datei}.png`);
  });
}

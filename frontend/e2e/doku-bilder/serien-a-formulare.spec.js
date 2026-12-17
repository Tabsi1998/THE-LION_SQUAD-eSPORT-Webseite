const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) der Formulare unter Verwaltung → Serien (docs/handbuch/inhalte.md): Saison bearbeiten (eigene
// Teams, Ergebnis der Saison, Logo), Spur bearbeiten (Partner), Teilnehmer bearbeiten (aus Bildern gelernt) und
// Referenzen bündeln. Server nachgestellt, nur erfundene Namen und selbst gezeichnete Logos.

const ADMIN = { id: "admin-1", username: "probe-admin", display_name: "Probe Admin", role: "superadmin", areas: ["content", "leagues", "tournaments", "club", "system"], mfa_enabled: true, auth_mfa_verified: true };
const RULES = { points_mode: "scheme", points_by_place: [25, 18, 15, 12, 10, 8, 6, 4, 2, 1], count_mode: "all", tiebreakers: ["countback"] };
const PARTNERS = [
  { id: "partner-ananas", name: "Probe Ananas", slug: "probe-ananas", kind: "partner" },
  { id: "partner-kokos", name: "Probe Kokos", slug: "probe-kokos", kind: "partner" },
  { id: "partner-mango", name: "Probe Mango Getränke", slug: "probe-mango-getraenke", kind: "sponsor" },
];

/** Selbst gezeichnetes Logo als data:-Adresse - kein Server, keine fremde Marke. */
function svgLogo(body, width, height) {
  return `data:image/svg+xml;utf8,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${body}</svg>`)}`;
}
const SPUR_LOGO = svgLogo('<rect width="120" height="48" rx="24" fill="#e8642a"/><text x="60" y="32" font-family="Arial" font-weight="700" font-size="22" fill="#fff" text-anchor="middle">PKL</text>', 120, 48);
const SAISON_LOGO = svgLogo('<circle cx="40" cy="40" r="36" fill="#7c5cff"/><text x="40" y="54" font-family="Arial" font-weight="700" font-size="40" fill="#fff" text-anchor="middle">2</text><text x="88" y="52" font-family="Arial" font-weight="700" font-size="26" fill="#7c5cff">SEASON</text>', 200, 80);

function season(id, values) {
  return { id, status: "active", publish_mode: "review", rules_version: 1, rules: RULES, visibility: "public", ...values };
}

const LINEAGES = [
  {
    id: "spur-ball", title: "Probe Ball Cup", kind: "series", organizer: "Probe Verband", slug: "probe-ball-cup", partner_ids: [], partner_roles: {},
    series: [season("ball-26", { season: "2026" }), season("ball-25", { season: "2025", status: "completed" })],
  },
  {
    id: "spur-kiwi", title: "Probe Kiwi Liga", kind: "racing", label: "F1", organizer: "Probe Feige", slug: "probe-kiwi-liga", logo_url: SPUR_LOGO,
    partner_ids: ["partner-ananas", "partner-kokos"], partner_roles: { "partner-ananas": "organizer", "partner-kokos": "contributor" },
    series: [
      season("kiwi-2", { season: "Season 2", tier: "Liga 1", logo_url: SAISON_LOGO, own_teams: [{ name: "Probe Löwen", aliases: [] }] }),
      season("kiwi-1", { season: "Season 1", tier: "Liga 2", status: "completed", season_result: "promoted" }),
    ],
  },
  {
    id: "spur-renn", title: "Probe Rennliga", kind: "racing", label: "F1", organizer: "Probe Verband", slug: "probe-rennliga", partner_ids: [], partner_roles: {},
    series: [season("renn-26", {
      season: "2026", tier: "Liga 1", default_weekday: 3, default_time: "20:00",
      own_teams: [{ name: "Probe Löwen", aliases: [] }, { name: "Probe Löwen Academy", aliases: ["PLA"] }, { name: "Probe-DarkFriday", aliases: ["PDF Racing"] }],
    })],
  },
  {
    id: "spur-4vs4", title: "Probe Liga 4vs4", kind: "series", label: "4vs4", organizer: "Probe Verband", slug: "probe-liga-4vs4", partner_ids: [], partner_roles: {},
    series: [season("liga-3", { season: "Season 3", tier: "Division 2", status: "completed", season_result: "promoted" })],
  },
];

async function serienServer(page) {
  const json = await grundServer(page, ADMIN);
  await page.route("**/api/reference-series/admin", json({ lineages: LINEAGES, points_schemes: [], default_rules: RULES, kind_profiles: null }));
  await page.route("**/api/partners", json(PARTNERS));
  return json;
}

/** Ein Feld im offenen Seitenblatt nach oben holen (das Blatt scrollt in sich). */
async function bisOben(locator, abstand = 90) {
  await locator.evaluate((element, gap) => {
    let box = element.parentElement;
    while (box && box.scrollHeight <= box.clientHeight + 1) box = box.parentElement;
    if (box) box.scrollTop += element.getBoundingClientRect().top - box.getBoundingClientRect().top - gap;
  }, abstand);
}

async function saisonBearbeiten(page, seriesId) {
  await page.goto("/admin/reference-series");
  await page.getByTestId(`series-edit-${seriesId}`).click();
  const sheet = page.getByTestId("series-sheet");
  await expect(sheet).toBeVisible();
  return sheet;
}

test.beforeEach(async ({ page: _page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
});

test("Saison bearbeiten: eigene Teams", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await serienServer(page);
  const sheet = await saisonBearbeiten(page, "renn-26");
  const teams = sheet.getByTestId("series-own-team");
  await expect(teams).toHaveCount(3);
  await expect(teams.nth(1).getByTestId("series-own-team-name")).toHaveValue("Probe Löwen Academy");
  await expect(teams.nth(2).getByTestId("series-own-team-aliases")).toHaveValue("PDF Racing");
  await bisOben(sheet.getByTestId("series-own-teams"), 360);
  await dokuBild(sheet, "docs/assets/serien/serien-eigene-teams.png");
});

test("Saison bearbeiten am Handy: Ergebnis der Saison", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await serienServer(page);
  const sheet = await saisonBearbeiten(page, "liga-3");
  await expect(sheet.getByTestId("series-season-result")).toHaveValue("promoted");
  await bisOben(sheet.getByTestId("series-season-result"), 260);
  await expect(sheet.getByTestId("series-season-result")).toBeInViewport();
  await dokuBild(page, "docs/assets/serien/serien-ergebnis-der-saison.png");
});

test("Saison bearbeiten: Logo mit Vorschau auf hellem und dunklem Grund", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await serienServer(page);
  await page.goto("/admin/reference-series");
  await expect(page.getByTestId("lineage-logo-spur-kiwi")).toBeVisible();
  await page.getByTestId("series-edit-kiwi-2").click();
  const sheet = page.getByTestId("series-sheet");
  const logo = sheet.getByTestId("series-logo-surfaces");
  await expect(logo.locator("img")).toHaveCount(2);
  await bisOben(logo, 330);
  await expect(logo).toBeInViewport();
  await dokuBild(page, "docs/assets/serien/serien-logo-saison.png");
});

test("Spur bearbeiten: Partner mit Rolle", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await serienServer(page);
  await page.goto("/admin/reference-series");
  await page.getByTestId("lineage-edit-spur-kiwi").click();
  const picker = page.getByTestId("lineage-partner-picker");
  await expect(picker.getByTestId("lineage-partner-partner-ananas-role")).toHaveValue("organizer");
  await expect(picker.getByTestId("lineage-partner-partner-kokos-role")).toHaveValue("contributor");
  await expect(picker).toContainText("Probe Mango Getränke");
  await dokuBild(picker, "docs/assets/serien/serien-partner-spur.png");
});

test("Teilnehmer bearbeiten am Handy: aus Bildern gelernt", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const json = await grundServer(page, ADMIN);
  const item = { ...season("renn-26", { season: "2026" }), lineage: { id: "spur-renn", title: "Probe Rennliga", kind: "racing" }, access: { role: "board", can_publish: true } };
  const base = "**/api/reference-series/admin/series/renn-26";
  await page.route(base, json(item));
  await page.route(`${base}/calendar`, json({ version: 1, today: "2026-10-20", counts: {}, hints: [], archived: [], rounds: [] }));
  await page.route(`${base}/staff`, json({ staff: [] }));
  await page.route(`${base}/participants`, json({
    participants: [{
      id: "t1", name: "Hasel1803", start_number: "73", default_team: "Rotor Racing", link: "external", link_status: "decided", guest_name: null,
      profile_id: null, profile_name: null, in_results: true, read_aliases: [{ name: "Hasel803" }, { name: "Hase1803" }],
    }],
    profiles: [], counts: { member: 0, guest: 0, external: 1, open: 0, club: 0 },
  }));
  await page.goto("/admin/reference-series/renn-26");
  await page.getByTestId("participant-edit-t1").click();
  const sheet = page.getByTestId("participant-edit");
  await expect(sheet.getByTestId("participant-edit-name")).toHaveValue("Hasel1803");
  const learned = sheet.getByTestId("participant-edit-read-aliases");
  await expect(learned).toContainText("Hasel803");
  await expect(learned).toContainText("Hase1803");
  await bisOben(learned, 420);
  await expect(learned).toBeInViewport();
  await dokuBild(page, "docs/assets/serien/serien-bild-gelernt.png");
});

// Referenzen bündeln (#1751): eine neue Spur aus vier Referenzen mit Liga-Weg und Hinweisen, dazu eine vorhandene Spur.
const GRUPPEN = [
  {
    key: "probe-liga",
    lineage: { id: null, title: "Probe Liga", kind: "series", organizer: "Probe Verband", label: "4vs4", game_name: "Probespiel", visibility: "public" },
    references: [
      { id: "ref-1", title: "Probe Liga 4vs4 Season 1", start_date: "2023-03-12", placement: 4, visibility: "public" },
      { id: "ref-2", title: "Probe Liga 4vs4 Season 2", start_date: "2024-03-10", placement: 2, visibility: "public" },
      { id: "ref-3", title: "Probe Liga 4vs4 Season 3", start_date: null, placement: 1, visibility: "public" },
      { id: "ref-4", title: "Probe Liga 4vs4 Season 3 (Nachtrag)", start_date: "2025-03-02", placement: 3, visibility: "members" },
    ],
    seasons: [
      { key: "s1", id: null, season: "Season 1", tier: "Division 3", status: "completed", reference_ids: ["ref-1"], club: { rank: 4 }, result: "promoted" },
      { key: "s2", id: null, season: "Season 2", tier: "Division 2", status: "completed", reference_ids: ["ref-2"], club: { rank: 2 }, result: "promoted" },
      { key: "s3", id: null, season: "Season 3", tier: "Division 1", status: "completed", reference_ids: ["ref-3", "ref-4"], club: { rank: 1 } },
    ],
    hints: [
      { code: "missing_date", reference_ids: ["ref-3"], text: "„Probe Liga 4vs4 Season 3“ hat kein Datum - die Saison kommt aus dem Feld bzw. Titel." },
      { code: "tightened", reference_ids: ["ref-4"], text: "„Probe Liga 4vs4 Season 3 (Nachtrag)“ wird Mitglieder - Saison bzw. Spur sind strenger." },
      { code: "duplicate", reference_ids: ["ref-3", "ref-4"], text: "„Probe Liga 4vs4 Season 3“ und „Probe Liga 4vs4 Season 3 (Nachtrag)“ fallen in dieselbe Saison." },
      { code: "placement_conflict", reference_ids: ["ref-3", "ref-4"], text: "Platz 1 gegen Platz 3 in einer Saison: „Probe Liga 4vs4 Season 3“ und „Probe Liga 4vs4 Season 3 (Nachtrag)“." },
    ],
  },
  {
    key: "probe-cup",
    lineage: { id: "spur-cup", title: "Probe Cup 2vs2", kind: "series", organizer: "Probe Verband", label: "2vs2", game_name: "Probespiel", visibility: "public" },
    references: [{ id: "ref-5", title: "Probe Cup 2vs2 2026", start_date: "2026-04-18", placement: 5, visibility: "public" }],
    seasons: [{ key: "c1", id: null, season: "2026", tier: "Gesamt", status: "completed", reference_ids: ["ref-5"], club: { rank: 5 } }],
    hints: [],
  },
];

for (const [width, height, datei] of [[1440, 900, "serien-referenzen-buendeln"], [390, 844, "serien-referenzen-buendeln-handy"]]) {
  test(`Referenzen bündeln (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const json = await serienServer(page);
    await page.route("**/api/reference-series/admin/bundles/proposals", json({ groups: GRUPPEN, unlinked: 5 }));
    await page.route("**/api/reference-series/admin/bundles", json({ items: [] }));
    await page.goto("/admin/reference-series");
    await page.getByTestId("bundle-open").click();
    const groups = page.getByTestId("bundle-group");
    await expect(groups).toHaveCount(2);
    await expect(groups.nth(0).getByTestId("bundle-step")).toHaveCount(3);
    for (const code of ["missing_date", "duplicate", "placement_conflict", "tightened"]) await expect(groups.nth(0).getByTestId(`bundle-hint-${code}`)).toBeVisible();
    await expect(groups.nth(0).getByTestId("bundle-summary")).toContainText("4 Referenzen");
    await bisOben(groups.nth(0).getByTestId("bundle-step").first(), width < 600 ? 120 : 110);
    await expect(groups.nth(0).getByTestId("bundle-step").first()).toBeInViewport();
    await dokuBild(page, `docs/assets/serien/${datei}.png`);
  });
}

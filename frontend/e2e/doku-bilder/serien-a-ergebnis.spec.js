const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) des Ergebnisblatts einer Saison (docs/handbuch/inhalte.md, Serien): Ergebnis eintragen, Rennergebnis
// am Handy, Namen aus dem Bild bestätigen und Original-Bilder. Server nachgestellt; die „Bilder des Veranstalters“ zeichnet
// der Test selbst (HTML → PNG). Nur erfundene Namen.

const ADMIN = { id: "admin-1", username: "probe-admin", display_name: "Probe Admin", role: "superadmin", areas: ["content", "leagues", "tournaments", "club", "system"], mfa_enabled: true, auth_mfa_verified: true };
const RULES = { points_mode: "scheme", points_by_place: [25, 18, 15, 12, 10, 8, 6, 4, 2, 1], count_mode: "all", tiebreakers: ["countback"] };

test.beforeEach(async ({ page: _page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
});

/** Saison `id` mit einem Termin r1; `results` ist die Antwort für das Ergebnisblatt. */
async function blattServer(page, { id, lineage, rules = RULES, round, results, preview }) {
  const json = await grundServer(page, ADMIN);
  const item = { id, season: "2026", status: "active", rules_version: 1, rules, publish_mode: "review", lineage, access: { role: "board", can_publish: true } };
  const base = `**/api/reference-series/admin/series/${id}`;
  await page.route(base, json(item));
  await page.route(`${base}/calendar`, json({ version: 2, today: "2026-10-20", counts: { missing: 1 }, hints: [], archived: [], rounds: [{ position: 1, status: "planned", state: "missing", counts: true, kind: "regular", ...round }] }));
  await page.route(`${base}/staff`, json({ staff: [] }));
  await page.route(`${base}/participants`, json({ participants: [], profiles: [], counts: { member: 0, guest: 0, external: 0, open: 0, club: 0 } }));
  await page.route(`${base}/rounds/r1/results`, json(results));
  await page.route(`${base}/rounds/r1/results/preview`, json(preview));
  await page.route(`${base}/rounds/r1/originals`, json({ items: [], can_delete: true, max_mb: 50, default_kind: "race", kinds: ["qualifying", "sprint", "race", "scoreboard", "table", "other"] }));
  return { json, base };
}

async function blattOeffnen(page, id) {
  await page.goto(`/admin/reference-series/${id}`);
  await page.getByTestId("results-round").first().getByTestId("results-open").click();
  const sheet = page.getByTestId("result-sheet");
  await expect(sheet).toBeVisible();
  return sheet;
}

test("Ergebnis eintragen: drei Zeilen, Marken, Hinweis und unbekannter Name", async ({ page }) => {
  // Hohes Fenster: Liste, Hinweis und „Unbekannte Namen“ in einem Bild.
  await page.setViewportSize({ width: 1440, height: 1500 });
  await page.clock.setFixedTime(new Date("2026-10-20T10:00:00+02:00"));
  const rules = { ...RULES, points_by_place: [25, 18, 15, 12], bonuses: { fastest_lap: { points: 1, max_place: 10 } } };
  await blattServer(page, {
    id: "f1", lineage: { id: "spur-f1", title: "Probe Racing F1", kind: "racing" }, rules,
    round: { id: "r1", code: "R1", club_day: "2026-10-15", time: "20:30", venue: "Probering" },
    results: {
      round: { id: "r1", code: "R1", club_day: "2026-10-15", time: "20:30", venue: "Probering" },
      series: { id: "f1", kind: "racing", team_name: "Probe Lions", rules }, access: { role: "board", can_publish: true }, version: 0, sheet: null, target: "sheet",
      participants: [{ id: "p1", name: "Alpha Probe", start_number: "7", default_team: "" }, { id: "p2", name: "Beta Test", start_number: "12", default_team: "" }],
    },
    preview: {
      version: 0, target: "sheet", can_save: true, errors: [],
      warnings: [{ code: "points_mismatch", message: "Punkte 20 passen nicht zum Schlüssel (18).", rows: [1] }],
      rows: [
        { index: 0, participant_id: "p1", scored: { points: 26, base: 25, bonus: 1, penalty: 0 } },
        { index: 1, participant_id: "p2", scored: { points: 18, base: 18, bonus: 0, penalty: 0 } },
        { index: 2, participant_id: "neu:gamma", scored: { points: 0, base: 0, bonus: 0, penalty: 0 } },
      ],
      unknown_names: [{ participant_id: "neu:gamma", name: "Gamma Muster", alias: null, suggestions: [{ target: "member", profile_id: "m1", label: "Gamma", reason: "Spiel-ID passt" }] }],
      club_members: [{ participant_id: "p1", name: "Alpha Probe", profile_name: "Alpha" }],
      standings: { round_seq: 1, scopes: { drivers: [
        { participant_id: "p1", name: "Alpha Probe", rank: 1, rank_change: null, points: 26, is_club_member: true },
        { participant_id: "p2", name: "Beta Test", rank: 2, rank_change: null, points: 18 },
        { participant_id: "neu:gamma", name: "Gamma Muster", rank: 3, rank_change: null, points: 0, is_new: true },
      ] } },
      final: null, latest: null,
    },
  });
  const sheet = await blattOeffnen(page, "f1");
  await sheet.getByTestId("result-paste-toggle").click();
  await sheet.getByTestId("result-paste-text").fill("1. Alpha Probe  25 FL\n2. Beta Test 20 Pkt\n3. Gamma Muster DNF");
  await sheet.getByTestId("result-paste-apply").click();
  await expect(sheet.getByTestId("result-row")).toHaveCount(3);
  await expect(sheet.getByTestId("result-row").nth(1).getByTestId("result-row-problems")).toContainText("passen nicht zum Schlüssel");
  await expect(sheet.getByTestId("preview-unknown")).toContainText("Gamma Muster");
  await expect(page.getByTestId("result-submit")).toHaveText("Veröffentlichen");
  await expect(sheet.getByTestId("preview-unknown")).toBeInViewport();
  await dokuBild(sheet, "docs/assets/serien/serien-ergebnis-eintragen.png");
});

test("Rennergebnis am Handy: eingefügte Liste mit Startnummer, Startplatz, Zeit und Abstand", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 860 });
  await page.clock.setFixedTime(new Date("2026-04-09T10:00:00+02:00"));
  const rules = { ...RULES, points_by_place: [35, 30, 26, 23, 20, 18, 16, 14, 12, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 1] };
  const round = { id: "r1", code: "R6", club_day: "2026-04-09", time: "20:00", venue: "USA (Miami)", country_code: "US" };
  const drivers = [
    ["Udo Flagge", "Kometen Team", 18, 9, "1:32:45.123", ""], ["Nik Gischt", "Eisbär Racing", 13, 6, "", "+4.634"], ["Ole Brise", "Rotor Racing", 5, 2, "", "+6.120"],
    ["Pia Probe", "Probe Löwen", 22, 1, "", "+7.905"], ["Rita Rampe", "Blaupfeil GP", 31, 12, "", "+9.410"],
  ];
  await blattServer(page, {
    id: "rennliga", lineage: { id: "spur-renn", title: "Probe Rennliga", kind: "racing" }, rules, round,
    results: {
      round, series: { id: "rennliga", kind: "racing", team_name: "Probe Löwen", rules }, access: { role: "board", can_publish: true }, version: 0, sheet: null, target: "sheet",
      participants: drivers.map(([name, team, number], index) => ({ id: `p${index + 1}`, name, start_number: String(number), default_team: team })),
    },
    preview: {
      version: 0, target: "sheet", can_save: true, errors: [], warnings: [], unknown_names: [], club_members: [], final: null, latest: null, standings: null,
      rows: drivers.map((_, index) => ({ index, participant_id: `p${index + 1}`, scored: { points: rules.points_by_place[index], base: rules.points_by_place[index], bonus: 0, penalty: 0 } })),
    },
  });
  const sheet = await blattOeffnen(page, "rennliga");
  await sheet.getByTestId("result-paste-toggle").click();
  const text = ["Pos\tNr\tFahrer\tTeam\tStart\tZeit\tAbstand", ...drivers.map(([name, team, number, grid, time, gap], index) => [index + 1, number, name, team, grid, time, gap].join("\t"))].join("\n");
  await sheet.getByTestId("result-paste-text").fill(text);
  await sheet.getByTestId("result-paste-apply").click();
  const rows = sheet.getByTestId("result-row");
  await expect(rows).toHaveCount(5);
  await rows.nth(0).getByTestId("result-row-more").click();
  await expect.poll(() => rows.nth(0).locator("input").evaluateAll((inputs) => inputs.map((input) => input.value))).toEqual(expect.arrayContaining(["18", "9", "1:32:45,123"]));
  await expect(rows.nth(1)).toContainText(/\+4[.,]634/);
  await dokuBild(page, "docs/assets/serien/serien-ergebnis-rennergebnis.png");
});

// Erfundene Teams mit eigener Farbe - so sehen Ergebnis-Bilder eines Veranstalters aus (kein echtes Vorbild).
const TEAM_FARBE = { "Falke Motorsport": "#2ec4b6", "Rotor Racing": "#e63946", "Blaupfeil GP": "#5b6ee1", "Kometen Team": "#f4a261", "Nordlicht F1": "#7bd389" };
const FELD = [
  ["Lena Lenkrad", 8, "Falke Motorsport"], ["Otto Ostwind", 7, "Rotor Racing"], ["Mia Motorhaube", 98, "Blaupfeil GP"], ["Karl Kupplung", 50, "Kometen Team"],
  ["Pia Pitstop", 26, "Nordlicht F1"], ["Jonas Jagdmann", 18, "Falke Motorsport"], ["Ida Innenspur", 24, "Rotor Racing"], ["Felix Fahrwerk", 73, "Blaupfeil GP"],
  ["Rosa Rennlinie", 67, "Kometen Team"], ["Ben Bremspunkt", 9, "Nordlicht F1"],
];

/** Ein „Bild des Veranstalters“ als PNG: die Tabelle als HTML in einem eigenen Tab gezeichnet. */
async function veranstalterBild(page, { title, columns, rows, width = 1280, height = 720 }) {
  const tab = await page.context().newPage();
  try {
    await tab.setViewportSize({ width, height });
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

function rennBild(page, title) {
  return veranstalterBild(page, {
    title, columns: ["POS", "NR.", "NAME", "TEAM", "TIME", "GAP"],
    rows: FELD.map(([name, number, team], index) => [index + 1, number, name, { text: team, color: TEAM_FARBE[team] }, `1:${31 + Math.floor(index / 3)},${String(770 + index * 97).slice(-3)}`, index ? `+${(index * 0.41).toFixed(3).replace(".", ",")}` : "–"]),
  });
}

function tabellenBild(page) {
  return veranstalterBild(page, {
    title: "Fahrerwertung nach Runde 1", columns: ["#", "NAME", "TEAM", "PKT"],
    rows: FELD.map(([name, , team], index) => [index + 1, name, { text: team, color: TEAM_FARBE[team] }, [60, 56, 52, 48, 44, 40, 36, 32, 28, 24][index]]),
  });
}

function scoreboardBild(page) {
  return veranstalterBild(page, {
    title: "Probering Nord · Scoreboard", columns: ["TEAM", "RUNDEN", "BESTE RUNDE"],
    rows: Object.keys(TEAM_FARBE).map((team, index) => [{ text: team, color: TEAM_FARBE[team] }, 24 - (index % 2), `1:3${1 + index},${200 + index * 37}`]),
  });
}

const GELESEN = {
  template: { id: "rennliga-dunkel", name: "Rennliga-Ergebnis (dunkel)" },
  track: { name: "Probering Nord", uncertain: [] }, session: { name: "Rennen" },
  fastest_lap: { name: "Bert Bolzt", participant_id: "p2", time: "1:19.114", uncertain: [] },
  pole: { name: "Anna Probe", participant_id: "p1", time: "1:16.212", uncertain: [] },
  driver_of_the_day: { name: "Bert Bolzt", participant_id: "p2", uncertain: [] },
  uncertain_rows: 2, warnings: [],
  rows: [
    { index: 0, place: 1, dnf: false, marks: [], start_number: "7", name: "Anna Probe", participant_id: "p1", team: "Rotor Racing", grid: 1, time: "27:13.730", gap: null, uncertain: [], read: {} },
    { index: 1, place: 2, dnf: false, marks: [], start_number: "12", name: "Bert Bolzt", participant_id: "p2", team: "Blaupfeil GP", grid: 3, time: "27:17.613", gap: "+3.883", uncertain: [], read: {} },
    { index: 2, place: 3, dnf: false, marks: [], start_number: "44", name: "Emil Eck", participant_id: null, team: "Altes Team", grid: 2, time: "27:18.951", gap: "+5.221", uncertain: ["name", "team"], read: { name: "Emil Ek" }, hint: { name: "wie in Saison 1/2025", team: "wie in Saison 1/2025" } },
    { index: 3, place: 4, dnf: false, marks: [], start_number: "31", name: "Dora Neu", participant_id: null, team: "Kometen Team", grid: 5, time: "27:25.592", gap: "+11.862", uncertain: ["name"], read: { name: "Dora Nev / Dora Neu" } },
    { index: 4, place: 5, dnf: false, marks: [], start_number: "5", name: "Fritz Funke", participant_id: "p3", team: "Rotor Racing", grid: 4, time: "27:31.004", gap: "+17.274", uncertain: [], read: {} },
    { index: 5, place: 6, dnf: false, marks: [], start_number: "9", name: "Gerd Gas", participant_id: "p4", team: "Nordlicht F1", grid: 6, time: "27:40.118", gap: "+26.388", uncertain: [], read: {} },
  ],
};

/** Ergebnisblatt einer Rennliga mit gelesenem Bild; `originale` sind die schon gespeicherten Original-Bilder. */
async function bildServer(page, originale = []) {
  const rules = { ...RULES, points_by_place: [25, 18, 15, 12, 10, 8] };
  const round = { id: "r1", code: "R1", club_day: "2026-10-15", time: "20:30", venue: "Probering Nord" };
  const { json, base } = await blattServer(page, {
    id: "formel", lineage: { id: "spur-formel", title: "Probe Formel", kind: "racing" }, rules, round,
    results: {
      round, series: { id: "formel", kind: "racing", team_name: "Probe Löwen", rules }, access: { role: "board", can_publish: true }, version: 0, sheet: null, target: "sheet",
      participants: [
        { id: "p1", name: "Anna Probe", start_number: "7", default_team: "Rotor Racing" }, { id: "p2", name: "Bert Bolzt", start_number: "12", default_team: "Blaupfeil GP" },
        { id: "p3", name: "Fritz Funke", start_number: "5", default_team: "Rotor Racing" }, { id: "p4", name: "Gerd Gas", start_number: "9", default_team: "Nordlicht F1" },
      ],
    },
    preview: {
      version: 0, target: "sheet", can_save: true, errors: [], unknown_names: [], club_members: [], final: null, latest: null, standings: null,
      warnings: [
        { code: "unknown_team", message: "Team „Altes Team“ gibt es in dieser Saison noch nicht", rows: [2] },
        { code: "unknown_team", message: "Team „Kometen Team“ gibt es in dieser Saison noch nicht", rows: [3] },
      ],
      rows: GELESEN.rows.map((row, index) => ({ index, participant_id: row.participant_id || `neu:${index}`, is_new: !row.participant_id, scored: { points: rules.points_by_place[index], base: rules.points_by_place[index], bonus: 0, penalty: 0 } })),
    },
  });
  await page.route(`${base}/rounds/r1/results/image`, (route) => json(route.request().method() === "POST" ? GELESEN : { template: GELESEN.template, available: true, max_mb: 50, formats: ["image/png", "image/jpeg", "image/webp"] })(route));
  const bilder = {};
  await page.route(`${base}/rounds/r1/originals`, json({ items: originale, can_delete: true, max_mb: 50, default_kind: "race", kinds: ["qualifying", "sprint", "race", "scoreboard", "table", "other"] }));
  await page.route(`${base}/rounds/r1/originals/*/file**`, (route) => {
    const id = route.request().url().split("/originals/")[1].split("/")[0];
    return route.fulfill({ contentType: "image/png", body: bilder[id] });
  });
  return bilder;
}

async function bildLesen(page, sheet) {
  await sheet.getByTestId("result-image-file").setInputFiles({ name: "ergebnis-r1.png", mimeType: "image/png", buffer: await rennBild(page, "Probering Nord") });
  await expect(sheet.getByTestId("result-row")).toHaveCount(6);
  await expect(sheet.getByTestId("result-image-summary")).toContainText("6 Zeilen in die Liste übernommen");
}

test("Namen aus dem Bild: vorbelegt, aber orange – alle bestätigen", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1100 });
  await page.clock.setFixedTime(new Date("2026-10-20T10:00:00+02:00"));
  await bildServer(page);
  const sheet = await blattOeffnen(page, "formel");
  await bildLesen(page, sheet);
  const bar = sheet.getByTestId("result-confirm-names");
  await expect(bar).toContainText("3 Namen bzw. Teams aus dem Bild vorbelegt, aber orange");
  await expect(bar.getByTestId("result-confirm-names-all")).toHaveText(/Alle Namen bestätigen \(3\)/);
  await expect(sheet.getByTestId("result-row").nth(2).getByTestId("result-row-ocr")).toContainText("gelesen „Emil Ek“");
  await sheet.getByTestId("result-image-summary").evaluate((element) => element.scrollIntoView({ block: "start" }));
  await dokuBild(sheet, "docs/assets/serien/serien-ergebnis-namen-bestaetigen.png");
});

const ORIGINAL = (id, values) => ({
  id, round_id: "r1", map: null, source_url: null, public: true, state: "released", origin: "upload", width: 1280, height: 720,
  url: `/api/reference-series/admin/series/formel/rounds/r1/originals/${id}/file`, mine: false, shown: true, hidden_reason: null, ...values,
});
const ORIGINALE = [
  ORIGINAL("o-rennen", { kind: "race", source_url: "https://veranstalter.example/r1" }),
  ORIGINAL("o-score", { kind: "scoreboard", map: 1, public: false, shown: false, hidden_reason: "admin_only" }),
  ORIGINAL("o-tabelle", { kind: "table" }),
];

for (const [width, height, datei] of [[1440, 1300, "serien-originale-ergebnisblatt"], [390, 844, "serien-originale-ergebnisblatt-handy"]]) {
  test(`Original-Bilder im Ergebnisblatt (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.clock.setFixedTime(new Date("2026-10-20T10:00:00+02:00"));
    const bilder = await bildServer(page, ORIGINALE);
    bilder["o-rennen"] = await rennBild(page, "Probering Nord");
    bilder["o-score"] = await scoreboardBild(page);
    bilder["o-tabelle"] = await tabellenBild(page);
    const sheet = await blattOeffnen(page, "formel");
    if (width > 600) await bildLesen(page, sheet);
    const originals = sheet.getByTestId("result-originals");
    await expect(originals.getByTestId("original-row")).toHaveCount(3);
    await expect(originals).toContainText(`Original-Bilder · ${width > 600 ? 4 : 3}`);
    await expect(originals).toContainText("Öffentlich zu sehen");
    await expect(originals).toContainText("Nur Verwaltung");
    await expect(originals.locator("img")).toHaveCount(width > 600 ? 4 : 3);
    if (width > 600) await originals.evaluate((element) => element.scrollIntoView({ block: "center" }));
    // Vorschaubilder laden sonst erst beim Scrollen (loading="lazy").
    await originals.locator("img").evaluateAll((images) => Promise.all(images.map((image) => {
      image.loading = "eager";
      return image.complete && image.naturalWidth ? null : new Promise((done) => { image.onload = done; image.onerror = done; });
    })));
    if (width > 600) {
      await expect(originals.getByTestId("original-pending")).toContainText("Aus dem Bild gelesen");
      await dokuBild(originals, `docs/assets/serien/${datei}.png`);
    } else {
      await originals.evaluate((element) => element.scrollIntoView({ block: "start" }));
      await sheet.evaluate(() => document.activeElement?.blur?.());
      await dokuBild(page, `docs/assets/serien/${datei}.png`);
    }
  });
}

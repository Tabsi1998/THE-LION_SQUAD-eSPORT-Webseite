const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer, handyLayoutFehler } = require("./dokuBild");

// Doku-Bilder (#2733) zu „Saisontabelle einlesen“ aus docs/handbuch/inhalte.md, Server nachgestellt: Tabelle des
// Veranstalters eingefügt, Vorschau je Runde mit Termin über die Flagge, Zellen zum Klären, Abgleich mit „Gesamt“ (PC
// und Handy) und die Team-Tabelle aus einem Bild (PC und Handy). Nur erfundene Namen.

const ORT = "docs/assets/serien";
const BOARD = { id: "vorstand-1", username: "vorstand", display_name: "Probe Vorstand", role: "club_admin", areas: ["content"], mfa_enabled: true, auth_mfa_verified: true };
const SCHEME = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];
const RULES = {
  points_mode: "scheme", points_by_place: SCHEME, count_mode: "all", count_n: 0, final_top_n: null, tiebreakers: ["countback"],
  bonuses: { fastest_lap: { points: 0 }, pole: { points: 0 } }, activity_points: { points: 0, from_round: 1 }, dnf_points: 0, dns_points: 0, dsq_points: 0,
  team_scoring: { enabled: true, counting_drivers: 2, guests_count: true, mode: "per_race" }, match_points: { win: 3, draw: 1, loss: 0 }, table_tiebreakers: [], min_participants: null,
};
const SERIES = {
  id: "serie-1", lineage_id: "spur-1", season: "2026", tier: "F1", status: "active", rules_version: 1, rules: RULES, own_teams: [{ name: "Probe Rot", aliases: [] }],
  visibility: "public", publish_mode: "review", lineage: { id: "spur-1", title: "Probe Rennliga", kind: "racing", slug: "probe-rennliga" }, access: { role: "board", can_publish: true },
};
const TABLE = "**/api/reference-series/admin/series/serie-1/season-table";

// 19 Rennen, je mit Flagge - die Spalten der Tabelle heißen nach dem Land.
const LAENDER = [
  ["AU", "Australien"], ["CN", "China (Shanghai)"], ["JP", "Suzuka"], ["BH", "Bahrain"], ["SA", "Saudi-Arabien"], ["US", "Miami"], ["IT", "Imola"],
  ["MC", "Monaco"], ["ES", "Barcelona"], ["CA", "Montreal"], ["AT", "Spielberg"], ["GB", "Silverstone"], ["BE", "Spa"], ["HU", "Budapest"],
  ["NL", "Zandvoort"], ["AZ", "Baku"], ["SG", "Singapur"], ["MX", "Mexiko-Stadt"], ["BR", "Interlagos"],
];
const ROUNDS = LAENDER.map(([country, venue], index) => ({
  id: `r${index + 1}`, code: `R${index + 1}`, position: index + 1, venue, country_code: country,
  club_day: new Date(Date.UTC(2026, 5, 4 + index * 7)).toISOString().slice(0, 10), sheet_status: index < 3 ? "published" : null,
}));

const VORNAMEN = ["Ada", "Bruno", "Hugo", "Finn", "Ella", "Gina", "Cleo", "Dario", "Ida", "Jonas", "Kira", "Leo"];
const NACHNAMEN = ["Beispiel", "Ausgedacht", "Muster"];
const FAHRER = NACHNAMEN.flatMap((last) => VORNAMEN.map((first) => `${first} ${last}`));
const TEAMS = ["Probe Rot", "Probe Blau", "Probe Grün", "Probe Grau", "Probe Weiß", "Probe Gelb"];

function zelle(row, column) {
  if ((row * 5 + column * 3) % 23 === 0) return "OUT";
  if ((row + column * 7) % 29 === 0) return "--";
  return String(SCHEME[(row * 7 + column * 11) % 36] || 0);
}
const ZEILEN = FAHRER.map((name, row) => {
  const cells = LAENDER.map((_, column) => zelle(row, column));
  return { name, team: TEAMS[row % TEAMS.length], cells, total: cells.reduce((sum, cell) => sum + (Number(cell) || 0), 0) };
}).sort((a, b) => b.total - a.total);
const TEXT = [
  ["Pos", "Fahrer", "Team", ...LAENDER.map(([country]) => country), "Punkte"].join("\t"),
  ...ZEILEN.map((row, index) => [index + 1, row.name, row.team, ...row.cells, row.total].join("\t")),
].join("\n");
const zeileVon = (name) => ZEILEN.findIndex((row) => row.name === name);

const KANDIDATEN = (place, bonus) => [{ place, bonus_keys: [], marks: ["fastest_lap"], label: `Platz ${place} + ${bonus} Bonus` }];
const UNKLAR = {
  3: { row: zeileVon("Hugo Muster"), text: "26", code: "bonus", candidates: KANDIDATEN(1, 1) },
  6: { row: zeileVon("Hugo Beispiel"), text: "16", code: "bonus", candidates: KANDIDATEN(3, 1) },
  8: { row: zeileVon("Dario Muster"), text: "17", code: "outside", candidates: [] },
};

function spalte([country], index) {
  const unclear = UNKLAR[index];
  const state = unclear ? "unclear" : index === 1 ? "changed" : "new";
  return {
    index, label: country, how: "country", round: ROUNDS[index], state, target: index === 1 ? "draft" : "sheet", expected_version: index === 1 ? 2 : 0,
    sheet: index === 1 ? { status: "draft", version: 2 } : null, unclear: unclear ? 1 : 0,
    counts: { rows: 30 + (index % 6), places: unclear ? 9 : 10 }, errors: [], warnings: index === 3 ? [{ message: "Platz 1 fehlt in der Reihenfolge." }] : [],
    changes: index === 1 ? [
      { participant_id: "p-cleo", name: "Cleo Ausgedacht", kind: "changed", fields: { place: [1, 2], points: [25, 18] } },
      { participant_id: "p-bruno", name: "Bruno Muster", kind: "changed", fields: { place: [2, 1], points: [18, 25] } },
      ...FAHRER.slice(0, 27).map((name) => ({ participant_id: `neu:${name}`, name, kind: "added" })),
    ] : [],
    cells: unclear ? [{ row: unclear.row, text: unclear.text, state: "unclear", code: unclear.code, candidates: unclear.candidates }] : [],
  };
}

const TOTALS = ZEILEN.map((row, index) => {
  const base = { row: index, name: row.name, is_new: false, table_total: row.total, cell_sum: row.total, computed: row.total, table_rank: index + 1, rank: index + 1, rank_differs: false, state: "ok", deviation: 0, reasons: [], explains: [] };
  if (row.name === "Ella Beispiel") return { ...base, is_new: true, computed: row.total - 2, state: "differs", deviation: -2 };
  if (row.name === "Jonas Ausgedacht") return { ...base, computed: row.total - 5, state: "explained", deviation: -5, explains: [{ text: "Anpassungen", points: -5 }] };
  return base;
});

const PREVIEW = {
  columns: LAENDER.map(spalte), rounds: ROUNDS, totals: TOTALS, totals_error: null,
  unknown_names: FAHRER.slice(0, 27).map((name) => ({ participant_id: `neu:${name}`, name })),
  summary: { rows: FAHRER.length, columns: LAENDER.length, mapped: LAENDER.length, unclear: 3, errors: 0 },
  selectable: LAENDER.map((_, index) => index).filter((index) => !UNKLAR[index]),
};

test.beforeEach(async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.clock.setFixedTime(new Date("2026-10-20T10:00:00Z"));
});

const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });

async function seite(page, breite) {
  await page.setViewportSize({ width: breite, height: 900 });
  await grundServer(page, BOARD);
  const base = "**/api/reference-series/admin/series/serie-1";
  await page.route(base, json(SERIES));
  await page.route(`${base}/calendar`, json({ version: 1, today: "2026-10-20", counts: {}, hints: [], archived: [], rounds: [] }));
  await page.route(`${base}/staff`, json({ staff: [] }));
  await page.route(`${base}/close`, json({ entries: [], current: null, candidates: [], cancelled: false, open_rounds: 0 }));
  await page.route(`${base}/participants`, json({ participants: [], counts: { member: 0, guest: 0, external: 0, open: 0, club: 0 }, profiles: [] }));
  await page.route(`${TABLE}/image`, (route) => (route.request().method() === "GET"
    ? json({ available: true, max_mb: 8, formats: ["image/png"] })(route) : json(BILD)(route)));
  await page.route(`${TABLE}/preview`, json(PREVIEW));
  await page.route("**/api/reference-series/admin/series/serie-1/team-totals/preview", json(TEAM_PREVIEW));
  await page.goto("/admin/reference-series/serie-1");
  // Kopfleiste am Handy und Hinweise liegen sonst über dem Ausschnitt.
  await page.addStyleTag({ content: "div:has(> [data-testid='admin-menu-open']), .tls-skip-link { visibility: hidden !important; }" });
  const section = page.getByTestId("season-table");
  await section.getByTestId("season-table-toggle").click();
  return section;
}

async function einlesen(page, breite) {
  const section = await seite(page, breite);
  await section.getByTestId("season-table-text").fill(TEXT);
  await section.getByTestId("season-table-read").click();
  await expect(section.getByTestId("season-table-column")).toHaveCount(19);
  return section;
}

test("Tabelle des Veranstalters eingefügt, Wahl der Punkte (PC)", async ({ page }) => {
  const section = await seite(page, 1440);
  await section.getByTestId("season-table-text").fill(TEXT);
  await expect(section.getByTestId("season-table-points-scheme")).toBeChecked();
  await expect(section.getByTestId("season-table-read")).toBeEnabled();
  await section.getByTestId("season-table-text").evaluate((node) => { node.scrollTop = 0; node.scrollLeft = 0; });
  await dokuBild(section, `${ORT}/serien-saisontabelle-einfuegen.png`);
});

test("Vorschau je Runde mit Termin aus der Flagge (PC)", async ({ page }) => {
  const section = await einlesen(page, 1440);
  await expect(section.getByTestId("season-table-summary")).toHaveText("36 Fahrer · 19 von 19 Runden zugeordnet · 3 orange");
  const columns = section.getByTestId("season-table-column");
  await expect(columns.first()).toContainText("über die Flagge");
  await expect(columns.nth(3)).toContainText("Zum Klären");
  await columns.nth(1).getByTestId("season-table-changes").locator("summary").click();
  await expect(columns.nth(1).getByTestId("season-table-changes")).toContainText("Cleo Ausgedacht");
  // Ausschnitt: Zusammenfassung und die ersten fünf Runden.
  const preview = section.getByTestId("season-table-preview");
  await preview.evaluate((node) => { node.style.maxHeight = "760px"; node.style.overflow = "hidden"; });
  await dokuBild(preview, `${ORT}/serien-saisontabelle-vorschau.png`);
});

test("Drei Zellen zum Klären (PC)", async ({ page }) => {
  const section = await einlesen(page, 1440);
  const unclear = section.getByTestId("season-table-unclear");
  await expect(unclear).toContainText("3 Zellen zum Klären");
  await expect(unclear.getByTestId("season-table-cell")).toHaveCount(3);
  await expect(unclear.getByTestId("season-table-proposals")).toContainText("(2)");
  await expect(unclear).toContainText("nicht im Punkteschema");
  await dokuBild(unclear, `${ORT}/serien-saisontabelle-klaeren.png`);
});

for (const [breite, datei] of [[1440, "serien-saisontabelle-abgleich.png"], [390, "serien-saisontabelle-abgleich-handy.png"]]) {
  test(`Abgleich mit „Gesamt“ (${breite} px)`, async ({ page }) => {
    const section = await einlesen(page, breite);
    const totals = section.getByTestId("season-table-totals");
    await expect(totals.getByTestId("season-table-totals-summary")).toHaveText("34 stimmen · 1 erklärt · 1 weicht ab");
    await expect(totals.getByTestId("season-table-total")).toHaveCount(2);
    await expect(totals).toContainText("erklärt: Anpassungen −5");
    await totals.scrollIntoViewIfNeeded();
    // #3192: Am Handy brachen Hinweis und „neu“ mitten im Wort („Anpassunge-n“).
    expect(await handyLayoutFehler(totals)).toEqual([]);
    expect(await totals.locator("table").evaluate((table) => table.parentElement.scrollWidth - table.parentElement.clientWidth)).toBeLessThanOrEqual(0);
    await dokuBild(totals, `${ORT}/${datei}`);
  });
}

// ---------------------------------------------------------------------------------------------------------------
// Team-Tabelle aus dem Bild: 12 Teams nach R3, zwei unsichere Zeilen, „Summe der Runden ≠ Punkte“ bei aktueller Besetzung.
const BILD_TEAMS = [
  ["Rotor Probe", 555, 555], ["Blau Testfahrer", 543, 583], ["Die Testwaffel", 442, 482], ["Rueckwaerts Pole", 439, 479], ["OG_Probe", 396, 395],
  ["Z&Z Probe Team", 395, 395], ["Musterloewen", 384, 389], ["Team Testgau", 366, 366], ["GG2PROBE", 352, 352], ["Turbo Beispiel", 329, 369],
  ["Probe Falken Racing", 273, 313], ["Probe_Eisblock", 220, 220],
];
const BILD = {
  kind: "teams", detected: "teams",
  columns: [{ label: "Pos.", kind: "rank" }, { label: "Team", kind: "name" }, { label: "Punkte", kind: "total" }],
  rows: BILD_TEAMS.map(([team, points, sum], index) => ({
    cells: [String(index + 1), team, String(points)],
    uncertain: team === "OG_Probe" ? [2] : team === "GG2PROBE" ? [1] : [],
    read: team === "OG_Probe" ? { 2: "305 / 395" } : {},
    notes: sum !== points ? [`Summe der Runden ${sum} ≠ Punkte ${points}`] : [],
  })),
};
const NEU = ["Musterloewen", "Team Testgau", "GG2PROBE", "Turbo Beispiel", "Probe Falken Racing", "Probe_Eisblock"];
const EIGENE = [93, 66, 51, 39, 30, 24, 0, 0, 0, 0, 0, 0];
const TEAM_PREVIEW = {
  round: ROUNDS[2], rounds: ROUNDS.slice(0, 3), team_scoring: true, previous: {}, expected_version: 3, unknown_teams: NEU,
  rows: BILD_TEAMS.map(([team]) => ({ team })),
  changes: BILD_TEAMS.map(([team, points], index) => ({ team, previous: null, final: points, computed_points: EIGENE[index], deviation: points - EIGENE[index], state: "new" })),
};
// Kleinstes gültiges PNG (1×1) - gelesen wird es nicht, die Erkennung ist nachgestellt.
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");

for (const [breite, datei] of [[1440, "serien-saisontabelle-bild-team.png"], [390, "serien-saisontabelle-bild-team-handy.png"]]) {
  test(`Team-Tabelle aus dem Bild erkannt (${breite} px)`, async ({ page }) => {
    const section = await seite(page, breite);
    await section.getByTestId("season-table-image-file").setInputFiles({ name: "teamwertung.png", mimeType: "image/png", buffer: PNG });
    const panel = section.getByTestId("season-table-team-totals");
    await expect(panel).toContainText("Team-Tabelle erkannt – Teamwertung laut Veranstalter");
    await expect(panel.getByTestId("season-table-team-round")).toHaveValue("r3");
    await expect(panel.getByTestId("season-table-team-change")).toHaveCount(12);
    await expect(panel.getByTestId("season-table-team-unknown")).toContainText("Musterloewen");
    await expect(panel.getByTestId("result-team-total-ocr")).toHaveCount(2);
    await expect(panel.getByTestId("result-team-total-ocr").first()).toContainText("305 / 395");
    await expect(panel.getByTestId("season-table-team-save")).toBeDisabled();
    // #3192: Die Vergleichstabelle passt auch am Handy ganz hinein - „Abw.“ war nur angeschnitten.
    expect(await handyLayoutFehler(panel)).toEqual([]);
    expect(await panel.getByTestId("season-table-team-compare").evaluate((table) => table.parentElement.scrollWidth - table.parentElement.clientWidth)).toBeLessThanOrEqual(0);
    await dokuBild(panel, `${ORT}/${datei}`);
  });
}

const { test, expect } = require("@playwright/test");

// Gruppenphase → K.-o.-Phase (#1778): Auf der Baum-Seite stehen die Gruppentabellen mit. Füllt der Server beim
// Nachladen „Sieger Gruppe A“ und „Zweiter Gruppe A“ im Baum, steht oben „Gruppe A beendet – diese ziehen ein“, die
// beiden Zeilen heben sich in der Tabelle an, und ihre Namen gleiten von dort auf ihren Platz im Baum. Bei „Bewegung
// reduzieren“ steht sofort der Endstand. Alle Antworten kommen aus dem Test (page.route), alle Namen sind erfunden.

const SHOTS = process.env.SHOT_DIR || "";
const NAMES = ["A1", "A2", "B1", "B2"];
const tournament = { id: "t-gk", slug: "gruppen-cup", title: "Gruppen-Cup", status: "live", format: "groups", team_mode: "solo" };
const registrations = NAMES.map((id) => ({ id, display_name: `Löwe ${id}`, status: "checked_in" }));

function bracket(filled) {
  const group = (key) => ({
    id: `g${key}`, stage_id: "grp", section: `group_${key}`, round: 1, order: 1, match_key: `G${key}`, status: "completed",
    stage_type: "round_robin_groups",
    slots: [1, 2].map((rank) => ({ slot: rank, registration_id: `${key}${rank}`, status: "filled", score: rank === 1 ? 2 : 0 })),
  });
  const seat = (slot, key, rank) => {
    const id = filled.includes(key) ? `${key}${rank}` : null;
    return { slot, registration_id: id, status: id ? "filled" : "pending", source: { type: "group", group_key: key, rank, raw: `G:${key}:${rank}` } };
  };
  const semi = (index, a, b) => ({
    id: `sf${index}`, stage_id: "ko", stage_type: "single_elimination", section: "main", round: 1, order: index,
    match_key: String.fromCharCode(64 + index), status: "pending", slots: [seat(1, ...a), seat(2, ...b)],
  });
  return {
    tournament,
    stages: [
      { id: "grp", name: "Gruppenphase", number: 1, stage_type: "round_robin_groups" },
      { id: "ko", name: "K.-o.-Phase", number: 2, stage_type: "single_elimination" },
    ],
    registrations,
    matches_v2: [
      group("A"), group("B"),
      semi(1, ["A", 1], ["B", 2]),
      semi(2, ["B", 1], ["A", 2]),
      {
        id: "f", stage_id: "ko", stage_type: "single_elimination", section: "main", round: 2, order: 1, match_key: "C", status: "pending",
        slots: [1, 2].map((slot) => ({ slot, registration_id: null, status: "pending", source: { type: "winner", match_key: slot === 1 ? "A" : "B", raw: `W:${slot === 1 ? "A" : "B"}:1` } })),
      },
    ],
  };
}

const standings = ["A", "B"].map((key) => ({
  group: { id: `group-${key}`, group_key: key, name: `Gruppe ${key}` },
  standings: [1, 2].map((rank) => ({
    registration_id: `${key}${rank}`, display_name: `Löwe ${key}${rank}`, rank, played: 1, won: 2 - rank, drawn: 0, lost: rank - 1,
    points: rank === 1 ? 3 : 0, score_diff: rank === 1 ? 2 : -2,
  })),
}));

async function mockPage(page) {
  const state = { filled: [] };
  const json = (body, status = 200) => (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route("**/api/**", json([]));
  await page.route("**/api/auth/me", json({}, 401));
  await page.route("**/api/settings/public", json({}));
  await page.route(`**/api/tournaments/${tournament.slug}`, json(tournament));
  await page.route(`**/api/tournaments/${tournament.id}/standings**`, json(standings));
  await page.route(`**/api/tournaments/${tournament.id}/bracket**`, (route) => json(bracket(state.filled))(route));
  return state;
}

// Der Baum lädt live nach (ohne Verbindung alle 7 s) - mehr Zeit, als die Seite sonst braucht.
const RELOAD = { timeout: 20_000 };

test.describe("Einzug aus der Gruppenphase auf der Baum-Seite", () => {
  test.skip(({ isMobile }) => isMobile, "die Leinwand mit Gruppen und Baum prüft chromium");
  test.use({ viewport: { width: 1440, height: 1100 } });

  test("Zeilen heben sich in der Tabelle an, die Namen gleiten in den Baum", async ({ page }) => {
    const state = await mockPage(page);
    await page.goto(`/tournaments/${tournament.slug}/bracket`);
    const tables = page.getByTestId("bracket-group-tables");
    await expect(tables).toBeVisible();
    await expect(tables.locator('[data-group-table="A"] [data-standing-row="A1"]')).toBeVisible();
    await expect(page.locator('[data-row="sf1:A1"]')).toHaveCount(0);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/gruppen-vorher.png`, fullPage: true });

    state.filled = ["A"];
    await expect(page.getByTestId("bracket-groups-advance")).toHaveText("Gruppe A beendet – diese ziehen ein", RELOAD);
    // Mitten in der Bewegung: zwei Namen fliegen, die Zeilen der Gruppe A sind angehoben.
    await expect(page.locator("[data-bracket-flyer]")).toHaveCount(2);
    await expect(page.locator('[data-group-table="A"] [data-group-lift]')).toHaveCount(2);
    await expect(page.locator('[data-group-table="B"] [data-group-lift]')).toHaveCount(0);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/gruppen-flug.png`, fullPage: true });
    // Der Flug startet in der Tabelle: beim Start liegt der Name weiter oben als sein Platz im Baum.
    const target = await page.locator('[data-row="sf1:A1"]').boundingBox();
    const row = await page.locator('[data-group-table="A"] [data-standing-row="A1"]').boundingBox();
    expect(row.y).toBeLessThan(target.y);

    // Danach: alles gelandet, nichts mehr angehoben.
    await expect(page.locator("[data-bracket-flyer]")).toHaveCount(0);
    await expect(page.locator("[data-group-lift]")).toHaveCount(0);
    await expect(page.locator('[data-row="sf1:A1"]')).toBeVisible();
    await expect(page.locator('[data-row="sf2:A2"]')).toBeVisible();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/gruppen-nachher.png`, fullPage: true });
  });

  test("bei „Bewegung reduzieren“ sofort der Endstand - der Satz steht trotzdem", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const state = await mockPage(page);
    await page.goto(`/tournaments/${tournament.slug}/bracket`);
    await expect(page.getByTestId("bracket-group-tables")).toBeVisible();
    state.filled = ["A", "B"];
    await expect(page.getByTestId("bracket-groups-advance")).toHaveText("Gruppenphase beendet – diese ziehen ein", RELOAD);
    await expect(page.locator("[data-bracket-flyer]")).toHaveCount(0);
    await expect(page.locator("[data-group-lift]")).toHaveCount(0);
    for (const id of ["sf1:A1", "sf1:B2", "sf2:B1", "sf2:A2"]) await expect(page.locator(`[data-row="${id}"]`)).toBeVisible();
  });
});

test.describe("Einzug aus der Gruppenphase am Handy", () => {
  test.skip(({ isMobile }) => isMobile, "eigene Breite - chromium deckt sie ab");
  test.use({ viewport: { width: 390, height: 900 } });

  test("Tabellen über den Runden, der Name gleitet auch hier aus seiner Zeile", async ({ page }) => {
    const state = await mockPage(page);
    await page.goto(`/tournaments/${tournament.slug}/bracket`);
    await expect(page.getByTestId("bracket-group-tables")).toBeVisible();
    state.filled = ["A"];
    await expect(page.getByTestId("bracket-groups-advance")).toHaveText("Gruppe A beendet – diese ziehen ein", RELOAD);
    await expect(page.locator('[data-group-table="A"] [data-group-lift]')).toHaveCount(2);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/gruppen-handy-flug.png`, fullPage: true });
    await expect(page.locator("[data-group-lift]")).toHaveCount(0);
    await expect(page.locator('[data-row="sf1:A1"]')).toBeVisible();
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(width).toBeLessThanOrEqual(390);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/gruppen-handy.png`, fullPage: true });
  });
});

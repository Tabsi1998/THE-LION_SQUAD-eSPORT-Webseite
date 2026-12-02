const path = require("node:path");
const { test, expect } = require("@playwright/test");

// Absage einer einzelnen Staffel zurücknehmen (#2766) im echten Browser, Server nachgestellt: an der abgesagten Staffel kein Auswahlfeld,
// sondern „Absage zurücknehmen“; das Blatt mit Vorschau (Stand von vorher, Spiele bleiben, Co-Teams, Empfänger, Hinweise) und
// Pflichtgrund; danach steht die Staffel wieder im Spielbetrieb. Ist die Season abgesagt, sagt das Blatt, dass zuerst die Season
// zurückkommt. Bei 390 und 1440 px ohne seitliches Scrollen, Tippflächen ab 44 px. Mit E2E_SCREENS_DIR legt der Test die Bilder ab
// (staffel-absage-zuruecknehmen-…). Nur erfundene Namen.

const LEAD = { id: "lead-1", username: "ligaleitung", display_name: "Ligaleitung", role: "user", areas: ["leagues"], mfa_enabled: true, auth_mfa_verified: true };
const ALL = ["applications", "manage", "matches", "results", "roster", "sanctions", "season"];
const RESTORE_REASON = "Zwei Teams sind nachgekommen";
const SEASON_FIRST = "Die Season ist abgesagt – nimm zuerst auf der Season-Seite die Absage der Season zurück. Danach holst du diese Staffel hier einzeln zurück.";
const STAFFEL = {
  id: "t1", slug: "probe-liga-season-1-liga-1-a", title: "Probe-Liga Season 1 · Liga 1 · Staffel A", status: "cancelled",
  format: "league", team_mode: "team", team_size: 4, min_participants: 2, max_participants: 8, best_of: 3, game_id: "g1",
  league_context: { league_id: "l1", season_id: "s1", division_id: "d1", staffel: "A" },
  league_links: { league_name: "Probe-Liga", season_name: "Season 1", division_label: "Liga 1", staffel: "A",
    season_admin_path: "/admin/leagues/seasons/s1", public_path: "/liga/probe-liga/season-1", staffel_admin_path: "/admin/leagues/staffeln/t1" },
  league_capabilities: ALL, can_edit_staffel: true, can_manage_participants: true, can_manage_structure: true, can_use_staff_tools: true,
  staffel_restore: { cancelled_with_season: false, pending: false },
};
const REGS = [
  { id: "r1", status: "approved", display_name: "Nebelwölfe · Rudel", team_id: "tm1", squad_id: "sq1" },
  { id: "r2", status: "approved", display_name: "Sturmfalken · Horst", team_id: "tm2", squad_id: "sq2" },
];
const PLAN = {
  tournament_id: "t1", name: "Staffel A", season_id: "s1", cancelled: true, restored: false, resume: false, can_restore: true, problems: [],
  kind: "team", status: "live", guessed: false, cancel_reason: "Zu wenige Teams", cancelled_at: "2026-10-02T10:00:00+00:00",
  registrations: 2, removed: 0, people: 8, matches: { fixed: 1, open: 0 }, hints: [],
};

const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });

async function mockServer(page, { plan = PLAN } = {}) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const state = { staffel: { ...STAFFEL }, sent: null };
  await page.route("**/api/**", json({}));
  for (const item of ["sponsors**", "notifications/me", "games", "partners", "events**"]) await page.route(`**/api/${item}`, json([]));
  await page.route("**/api/friends", json({ incoming: [], friends: [], outgoing: [] }));
  await page.route("**/api/auth/me", json(LEAD));
  await page.route("**/api/admin/my-leagues**", json({ leagues: [{ id: "l1", capabilities: ALL }] }));
  await page.route("**/api/tournaments/t1/registrations", json(REGS));
  await page.route("**/api/tournaments/t1/matches-v2", json([]));
  await page.route("**/api/admin/leagues/seasons/s1/sanctions", json({ items: [] }));
  await page.route("**/api/admin/leagues/seasons/s1/roster", json({ squads: [] }));
  await page.route("**/api/admin/leagues/staffeln/t1/restore-plan", json(plan));
  await page.route("**/api/admin/leagues/staffeln/t1/restore", (route) => {
    state.sent = route.request().postDataJSON();
    state.staffel = { ...STAFFEL, status: "live", staffel_restore: { cancelled_with_season: false, pending: false } };
    return json({ ok: true, already: false, status: "live", notified: 8, hints: [] })(route);
  });
  await page.route(/\/api\/tournaments\/t1(\?.*)?$/, (route) => json(state.staffel)(route));
  return state;
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

async function touchTargets(page, testId) {
  const small = await page.getByTestId(testId).evaluate((root) => [...root.querySelectorAll("button, a, select")]
    .filter((node) => node.offsetParent !== null)
    .map((node) => ({ text: (node.textContent || node.getAttribute("aria-label") || "").trim().slice(0, 40), height: Math.round(node.getBoundingClientRect().height) }))
    .filter((row) => row.height < 44));
  expect(small).toEqual([]);
}

async function shot(target, name) {
  const dir = process.env.E2E_SCREENS_DIR;
  if (!dir) return;
  await target.screenshot({ path: path.join(dir, `${name}.png`), animations: "disabled", style: ".tls-bottom-nav { display: none !important; }" });
}

for (const [width, height] of [[390, 844], [1440, 900]]) {
  test(`Staffel: Absage zurücknehmen mit Vorschau und Pflichtgrund (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const state = await mockServer(page);
    await page.goto("/admin/leagues/staffeln/t1");

    await expect(page.getByTestId("staffel-cancelled")).toContainText("Abgesagt");
    await expect(page.getByTestId("staffel-status-select")).toHaveCount(0);
    await noSideScroll(page);
    await touchTargets(page, "staffel-panel-ueberblick");
    await shot(page, `staffel-absage-zuruecknehmen-ueberblick-${width}`);

    await page.getByTestId("staffel-restore-open").click();
    const sheet = page.getByTestId("staffel-restore-sheet");
    await expect(sheet.getByTestId("staffel-restore-status")).toHaveText("Die Staffel steht wieder auf „Spielbetrieb“ wie vor der Absage.");
    await expect(sheet.getByTestId("staffel-restore-matches")).toHaveText("Spielplan, 1 Spiel und Ergebnisse bleiben, wie sie sind.");
    await expect(sheet.getByTestId("staffel-restore-registrations")).toHaveText("2 Co-Teams sind wieder dabei – mit der Zuteilung von vorher.");
    await expect(sheet.getByTestId("staffel-restore-people")).toContainText("8 Personen bekommen genau eine Nachricht mit Mail „Staffel findet doch statt“");
    const confirm = sheet.getByTestId("staffel-restore-confirm");
    await sheet.getByTestId("staffel-restore-reason").fill("ja");
    await expect(confirm).toBeDisabled();
    await sheet.getByTestId("staffel-restore-reason").fill(RESTORE_REASON);
    await expect(confirm).toBeEnabled();
    await noSideScroll(page);
    await shot(page, `staffel-absage-zuruecknehmen-blatt-${width}`);
    await confirm.click();

    await expect.poll(() => state.sent && state.sent.reason).toBe(RESTORE_REASON);
    await expect(page.getByTestId("staffel-restore-sheet")).toHaveCount(0);
    await expect(page.getByTestId("staffel-status-select")).toHaveValue("live");
    await expect(page.getByTestId("staffel-restore-open")).toHaveCount(0);
    await noSideScroll(page);
  });
}

test("Staffel: Season abgesagt - das Blatt sagt, dass zuerst die Season zurückkommt", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, { plan: { ...PLAN, can_restore: false, problems: [SEASON_FIRST] } });
  await page.goto("/admin/leagues/staffeln/t1");

  await page.getByTestId("staffel-restore-open").click();
  const blocked = page.getByTestId("staffel-restore-blocked");
  await expect(blocked).toContainText("Zurücknehmen geht nicht");
  await expect(blocked).toContainText("zuerst auf der Season-Seite");
  await expect(page.getByTestId("staffel-restore-confirm")).toHaveCount(0);
  await noSideScroll(page);
  await shot(page, "staffel-absage-zuruecknehmen-season-zuerst-390");
});

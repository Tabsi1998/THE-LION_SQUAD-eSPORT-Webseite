const { test, expect } = require("@playwright/test");
const g1 = require("./g1");

const fs = require("node:fs");
const path = require("node:path");

const { ADMIN, LARGE, MINUTE, SMALL, api, as, buildLeague, done, get, noSideScroll, ok, state, viennaDay } = g1;

// Liga-Gesamtabnahme G.1 (#1632, docs/liga/abnahme.md), Szenario „Los auf mehrere Staffeln“ (#1623, #2539): Sechs Co-Teams melden
// sich an, die Leitung nimmt an, die Platzprüfung sagt „es fehlt 1“. „Vorgeschlagene Staffeln anlegen“ legt Staffel B nach der
// Rückfrage an, das Los verteilt 3 und 3, erst „zuteilen“ schreibt fest. Eigene Liga mit Index 8 bis 13 der Testwelt. Erfundene Namen.

const DAY = 24 * 60 * MINUTE;
const INDEXES = [8, 9, 10, 11, 12, 13];
const unique = () => `${g1.RUN}-${Date.now().toString(36)}`;

async function shotOf(target, name) {
  const folder = process.env.ABNAHME_SHOTS || "";
  if (!folder) return;
  fs.mkdirSync(folder, { recursive: true });
  await target.screenshot({ path: path.join(folder, name), animations: "disabled" });
}

test.describe("Liga-Gesamtabnahme: Los auf mehrere Staffeln", () => {
  test.skip(!g1.READY, g1.SKIP_REASON);
  test.describe.configure({ mode: "serial", timeout: 300_000 });
  test.skip(({ isMobile }) => Boolean(isMobile), "Größe stellt der Test selbst ein");

  test("Los: Platzprüfung, fehlende Staffel per Knopf, Vorschau mit Seed, zuteilen 3 und 3", async ({ browser }, testInfo) => {
    const admin = await as(browser, testInfo, "admin", LARGE);
    const lead = await as(browser, testInfo, "lead", LARGE);
    const world = await buildLeague(admin, lead, { name: `Los-Liga ${unique()}`, season: { start_date: `${viennaDay(7)}T00:00:00`, max_staffel_size: 4 } });
    const seasonAdmin = `${ADMIN}/seasons/${world.season.id}`;
    await ok(lead, "PATCH", seasonAdmin, { visibility: "public",
      application_opens_at: new Date(Date.now() - 60 * MINUTE).toISOString(), application_closes_at: new Date(Date.now() + 5 * DAY).toISOString() });

    // Sechs Captains melden an, die Leitung nimmt ohne Staffel an.
    const base = `/api/leagues/${world.league.slug}/${world.season.slug}`;
    const applications = [];
    for (const index of INDEXES) {
      const captain = await as(browser, testInfo, `captain-${index}`, LARGE);
      applications.push(await ok(captain, "POST", `${base}/applications`, { squad_id: state.teams[index].squad_id, rule_version_id: world.rule.id, accept_rules: true, accept_privacy: true }));
      await done(captain);
    }
    for (const row of applications) await ok(lead, "POST", `${seasonAdmin}/applications/${row.id}/accept`, {});

    // Platzprüfung: sechs Co-Teams, höchstens vier je Staffel, eine Staffel - es fehlt eine. Der Reiter „Ligen und Staffeln“ zeigt die Wartenden.
    const before = (await get(lead, `${seasonAdmin}/draws`)).divisions[0];
    expect(before.suggestion).toMatchObject({ teams: 6, needed: 2, have: 1, fits: false });
    expect((await get(lead, seasonAdmin)).divisions[0].waiting).toHaveLength(6);
    const stale = await api(lead, "POST", `${ADMIN}/divisions/${world.division.id}/staffeln/suggested`, { missing: 2, confirm: true });
    expect(stale.status).toBe(409);

    await lead.page.goto(`/admin/leagues/seasons/${world.season.id}#auslosung`);
    await expect(lead.page.getByTestId("draw-seats-1")).toHaveAttribute("data-fits", "no");
    await lead.page.getByTestId("draw-create-staffeln-1").click();
    const sheet = lead.page.getByTestId("staffeln-suggested-sheet");
    await expect(sheet.getByTestId("staffeln-suggested-letters")).toContainText("Staffel B");
    await noSideScroll(lead.page);
    await shotOf(lead.page, "los-staffeln-anlegen-1440.png");
    await sheet.getByTestId("staffeln-suggested-create").click();
    await expect(sheet).toBeHidden();
    await expect(lead.page.getByTestId("draw-seats-1")).toHaveAttribute("data-fits", "yes");
    expect((await get(lead, `${seasonAdmin}/draws`)).divisions[0].staffeln.map((row) => row.staffel)).toEqual(["A", "B"]);

    // Auslosen: Vorschau mit Seed, noch niemand zugeteilt; dann zuteilen.
    await lead.page.getByTestId("draw-run-1").click();
    const drawSheet = lead.page.getByTestId("draw-sheet");
    await expect(drawSheet.getByTestId("draw-seed")).not.toBeEmpty();
    await expect(drawSheet.getByTestId("draw-staffel-A")).toContainText("3 von 4 Plätzen");
    await expect(drawSheet.getByTestId("draw-staffel-B")).toContainText("3 von 4 Plätzen");
    expect((await get(lead, `${seasonAdmin}/applications`)).items.filter((row) => row.assignment)).toHaveLength(0);
    await shotOf(lead.page, "los-vorschau-1440.png");
    await drawSheet.getByTestId("draw-apply").click();
    await expect(drawSheet).toBeHidden();

    const rows = (await get(lead, `${seasonAdmin}/applications`)).items.filter((row) => applications.some((app) => app.id === row.id));
    expect(rows.every((row) => row.assignment?.tournament_id)).toBe(true);
    const sizes = {};
    for (const row of rows) sizes[row.assignment.tournament_id] = (sizes[row.assignment.tournament_id] || 0) + 1;
    expect(Object.values(sizes).sort()).toEqual([3, 3]);
    expect((await get(lead, seasonAdmin)).divisions[0].waiting).toHaveLength(0);

    // Am Handy: der Reiter „Ligen und Staffeln“ mit beiden Staffeln, ohne seitliches Scrollen.
    const phone = await as(browser, testInfo, "lead", SMALL);
    await phone.page.goto(`/admin/leagues/seasons/${world.season.id}#ligen`);
    await expect(phone.page.getByTestId("staffel-1-B")).toBeVisible();
    await noSideScroll(phone.page);
    await shotOf(phone.page, "los-ligen-390.png");
    await done(phone, admin, lead);
  });
});

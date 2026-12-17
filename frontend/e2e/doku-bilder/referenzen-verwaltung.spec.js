const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) der Referenzen-Verwaltung (docs/handbuch/inhalte.md): Liste am Handy mit Abzeichen „aus Saison“,
// „Gehört zur Saison“ im Formular, Schnell-Eintrag (Wie letztes Mal, Wer und Platz) sowie die Prüfung mit Hinweisen am
// Feld und dem Bereich „Auffälligkeiten“. Die API ist nachgestellt, die Uhr steht fest. Nur erfundene Namen.

const NOW = new Date("2026-10-20T10:00:00Z");
const ROOT = { id: "u-root", username: "admin", display_name: "Admin", role: "superadmin", areas: ["tournaments", "content", "club", "finance", "system", "moderation"], mfa_enabled: true, auth_mfa_verified: true };
const PROFILES = [
  { id: "p1", display_name: "Kiesel", gamertag: "Kiesel" },
  { id: "p2", display_name: "Nachtfalke", gamertag: "Nachtfalke" },
  { id: "p3", display_name: "Probe Beta", gamertag: "Probe Beta" },
  { id: "p4", display_name: "Silberpfeil", gamertag: "Silberpfeil" },
];
const GAMES = [{ id: "g-pc", name: "Probe Shooter", short_name: "PS" }, { id: "g-kart", name: "Probe Kart", short_name: "PK" }];
const HELPERS = {
  platforms: [{ key: "PC", label: "PC" }, { key: "PS", label: "PlayStation" }, { key: "4vs4", label: "4vs4" }],
  formats: ["4vs4", "HC"], leagues: ["Division 2"], seasons: ["Season 3"], organizers: ["Probe Verband", "Probe Verein"], game_names: [],
  team_names: ["Probe Löwen"], placement_labels: [], locations: [], auto: {},
};
const LINEAGES = [{
  id: "spur-1", title: "Probe Liga 4vs4", slug: "probe-liga-4vs4", is_archived: false,
  series: [{ id: "s-3", season: "Season 3", tier: "Division 2", status: "completed", reference_id: "r-liga" }],
}];
const member = (profile) => ({ profile_id: profile.id, display_name: profile.display_name });
const base = { status: "completed", visibility: "public", is_active: true, order_index: 0, mode: "online", reference_meta: { platforms: [] } };

const LIGA = {
  ...base, id: "r-liga", title: "Probe Liga 4vs4", display_title: "Probe Liga 4vs4", game_id: "g-pc", game_name: "Probespiel", organizer: "Probe Verband",
  league: "Division 2", season: "Season 3", format: "4vs4", platforms: [], start_date: "2026-05-13", series_id: "s-3",
  entries: [{ id: "e1", kind: "team", team_name: "Probe Löwen", member_profile_ids: ["p2", "p3"], lineup: [], lineup_members: [member(PROFILES[1]), member(PROFILES[2])], placement: 6, team_count: 8 }],
};
const HERBST = {
  ...base, id: "r-cup", title: "Probe Herbst Cup", display_title: "Probe Herbst Cup", game_id: "g-pc", game_name: "Probespiel", organizer: "Probe Verein",
  platforms: ["PC"], start_date: "2026-09-20", best_placement: 2, medal: "silver",
  entries: [{ id: "e2", kind: "solo", member_profile_ids: ["p2"], lineup: [], lineup_members: [member(PROFILES[1])], placement: 2, medal: "silver", participant_count: 32 }],
};
const ABEND = {
  ...base, id: "r-abend", title: "Probe Abend Cup", display_title: "Probe Abend Cup", game_id: "g-kart", organizer: "Probe Verein", start_date: "2026-10-09", created_at: "2026-10-10T18:00:00+00:00",
  entries: [{ id: "e3", kind: "team", team_name: "Probe Löwen", member_profile_ids: ["p1"], lineup: [], lineup_members: [member(PROFILES[0])], placement: 4 }],
};

// Prüfung: zwei Referenzen mit Hinweisen.
const PRUEF_HERBST = {
  ...base, id: "r-herbst", title: "Herbst Cup", display_title: "Herbst Cup", game_id: "g-pc", platforms: ["PS"], format: "HC", league: "Liga A", season: "Season 3",
  start_date: "2026-03-01", end_date: "2028-03-01",
  entries: [{ id: "e4", kind: "team", team_name: "Löwen Probe", member_profile_ids: ["p1"], lineup: [], lineup_members: [member(PROFILES[0])], placement: 12, team_count: 8 }],
};
const PRUEF_WINTER = {
  ...base, id: "r-winter", title: "Winter Open", display_title: "Winter Open", game_id: "g-pc", platforms: ["PS"], format: "HC", league: "Liga A", season: "Season 3",
  start_date: "2025-11-02",
  entries: [{ id: "e5", kind: "solo", member_profile_ids: ["p2"], lineup: [], lineup_members: [member(PROFILES[1])], placement: 20, participant_count: 16 }],
};
const W_LONG = "Das Ende liegt 731 Tage nach dem Start - mehr als 365 Tage. Tippfehler beim Jahr?";
const W_FUTURE = "Die Teilnahme ist abgeschlossen, das Ende (01.03.2028) liegt aber in der Zukunft.";
const W_PLACE_12 = "Platz 12 ist größer als die Zahl der Teilnehmer (8).";
const CHECKS = {
  settings: { max_duration_days: 365, warn_future_end: true }, checked: 2,
  items: [
    { id: "r-herbst", title: "Herbst Cup", start_date: "2026-03-01", warnings: [
      { field: "end_date", code: "too_long", message: W_LONG }, { field: "end_date", code: "future_end", message: W_FUTURE },
      { field: "entries.0.placement", code: "placement_above_count", message: W_PLACE_12 }] },
    { id: "r-winter", title: "Winter Open", start_date: "2025-11-02", warnings: [
      { field: "entries.0.placement", code: "placement_above_count", message: "Platz 20 ist größer als die Zahl der Teilnehmer (16)." }] },
  ],
};

async function verwaltung(page, items, { checks = { settings: { max_duration_days: 365, warn_future_end: true }, checked: items.length, items: [] }, preview = [] } = {}) {
  await page.clock.setFixedTime(NOW);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const json = await grundServer(page, ROOT);
  await page.route("**/api/references/admin", json({ items, summary: { total: items.length, entries: items.length, podiums: items.filter((i) => i.best_placement <= 3).length, gold: 0, silver: items.filter((i) => i.medal === "silver").length, bronze: 0 } }));
  await page.route("**/api/games", json(GAMES));
  await page.route("**/api/membership/profiles/admin/all", json(PROFILES));
  await page.route("**/api/references/admin/helpers", json(HELPERS));
  await page.route("**/api/partners", json([]));
  await page.route("**/api/reference-series/admin", json({ lineages: LINEAGES }));
  await page.route("**/api/references/admin/showcase", json({ mode: "auto", reference_id: null }));
  await page.route("**/api/references/admin/checks", json(checks));
  await page.route("**/api/references/admin/checks/preview", json({ warnings: preview }));
}

test.describe("Doku-Bilder Referenzen: Verwaltung", () => {
  test.beforeEach(async ({ page: _page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  });

  test("Liste am Handy: Hinweis auf Serien, Abzeichen „aus Saison“", async ({ page }) => {
    await verwaltung(page, [LIGA, HERBST]);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/admin/references");
    await expect(page.getByTestId("reference-hint")).toContainText("Serien");
    await expect(page.getByTestId("reference-season-r-liga")).toContainText("aus Saison Probe Liga 4vs4 · Season 3 · Division 2");
    await expect(page.getByTestId("reference-row-r-cup")).toContainText("Probe Herbst Cup");
    await page.waitForTimeout(500);
    await dokuBild(page, "docs/assets/referenzen/referenzen-aus-saison-liste.png", { ganzeSeite: true });
  });

  test("Formular am Handy: Gehört zur Saison mit Hinweis zum Endplatz", async ({ page }) => {
    await verwaltung(page, [LIGA, HERBST]);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/admin/references");
    await page.getByTestId("reference-edit-r-liga").click();
    const dialog = page.getByRole("dialog", { name: "Referenz bearbeiten" });
    const select = dialog.getByTestId("reference-series");
    await expect(select).toHaveValue("s-3");
    await expect(dialog.getByTestId("reference-season-end")).toContainText("Ihr Endplatz wird in der Saison gepflegt");
    await select.scrollIntoViewIfNeeded();
    await select.evaluate((node) => node.scrollIntoView({ block: "center" }));
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/referenzen/referenzen-gehoert-zur-saison.png");
  });

  test("Schnell-Eintrag am Handy: Wie letztes Mal, Turniername, Spiel, Datum, Link", async ({ page }) => {
    await verwaltung(page, [ABEND, HERBST]);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/admin/references");
    await page.getByTestId("reference-new").click();
    const dialog = page.getByRole("dialog", { name: "Neue Referenz" });
    await expect(dialog.getByTestId("reference-like-last")).toContainText("Probe Abend Cup");
    await expect(dialog.getByTestId("reference-title")).toBeVisible();
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/referenzen/referenzen-schnell-eintrag.png");
  });

  test("Schnell-Eintrag am Handy: Einzelstarter aus den Vereinsprofilen, Platz 3 von 12", async ({ page }) => {
    await verwaltung(page, [ABEND, HERBST]);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/admin/references");
    await page.getByTestId("reference-new").click();
    const dialog = page.getByRole("dialog", { name: "Neue Referenz" });
    await dialog.getByTestId("reference-entry-0-kind").selectOption("solo");
    await dialog.getByTestId("reference-entry-0-member-p4").check();
    await dialog.getByTestId("reference-entry-0-placement").fill("3");
    await dialog.getByTestId("reference-entry-0-count").fill("12");
    await expect(dialog.getByTestId("reference-entry-0-member-p4")).toBeChecked();
    await dialog.getByTestId("reference-entry-0-count").blur();
    await dialog.getByTestId("reference-entry-0").evaluate((node) => node.scrollIntoView({ block: "start" }));
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/referenzen/referenzen-schnell-eintrag-platz.png");
  });

  test("Prüfung im Formular: Hinweise unter dem Platz und unter dem Enddatum", async ({ page }) => {
    await verwaltung(page, [PRUEF_HERBST, PRUEF_WINTER], { checks: CHECKS, preview: CHECKS.items[0].warnings });
    // Platz und Enddatum liegen im Formular weit auseinander („Weitere Angaben“) - das Fenster ist so hoch, dass beide
    // Hinweise in einem Bild stehen.
    await page.setViewportSize({ width: 1440, height: 1500 });
    await page.goto("/admin/references");
    await page.getByTestId("reference-edit-r-herbst").click();
    const dialog = page.getByRole("dialog", { name: "Referenz bearbeiten" });
    await expect(dialog.getByTestId("reference-entry-0-warnings")).toContainText("Platz 12");
    await expect(dialog.getByTestId("reference-end-date-warnings")).toContainText("731 Tage");
    await dialog.getByTestId("reference-entry-0-warnings").evaluate((node) => node.scrollIntoView({ block: "start" }));
    await dialog.getByTestId("reference-entry-0-warnings").evaluate((node) => {
      let scroller = node.parentElement;
      while (scroller && scroller.scrollHeight <= scroller.clientHeight + 1) scroller = scroller.parentElement;
      if (scroller) scroller.scrollTop -= 200;
    });
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/referenzen/referenzen-pruefung-formular.png");
  });

  test("Auffälligkeiten: zwei Referenzen mit Hinweisen und die Grenzen der Prüfung", async ({ page }) => {
    await verwaltung(page, [PRUEF_HERBST, PRUEF_WINTER], { checks: CHECKS });
    await page.setViewportSize({ width: 1440, height: 1153 });
    await page.goto("/admin/references");
    const checks = page.getByTestId("reference-checks");
    await expect(page.getByTestId("reference-checks-count")).toHaveText("(2)");
    await checks.locator("summary").click();
    await expect(page.getByTestId("reference-check-r-herbst")).toContainText("731 Tage");
    await expect(page.getByTestId("reference-check-r-winter")).toContainText("Platz 20");
    await checks.evaluate((node) => node.scrollIntoView({ block: "center" }));
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/referenzen/referenzen-auffaelligkeiten.png");
  });
});

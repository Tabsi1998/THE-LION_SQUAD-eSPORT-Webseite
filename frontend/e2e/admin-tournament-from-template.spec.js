const { test, expect } = require("@playwright/test");

/**
 * Turnier aus Vorlage (#1658): Vorlage wählen, Titel und Beginn eintragen, Vorschau, als Entwurf anlegen - am Handy
 * (390 px) und am PC (1440 px). Die API ist nachgestellt; geprüft wird, was die Turnierleitung tippt und sieht.
 */

const KART = {
  kind: "builtin", key: "mario-kart-serie", name: "Mario-Kart-Serie", game_hint: "mario kart", needs_game: true,
  summary: "Vorläufe zu viert, die besten zwei kommen weiter bis ins Finale; je Lauf vier Rennen, gewertet vor Ort.",
  settings: { format: "ffa_custom_bracket", event_mode: "local", max_participants: 16 }, timing: { registration_closes_minutes: 1440 },
  stages: [{ number: 1, name: "Vorläufe bis Finale", stage_type: "ffa_custom_bracket", match_type: "ffa", settings: { match_size: 4, qualifiers_per_match: 2 } }],
};
const KO = {
  kind: "builtin", key: "ko-vor-ort", name: "K.-o. vor Ort", game_hint: "", needs_game: true,
  summary: "Ein Abend im Vereinslokal: Einzelausscheidung mit Spiel um Platz 3, die Turnierleitung ruft auf und trägt ein.",
  settings: { format: "single_elim", event_mode: "local", max_participants: 16 }, timing: {}, stages: [],
};

async function mockAdmin(page, sent) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  const json = (route, body) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
  await page.route("**/api/auth/me", (route) => json(route, {
    id: "admin-1", email: "admin@example.test", display_name: "Admin", username: "admin", role: "superadmin",
    is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true,
  }));
  await page.route("**/api/settings/public", (route) => json(route, { club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
  await page.route("**/api/games", (route) => json(route, [{ id: "game-1", name: "Mario Kart 8 Deluxe", slug: "mario-kart-8" }]));
  await page.route("**/api/events**", (route) => json(route, []));
  await page.route("**/api/tournament-templates", (route) => json(route, { builtin: [KO, KART], saved: [] }));
  await page.route("**/api/tournament-templates/preview", (route) => {
    sent.preview = route.request().postDataJSON();
    return json(route, {
      name: KART.name, game_name: "Mario Kart 8 Deluxe", event_title: null, stages: KART.stages,
      tournament: { title: sent.preview.answers.title, format: "ffa_custom_bracket", team_mode: "solo", min_participants: 4, max_participants: 16,
        best_of: 4, event_mode: "local", result_entry_mode: "staff_only", schedule_mode: "fixed_by_staff",
        start_date: sent.preview.answers.start_date, status: "draft", visibility: "public" },
    });
  });
  await page.route("**/api/tournament-templates/create", (route) => {
    sent.create = route.request().postDataJSON();
    return json(route, { id: "t-neu" });
  });
  await page.route("**/api/tournaments/t-neu**", (route) => route.fulfill({ status: 404, contentType: "application/json", body: "{}" }));
}

for (const [name, viewport] of [["Handy", { width: 390, height: 844 }], ["PC", { width: 1440, height: 900 }]]) {
  test(`Turnier aus Vorlage in wenigen Schritten (${name})`, async ({ page }) => {
    const sent = {};
    await page.setViewportSize(viewport);
    await mockAdmin(page, sent);
    await page.goto("/admin/tournaments/from-template");
    await expect(page.getByRole("heading", { name: /turnier aus vorlage/i })).toBeVisible();

    await page.getByTestId("template-choose-builtin:mario-kart-serie").click();
    await expect(page.getByTestId("template-game")).toHaveValue("game-1");
    await page.getByTestId("template-title").fill("Kart-Abend");
    await page.getByTestId("template-start").fill("2027-03-06T19:00");
    await page.getByTestId("template-create").click();

    await expect(page.getByTestId("template-preview-Status")).toHaveText("Entwurf");
    await expect(page.getByTestId("template-preview-stages")).toContainText("Vorläufe bis Finale");
    expect(sent.preview.answers).toEqual({ title: "Kart-Abend", start_date: "2027-03-06T18:00:00.000Z", game_id: "game-1" });
    // Nichts ragt am Handy über den Rand.
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/vorlage-${name}.png`, fullPage: true });

    await page.getByTestId("template-create").click();
    await expect(page).toHaveURL(/\/admin\/tournaments\/t-neu$/);
    expect(sent.create.source).toEqual({ kind: "builtin", key: "mario-kart-serie" });
  });
}

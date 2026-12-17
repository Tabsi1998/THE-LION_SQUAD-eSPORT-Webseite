const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) zu Turnierseite und Turnier-Verwaltung (docs/handbuch/turniere.md): Anmelde-Blatt am Handy,
// Turnier nur für Mitglieder, „Planung prüfen“ beim Bearbeiten und der Map-Pool des Turniers mit eigenem Pool im
// Finale. Die API ist nachgestellt. Nur erfundene Namen und Maps.

const PLAYER = { id: "user-1", username: "probe", display_name: "Probe Spieler", role: "player", user_type: "community_user" };
const ADMIN = { id: "admin-1", username: "admin", display_name: "Admin", role: "superadmin", is_tournament_staff: true, areas: ["tournaments", "content"], mfa_enabled: true, auth_mfa_verified: true };

test.describe("Doku-Bilder Turniere: Seiten", () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.emulateMedia({ reducedMotion: "reduce" });
  });

  test("Anmelde-Blatt am Handy: Start, Check-in, Ort, Regeln kurz, Verbindlich anmelden", async ({ page }) => {
    const json = await grundServer(page, PLAYER);
    const tournament = {
      id: "tournament-1", slug: "probe-cup-herbst", title: "Probe Cup Herbst", status: "registration_open", registration_enabled: true,
      participant_count: 6, max_participants: 16, team_mode: "solo", event_mode: "local", location: "Vereinsheim Probehausen",
      start_date: "2099-10-04T18:00:00+00:00", check_in_from: "2099-10-04T17:00:00+00:00", check_in_until: "2099-10-04T17:45:00+00:00",
      rules: "Fair Play gilt immer. Ergebnisse meldet der Sieger direkt nach dem Spiel. Wer zum Check-in nicht da ist, verliert kampflos. Proteste gehen an die Turnierleitung.",
      game: { id: "game-1", slug: "probe-game", name: "Probespiel", player_id_fields: [] },
      public_phase: { state: "registration_open", label: "Anmeldung" },
    };
    await page.route("**/api/tournaments/probe-cup-herbst", json(tournament));
    await page.route("**/api/tournaments/tournament-1/registrations", json([]));
    await page.route("**/api/teams/my", json([]));
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/tournaments/probe-cup-herbst");
    await page.getByTestId("tournament-register-btn").click();
    const sheet = page.getByRole("dialog");
    await expect(sheet).toBeVisible();
    await expect(page.getByTestId("register-sheet-place")).toHaveText("Vor Ort · Vereinsheim Probehausen");
    await expect(page.getByTestId("register-sheet-rules")).toContainText("Fair Play");
    await expect(page.getByTestId("tournament-register-submit")).toHaveText("Verbindlich anmelden");
    await page.waitForTimeout(500);
    await dokuBild(page, "docs/assets/turniere/anmelde-blatt-handy.png");
  });

  test("Nur für Mitglieder am Handy: schlafender Löwe, Anmelden und Zur Turnierliste", async ({ page }) => {
    const json = await grundServer(page);
    await page.route("**/api/tournaments/vereinsabend-cup", json({ detail: "Nur für Mitglieder" }, 403));
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/tournaments/vereinsabend-cup");
    await expect(page.getByRole("heading", { name: /nur für Mitglieder bzw\. über den QR-Code/ })).toBeVisible();
    await expect(page.getByRole("link", { name: "Anmelden" }).last()).toBeVisible();
    await expect(page.getByRole("link", { name: "Zur Turnierliste" })).toBeVisible();
    await page.waitForTimeout(500);
    await dokuBild(page, "docs/assets/turniere/nur-mitglieder-handy.png");
  });

  test("Planung prüfen am Handy: Check-in endet vor seiner Öffnung", async ({ page }) => {
    const json = await grundServer(page, ADMIN);
    const tournament = {
      id: "t-1", slug: "herbst-cup", title: "Probe Herbst-Cup", status: "registration_open", format: "single_elim", team_mode: "solo", max_participants: 16,
      start_date: "2026-10-31T17:00:00+00:00", check_in_from: "2026-10-31T15:00:00+00:00", check_in_until: "2026-10-31T15:30:00+00:00",
      registration_enabled: true, discord_registration: true,
      can_manage_structure: true, can_manage_results: true, can_manage_all_results: true, can_plan_matches: true, staff_scopes: [],
      can_check_in: true, can_manage_participants: true, can_assign_stations: true, can_use_staff_tools: true,
    };
    await page.route("**/api/tournaments/t-1/bracket**", json({ rounds: [] }));
    for (const name of ["registrations", "stages", "matches-v2", "groups", "staff"]) await page.route(`**/api/tournaments/t-1/${name}**`, json([]));
    for (const name of ["stations", "users", "teams", "games", "events", "access-links"]) await page.route(`**/api/${name}**`, json([]));
    await page.route("**/api/tournaments/t-1?**", json(tournament));
    await page.route("**/api/tournaments/t-1", json(tournament));
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/admin/tournaments/t-1?tab=edit");
    const from = page.getByTestId("tr-edit-checkin-from");
    await expect(from).toBeVisible();
    // Öffnung nach hinten geschoben: jetzt endet der Check-in, bevor er öffnet.
    await from.fill("2026-10-31T16:50");
    const warning = page.getByTestId("tr-edit-planning-warnings");
    await expect(warning).toContainText("Der Check-in endet vor seiner Öffnung.");
    await from.evaluate((node) => node.scrollIntoView({ block: "center" }));
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/turniere/planung-pruefen-bearbeiten-handy.png");
  });

  test("Map-Pool des Turniers und das Finale mit eigenem Pool", async ({ page }) => {
    const json = await grundServer(page, ADMIN);
    // Vorschaubilder der Maps: schlichte Silhouetten in eigener Farbe, kein Bild eines Herstellers.
    const tones = { hafen: "#1f7a6b", glut: "#b5401e", kupfer: "#8a5a1c", nebel: "#5c5f66", sturm: "#2c3a8c" };
    await page.route("**/media/doku-maps/*.svg", (route) => {
      const key = route.request().url().split("/").pop().replace(".svg", "");
      const tone = tones[key] || "#444";
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90" viewBox="0 0 160 90"><rect width="160" height="90" fill="#16181c"/>`
        + `<path d="M0 90 V60 L12 52 L20 58 L30 40 L42 50 L55 30 L66 46 L80 36 L92 52 L104 34 L118 48 L130 38 L144 54 L160 44 V90 Z" fill="${tone}"/></svg>`;
      return route.fulfill({ contentType: "image/svg+xml", body: svg });
    });
    const map = (id, name, modes) => ({ id, slug: id, name, modes, status: "active", image_url: `/media/doku-maps/${id}.svg` });
    const LIBRARY = [map("hafen", "Hafenkante", ["stellung", "snd"]), map("glut", "Glutsenke", ["stellung", "kontrolle"]), map("kupfer", "Kupfermine", ["stellung", "snd", "kontrolle"]),
      map("nebel", "Nebelwerk", ["snd", "kontrolle"]), map("sturm", "Sturmdeck", ["snd"])];
    const byId = Object.fromEntries(LIBRARY.map((item) => [item.id, item]));
    const group = (mode, label, ids) => ({ mode, label, maps: ids.map((id) => ({ map_id: id, slug: id, name: byId[id].name, image_url: byId[id].image_url })) });
    const GAME = { id: "g1", name: "Probe Shooter", slug: "probe-shooter", modes: [{ mode: "stellung", label: "Stellung" }, { mode: "snd", label: "Suchen & Zerstören" }, { mode: "kontrolle", label: "Kontrolle" }] };
    const POOLS = {
      game: GAME, library: LIBRARY, sources: [], default_pool: null,
      tournament: { id: "pool-t", version: 2, origin: "tournament", saved_at: "2026-10-20T16:00:00Z", stale: false, outdated_map_ids: ["nebel"],
        modes: [group("stellung", "Stellung", ["hafen", "glut", "kupfer"]), group("snd", "Suchen & Zerstören", ["nebel", "hafen", "sturm", "kupfer"]), group("kontrolle", "Kontrolle", ["glut", "nebel"])] },
      stages: [
        { stage_id: "s-gruppe", name: "Gruppenphase", number: 1, pool: null },
        { stage_id: "s-finale", name: "Finale", number: 2, pool: { id: "pool-f", version: 1, origin: "stage", saved_at: "2026-10-20T16:10:00Z", stale: false, outdated_map_ids: [],
          modes: [group("snd", "Suchen & Zerstören", ["hafen", "nebel", "sturm"])] } },
      ],
    };
    const tournament = {
      id: "t-1", slug: "herbst-cup", title: "Probe Herbst-Cup", status: "registration_open", format: "single_elim", team_mode: "team", max_participants: 16,
      game_id: "g1", game: { id: "g1", name: "Probe Shooter" },
      can_manage_structure: true, can_manage_results: true, can_manage_all_results: true, can_plan_matches: true, staff_scopes: [],
      can_check_in: true, can_manage_participants: true, can_assign_stations: true, can_use_staff_tools: true,
    };
    await page.route("**/api/tournaments/t-1/bracket**", json({ rounds: [] }));
    for (const name of ["registrations", "stages", "matches-v2", "groups", "staff"]) await page.route(`**/api/tournaments/t-1/${name}**`, json([]));
    for (const name of ["stations", "users", "teams", "games", "events", "access-links"]) await page.route(`**/api/${name}**`, json([]));
    await page.route("**/api/tournaments/t-1?**", json(tournament));
    await page.route("**/api/tournaments/t-1", json(tournament));
    await page.route("**/api/map-pools/tournaments/t-1/admin", json(POOLS));
    await page.setViewportSize({ width: 1440, height: 1600 });
    await page.goto("/admin/tournaments/t-1?tab=maps");
    const panel = page.getByTestId("map-pool-panel");
    await expect(panel).toBeVisible();
    await expect(page.getByTestId("tournament-pool-status")).toContainText("Version 2");
    await expect(page.getByTestId("tournament-pool-outdated")).toContainText("Nebelwerk");
    await page.getByTestId("stage-pool-edit-s-finale").click();
    await expect(page.getByTestId("stage-pool-s-finale-status")).toContainText("Version 1");
    await expect(panel.locator("img")).toHaveCount(20);
    await page.waitForTimeout(400);
    await dokuBild(panel, "docs/assets/turniere/maps-turnier-pool.png");
  });
});

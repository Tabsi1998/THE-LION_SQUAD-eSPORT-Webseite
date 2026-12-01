const fs = require("node:fs");
const path = require("node:path");
const { test, expect } = require("@playwright/test");

// Erfolge neu, Stufe 3, Teil A (#2741): Szenen der geheimen Erfolge, Wappen der legendären und das Siegel für Ungefundene.
// - Vorschau der Verwaltung: alle Szenen, das Siegel und alle Wappen; Antippen legt eine Ebene über die Seite (an <body>,
//   fest positioniert - nichts wird am Kartenrand abgeschnitten), Legendär reicht doppelt so weit; bei „Bewegung
//   reduzieren“ entsteht keine Ebene.
// - Profil → Erfolge: gefundene Geheime als Szene, Legendäre als Wappen, Ungefundene als Siegel mit „???“, Tipp und
//   Finder-Anteil - ohne Namen. axe (WCAG 2.1 A/AA) und Kontrast bei 390 und 1440 px.
// Mit E2E_SHOTS_DIR legt der Test die Bilder zum Abnehmen dort ab, sonst hängen sie am Bericht. Alles erfunden.

const SECRET = ["konami", "lost", "witching_hour", "lucky_seven", "palindrome", "echo", "night_shift", "explorer", "lion_tamer", "full_moon", "leap_day", "snow_king", "first_egg", "sprinter", "night_owl"];
const LEGEND = ["ehrenloewe", "hall_of_fame", "iron_lion", "sponsor_friend", "streamer_verified", "founding_member", "pioneer", "beta_tester", "lan_founder", "season_mvp", "grand_slam", "completionist", "gamers_heaven", "new_year", "advent_all", "halloween", "egg_king", "year_champion"];
const SHOTS = process.env.E2E_SHOTS_DIR || "";

async function keep(testInfo, name, body) {
  if (SHOTS) {
    fs.mkdirSync(SHOTS, { recursive: true });
    fs.writeFileSync(path.join(SHOTS, name), body);
  }
  await testInfo.attach(name, { body, contentType: "image/png" });
}

function consent(page) {
  return page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
}

async function mockAdmin(page) {
  await consent(page);
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url()).pathname;
    if (url.endsWith("/api/auth/me")) {
      return route.fulfill({ contentType: "application/json", body: JSON.stringify({ id: "admin-1", email: "admin@example.test", display_name: "Admin", username: "admin", role: "superadmin", is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true }) });
    }
    if (route.request().method() !== "GET") return route.fulfill({ status: 405, contentType: "application/json", body: "{}" });
    const list = url.includes("/notifications") || url.endsWith("/games") || url.includes("/achievements/groups") || url.includes("/achievements/tiers");
    return route.fulfill({ status: 200, contentType: "application/json", body: list ? "[]" : "{}" });
  });
}

// ------------------------------------------------------------------ Profil mit Szene, Wappen und Siegeln

const ME = { id: "u-sternfahrer", username: "sternfahrer", display_name: "Sternfahrer", role: "player", is_club_member: true };
const PROFILE = {
  ...ME, privacy_public_profile: true, created_at: "2023-03-01T10:00:00Z",
  stats: { points: 900, wins: 1, top3: 2, tournaments: 3, fast_laps: 0 },
  achievement_level: { level: 9, points: 900, next_level_points: 1000, progress: 40 },
  teams: [], awards: [], honours: [], tournaments: [], f1_bests: [], references: { items: [], stats: {} }, relationship: { status: "self" },
};
const tier = (code, groupCode, material, extra = {}) => ({
  code, group_code: groupCode, rank: material === "legendary" ? 8 : 9, level: 5, name: extra.name, material,
  material_name: material === "legendary" ? "Legendär" : "Geheim", level_name: material === "legendary" ? "Legendär" : "Geheim", material_color: material === "legendary" ? "#FF3B30" : "#A855F7",
  points: material === "legendary" ? 250 : 40, earned: true, earned_at: "2026-11-30T19:00:00Z", current: 1, target: 1, percent: 100, ...extra,
});
const SEALED = [
  { hint: "Kennst du noch die alten Cheatcodes? Probier sie ruhig aus.", found_percent: 4.2 },
  { hint: "Schau vor dem Match öfter mal zum Himmel hinauf.", found_percent: 0.8 },
  { hint: "Manche Tage stehen nicht in jedem Kalender – sei dann da.", found_percent: 0 },
];
const ME_ACHIEVEMENTS = {
  level: { level: 9, title: "Jäger", prestige: 0, points: 900, next_level_points: 1000, progress: 40 },
  groups: [
    { code: "snow_king", name: "Schneekönig", category: "hidden", hidden: true, art: "snow-king", icon: "snowflake", description: "Fünfzig Schneeflocken gefangen.", tier_count: 1, earned_count: 1,
      tiers: [tier("snow_king_1", "snow_king", "hidden", { name: "Schneekönig", art: "snow-king", reason_text: "Für deine fünfzigste Schneeflocke." })] },
    { code: "ehrenloewe", name: "Ehrenlöwe", category: "special", art: "honor-lion", icon: "crown", is_special: true, description: "Die höchste Ehrung des Vereins.", tier_count: 1, earned_count: 1,
      tiers: [tier("ehrenloewe_1", "ehrenloewe", "legendary", { name: "Ehrenlöwe", art: "honor-lion", manual_only: true })] },
  ],
  awards: [],
  pinned_codes: [],
  pinned: [],
  next_up: [],
  hidden: { total: 15, earned: 1, sealed: SEALED },
  progress: { count: 2, points: 290, categories: { hidden: 1, special: 1 }, negative: 0, member: true, category_progress: {}, categories_complete: 0 },
};

async function mockProfile(page) {
  await consent(page);
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (url.startsWith("/changes")) return route.abort();
    if (url === "/auth/me") return json(ME);
    if (url === "/achievements/evaluate") return json({ newly_awarded: 0 });
    if (request.method() !== "GET") return json({ ok: true });
    if (url === "/users/public/sternfahrer") return json(PROFILE);
    if (url === "/achievements/me") return json(ME_ACHIEVEMENTS);
    if (url === `/achievements/user/${ME.id}`) return json({ groups: ME_ACHIEVEMENTS.groups, awards: [], hidden: ME_ACHIEVEMENTS.hidden });
    if (url === "/achievements/me/ceremony") return json({ seen_until: "2099-01-01T00:00:00Z", seen_codes: [] });
    if (url === "/users/me/profile-completeness") return json({ score: 80, missing: [] });
    if (url === "/users/me/level") return json({ level: 9, title: "Jäger", prestige: 0 });
    if (url === "/seasonal/active") return json({ now: "2026-11-30T12:00:00+01:00", enabled: true, preview: false, weather: null, seasons: [] });
    if (url === "/friends") return json({ incoming: [], friends: [], outgoing: [] });
    const objects = ["/settings/public", "/home/about", "/users/me/notification-preferences", "/chats/unread"];
    return json(objects.includes(url) ? {} : []);
  });
}

async function axe(page, { contrastOnly = false } = {}) {
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  return page.evaluate(async (onlyContrast) => {
    const options = onlyContrast ? { runOnly: { type: "rule", values: ["color-contrast"] } } : { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } };
    const result = await window.axe.run(document.querySelector("[data-testid='achievement-hidden-summary']") || document, options);
    return result.violations
      .filter((v) => onlyContrast || ["serious", "critical"].includes(v.impact))
      .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`);
  }, contrastOnly);
}

test.describe("Szenen und Wappen (#2741)", () => {
  test("Vorschau zeigt alle Szenen, das Siegel und alle Wappen - Antippen spielt die Szene über der Seite", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1440, height: 1100 });
    await mockAdmin(page);
    await page.goto("/admin/achievements/preview");
    await expect(page.getByTestId("preview-scenes")).toBeVisible();
    for (const code of SECRET) await expect(page.getByTestId(`preview-scene-${code}`).locator("svg")).toHaveAttribute("data-scene", code);
    for (const code of LEGEND) await expect(page.getByTestId(`preview-crest-${code}`).locator("svg")).toHaveAttribute("data-scene", code);
    await expect(page.getByTestId("preview-seal").locator("svg")).toHaveAttribute("data-shape", "seal");
    // Die Bilder kurz nach dem Laden - die Szenen sind dann in Bewegung.
    await page.waitForTimeout(1200);
    await keep(testInfo, "galerie-geheime-szenen.png", await page.getByTestId("preview-scenes").screenshot());
    await keep(testInfo, "galerie-legendaere-wappen.png", await page.getByTestId("preview-crests").screenshot());
    await keep(testInfo, "siegel-ungefunden.png", await page.getByTestId("preview-seal").screenshot());

    // Antippen: Geheim und Legendär - die Ebene hängt an <body>, liegt fest über der Seite, Legendär doppelt so weit.
    await page.getByTestId("preview-scene-witching_hour").click();
    const secret = page.locator(".tls-scene-burst[data-scene='witching_hour']");
    await expect(secret).toHaveCount(1);
    expect(await secret.evaluate((node) => [node.parentElement === document.body, getComputedStyle(node).position])).toEqual([true, "fixed"]);
    await page.waitForTimeout(400);
    await keep(testInfo, "antippen-geisterstunde.png", await page.screenshot());
    await page.getByTestId("preview-crest-ehrenloewe").click();
    const legend = page.locator(".tls-scene-burst[data-scene='ehrenloewe']");
    await expect(legend).toHaveAttribute("data-kind", "legendary");
    expect(await legend.locator(".tls-scene-burst__fx").evaluate((node) => node.style.getPropertyValue("--k"))).toBe("2");
    await page.waitForTimeout(400);
    await keep(testInfo, "antippen-ehrenloewe.png", await page.screenshot());
    await expect(legend).toHaveCount(0, { timeout: 8000 });
  });

  test("bei „Bewegung reduzieren“ entsteht beim Antippen keine Ebene und keine Szene bewegt sich", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockAdmin(page);
    await page.goto("/admin/achievements/preview");
    const tile = page.getByTestId("preview-scene-konami");
    await expect(tile.locator("svg")).toHaveAttribute("data-scene", "konami");
    await expect(tile.locator("svg")).not.toHaveClass(/tls-badge--animate/);
    await tile.click();
    await page.getByTestId("preview-crest-year_champion").click();
    await page.waitForTimeout(300);
    await expect(page.locator(".tls-scene-burst")).toHaveCount(0);
  });

  for (const width of [390, 1440]) {
    test(`Profil bei ${width} px: Szene, Wappen und Siegel mit Tipp - axe und Kontrast`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: width < 600 ? 844 : 1000 });
      await mockProfile(page);
      await page.goto("/u/sternfahrer?tab=achievements");
      await expect(page.getByTestId("profile-achievements-tab")).toBeVisible();
      const summary = page.getByTestId("achievement-hidden-summary");
      await expect(summary).toBeVisible();
      await expect(summary.getByTestId("achievement-seal")).toHaveCount(SEALED.length);
      for (const seal of SEALED) await expect(summary.getByText(seal.hint)).toBeVisible();
      await expect(summary.getByText("4,2 % haben ihn gefunden")).toBeVisible();
      await expect(summary.getByText("0 % haben ihn gefunden")).toBeVisible();
      await expect(summary.getByText("???")).toHaveCount(SEALED.length);
      await expect(summary.locator("svg[data-shape='seal']")).toHaveCount(SEALED.length);
      await expect(summary.locator("svg[data-scene]")).toHaveCount(0);
      // Gefunden: Szene und Wappen in den Karten.
      await expect(page.locator("svg[data-scene='snow_king']").first()).toBeVisible();
      await expect(page.locator("svg[data-scene='ehrenloewe']").first()).toBeVisible();
      await summary.scrollIntoViewIfNeeded();
      await page.waitForTimeout(600);
      await keep(testInfo, `profil-${width}.png`, await page.screenshot({ fullPage: true }));
      expect(await axe(page)).toEqual([]);
      expect(await axe(page, { contrastOnly: true })).toEqual([]);
      // Antippen einer gefundenen Szene in der Karte: die Ebene liegt über der Seite, nicht in der Karte.
      await page.getByTestId("achievement-group-snow_king").locator("button").first().click();
      await page.getByTestId("achievement-celebrate-snow_king_1").click();
      const layer = page.locator(".tls-scene-burst[data-scene='snow_king']");
      await expect(layer).toHaveCount(1);
      expect(await layer.evaluate((node) => node.parentElement === document.body)).toBe(true);
    });
  }
});

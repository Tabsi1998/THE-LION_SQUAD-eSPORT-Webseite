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

// Neutrale Kennungen (scene_id) - die Codes liest nur der Test aus sceneCodes.json.
const CODES = require("../src/components/achievements/scenes/sceneCodes.json");
const SECRET = Object.values(CODES.secret);
const LEGEND = Object.values(CODES.legendary);
const SNOW = CODES.secret.snow_king;
const GHOST = CODES.secret.witching_hour;
const HONOR = CODES.legendary.ehrenloewe;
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
    { code: "snow_king", name: "Schneekönig", category: "hidden", hidden: true, art: "snow-king", icon: "snowflake", scene_id: SNOW, description: "Fünfzig Schneeflocken gefangen.", tier_count: 1, earned_count: 1,
      tiers: [tier("snow_king_1", "snow_king", "hidden", { name: "Schneekönig", art: "snow-king", scene_id: SNOW, reason_text: "Für deine fünfzigste Schneeflocke." })] },
    { code: "ehrenloewe", name: "Ehrenlöwe", category: "special", art: "honor-lion", icon: "crown", is_special: true, scene_id: HONOR, description: "Die höchste Ehrung des Vereins.", tier_count: 1, earned_count: 1,
      tiers: [tier("ehrenloewe_1", "ehrenloewe", "legendary", { name: "Ehrenlöwe", art: "honor-lion", scene_id: HONOR, manual_only: true, reason_text: "Für herausragenden Einsatz im Verein." })] },
  ],
  awards: [],
  pinned_codes: [],
  pinned: [],
  next_up: [],
  hidden: { total: 15, earned: 1, sealed: SEALED },
  progress: { count: 2, points: 290, categories: { hidden: 1, special: 1 }, negative: 0, member: true, category_progress: {}, categories_complete: 0 },
};

// Eine Vergabe genügt, damit das fremde Profil den Reiter „Erfolge“ zeigt.
const FOREIGN_AWARDS = [{ code: "ehrenloewe_1", award_id: "aw-1", name: "Ehrenlöwe", group_name: "Ehrenlöwe", group_category: "special", material: "legendary", rank: 8, level: 5, scene_id: HONOR, earned_at: "2026-10-19T18:00:00Z" }];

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
    // Fremdes Profil (#2741): nur „x von y gefunden“ - der Server schickt keine Siegel.
    if (url === "/users/public/nachbarin") return json({ ...PROFILE, id: "u-nachbarin", username: "nachbarin", display_name: "Nachbarin", relationship: { status: "none" } });
    if (url === "/achievements/user/u-nachbarin") return json({ groups: ME_ACHIEVEMENTS.groups, awards: FOREIGN_AWARDS, pinned: FOREIGN_AWARDS, hidden: { total: 15, earned: 4 }, achievements_hidden: false });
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
    await page.getByTestId("preview-scenes-open").click();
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
    await page.getByTestId(`preview-scene-${GHOST}`).click();
    const secret = page.locator(`.tls-scene-burst[data-scene='${GHOST}']`);
    await expect(secret).toHaveCount(1);
    expect(await secret.evaluate((node) => [node.parentElement === document.body, getComputedStyle(node).position])).toEqual([true, "fixed"]);
    await page.waitForTimeout(400);
    await keep(testInfo, "antippen-geisterstunde.png", await page.screenshot());
    await page.getByTestId(`preview-crest-${HONOR}`).click();
    const legend = page.locator(`.tls-scene-burst[data-scene='${HONOR}']`);
    await expect(legend).toHaveAttribute("data-kind", "legendary");
    expect(await legend.locator(".tls-scene-burst__fx").evaluate((node) => node.style.getPropertyValue("--k"))).toBe("2");
    await page.waitForTimeout(400);
    await keep(testInfo, "antippen-ehrenloewe.png", await page.screenshot());
    await expect(legend).toHaveCount(0, { timeout: 8000 });
  });

  test("Verleihung Legendär: das eigene Wappen auf beiden Bannern", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockAdmin(page);
    await page.goto("/admin/achievements/preview");
    await page.getByTestId("ceremony-material").selectOption("legendary");
    await page.getByTestId("ceremony-play").click();
    await expect(page.getByTestId("achievement-unlock-overlay")).toBeVisible();
    const crests = page.getByTestId("ceremony-crest");
    await expect(crests).toHaveCount(2);
    await expect(crests.first()).toHaveAttribute("data-scene", HONOR);
    await expect(crests.first().locator("svg[data-crest-emblem]")).toBeVisible();
    await expect(page.getByTestId("ceremony-badge")).toHaveAttribute("data-scene", HONOR);
    await page.waitForTimeout(1800);
    await keep(testInfo, "verleihung-legendaer-wappen.png", await page.screenshot());
    await page.keyboard.press("Escape");
  });

  test("fremdes Profil: nur „x von 15 geheimen gefunden“, keine Siegel und keine Tipps", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await mockProfile(page);
    await page.goto("/u/nachbarin?tab=achievements");
    const count = page.getByTestId("profile-hidden-found");
    await expect(count).toHaveText("4 von 15 geheimen gefunden");
    await expect(page.getByTestId("achievement-seal")).toHaveCount(0);
    for (const seal of SEALED) await expect(page.getByText(seal.hint)).toHaveCount(0);
    await count.scrollIntoViewIfNeeded();
    await keep(testInfo, "fremdes-profil-nur-anzahl.png", await page.screenshot());
  });

  test("angehefteter Ehrenlöwe zeigt sein Wappen (Nachprüfung #2741)", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await mockProfile(page);
    await page.goto("/u/nachbarin");
    const pin = page.getByTestId("profile-pinned-ehrenloewe_1");
    await expect(pin).toBeVisible();
    await expect(pin.locator(`svg[data-scene='${HONOR}']`)).toBeVisible();
    await pin.scrollIntoViewIfNeeded();
    await page.waitForTimeout(600);
    await keep(testInfo, "angeheftet-ehrenloewe.png", await pin.screenshot());
  });

  test("bei „Bewegung reduzieren“ entsteht beim Antippen keine Ebene und keine Szene bewegt sich", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockAdmin(page);
    await page.goto("/admin/achievements/preview");
    await page.getByTestId("preview-scenes-open").click();
    const tile = page.getByTestId(`preview-scene-${SECRET[0]}`);
    await expect(tile.locator("svg")).toHaveAttribute("data-scene", SECRET[0]);
    await expect(tile.locator("svg")).not.toHaveClass(/tls-badge--animate/);
    await tile.click();
    await page.getByTestId(`preview-crest-${LEGEND.at(-1)}`).click();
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
      await expect(summary.getByText("Noch niemand hat ihn gefunden")).toBeVisible();
      await expect(summary.getByText("???")).toHaveCount(SEALED.length);
      await expect(summary.locator("svg[data-shape='seal']")).toHaveCount(SEALED.length);
      await expect(summary.locator("svg[data-scene]")).toHaveCount(0);
      // Gefunden: Szene in der Karte, Legendär als Banner-Karte mit großer Medaille.
      await expect(page.locator(`svg[data-scene='${SNOW}']`).first()).toBeVisible();
      const legend = page.getByTestId("achievement-legend-ehrenloewe");
      await expect(legend).toBeVisible();
      await expect(legend.locator(`svg[data-scene='${HONOR}']`)).toBeVisible();
      await legend.scrollIntoViewIfNeeded();
      await page.waitForTimeout(800);
      await keep(testInfo, `legendaer-banner-${width}.png`, await legend.screenshot());
      await summary.scrollIntoViewIfNeeded();
      await page.waitForTimeout(600);
      await keep(testInfo, `profil-${width}.png`, await page.screenshot({ fullPage: true }));
      expect(await axe(page)).toEqual([]);
      expect(await axe(page, { contrastOnly: true })).toEqual([]);
      // Antippen einer gefundenen Szene in der Karte: die Ebene liegt über der Seite, nicht in der Karte.
      await page.getByTestId("achievement-group-snow_king").locator("button").first().click();
      await page.getByTestId("achievement-celebrate-snow_king_1").click();
      const layer = page.locator(`.tls-scene-burst[data-scene='${SNOW}']`);
      await expect(layer).toHaveCount(1);
      expect(await layer.evaluate((node) => node.parentElement === document.body)).toBe(true);
    });
  }
});

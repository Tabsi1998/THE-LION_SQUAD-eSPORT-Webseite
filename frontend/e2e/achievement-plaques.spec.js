const fs = require("node:fs");
const path = require("node:path");
const { test, expect } = require("@playwright/test");

// Erfolge neu, Stufe 3, Teil B (#2741): die Blechplaketten der Negativ- und Fun-Stufen.
// - Vorschau der Verwaltung: alle 50 Plaketten mit Namen, eingeklappt bis zum Öffnen; Antippen lässt die Plakette wackeln
//   und spielt ihren eigenen Moment in einer Ebene über der Seite; bei „Bewegung reduzieren“ entsteht keine Ebene.
// - Verwaltung „Negativ & Vorfälle“: die vergebenen Plaketten und die Plakette des gewählten Vorfalls mit Szene.
// - Profil → Erfolge: die Gruppe „Geheim / Fun“ mit ihren Plaketten bei 390 und 1440 px, axe (WCAG 2.1 A/AA) und Kontrast.
// Mit E2E_SHOTS_DIR legt der Test die Bilder zum Abnehmen dort ab, sonst hängen sie am Bericht. Personen erfunden.

const CODES = require("../src/components/achievements/scenes/sceneCodes.json");
const NEG = CODES.negative;
const SHOTS = process.env.E2E_SHOTS_DIR || "";

// Namen und Gruppen aus dem Katalog (backend) - die Szenen selbst kennen sie nicht.
function catalog() {
  const legacy = fs.readFileSync(path.join(__dirname, "../../backend/achievement_catalog/legacy.py"), "utf8");
  const groups = Object.fromEntries([...legacy.matchAll(/\{"code": "(neg_[a-z_]+)", "name": "([^"]+)"/g)].map((m) => [m[1], m[2]]));
  const tiers = [];
  for (const m of legacy.matchAll(/_t\("(neg_[a-z0-9_]+)", "(neg_[a-z_]+)", \d+, "([^"]+)"/g)) tiers.push({ code: m[1], group_code: m[2], name: m[3] });
  const block = legacy.slice(legacy.indexOf("negative_specs = ["), legacy.indexOf('"neg_secret_fun", 1'));
  for (const m of block.matchAll(/\("(neg_[a-z0-9_]+)", "([^"]+)", "[^"]*", "[a-z0-9-]+"\)/g)) tiers.push({ code: m[1], group_code: "neg_secret_fun", name: m[2] });
  return { groups, tiers: tiers.filter((t) => NEG[t.code]).map((t) => ({ ...t, scene_id: NEG[t.code], material: "bronze", rank: 3, level: 1 })) };
}
const CATALOG = catalog();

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

const AWARDS = [
  { user_id: "u-1", username: "kurvenkratzer", display_name: "Kurvenkratzer", tier_code: "neg_invalid_lap", tier_name: "Wandmagnet", group_code: "neg_fastlap", material: "bronze", scene_id: NEG.neg_invalid_lap, earned_at: "2026-11-30T19:00:00Z", context: { note: "Monza Sprint" } },
  { user_id: "u-2", username: "spaetstarterin", display_name: "Spätstarterin", tier_code: "neg_ping_panic", tier_name: "Ping-Panik", group_code: "neg_secret_fun", material: "bronze", scene_id: NEG.neg_ping_panic, earned_at: "2026-11-28T21:00:00Z", context: {} },
];

async function mockAdmin(page) {
  await consent(page);
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    const json = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (url === "/auth/me") return json({ id: "admin-1", email: "admin@example.test", display_name: "Admin", username: "admin", role: "superadmin", is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true });
    if (route.request().method() !== "GET") return route.fulfill({ status: 405, contentType: "application/json", body: "{}" });
    if (url === "/admin/achievements/tiers") return json(CATALOG.tiers);
    if (url === "/admin/achievements/groups") return json(Object.entries(CATALOG.groups).map(([code, name]) => ({ code, name, is_negative: true, category: "negative" })));
    if (url === "/admin/achievements/negative/awards") return json(AWARDS);
    if (url === "/admin/achievements/incident-types") return json([{ key: "afk", tier_code: "neg_afk" }, { key: "rage_quit", tier_code: "neg_rage_quit" }]);
    const list = url.includes("/notifications") || url.endsWith("/games");
    return json(list ? [] : {});
  });
}

// ------------------------------------------------------------------ Profil mit Plaketten

const ME = { id: "u-sternfahrer", username: "sternfahrer", display_name: "Sternfahrer", role: "player", is_club_member: true };
const PROFILE = {
  ...ME, privacy_public_profile: true, created_at: "2023-03-01T10:00:00Z",
  stats: { points: 900, wins: 1, top3: 2, tournaments: 3, fast_laps: 0 },
  achievement_level: { level: 9, points: 900, next_level_points: 1000, progress: 40 },
  teams: [], awards: [], honours: [], tournaments: [], f1_bests: [], references: { items: [], stats: {} }, relationship: { status: "self" },
};
const negTier = (code, extra = {}) => {
  const tier = CATALOG.tiers.find((t) => t.code === code);
  return {
    ...tier, material_name: "Bronze", level_name: "Bronze", material_color: "#CD7F32", points: 0, earned: true, earned_at: "2026-11-30T19:00:00Z",
    current: 0, target: 0, percent: 100, manual_only: true, is_negative: true, secret: true, description: "Ein kleines Missgeschick – nimm's mit Humor.", ...extra,
  };
};
const negGroup = (code, tierCodes) => ({
  code, name: CATALOG.groups[code], category: "negative", is_negative: true, hidden: false, icon: "frown", description: "Freigeschaltete Fun-Erfolge.",
  tier_count: tierCodes.length, earned_count: tierCodes.length, tiers: tierCodes.map((c) => negTier(c)),
});
const ME_ACHIEVEMENTS = {
  level: { level: 9, title: "Jäger", prestige: 0, points: 900, next_level_points: 1000, progress: 40 },
  groups: [
    negGroup("neg_fastlap", ["neg_invalid_lap", "neg_slowest", "neg_reverse"]),
    negGroup("neg_misc", ["neg_holzmedaille", "neg_tilt_master"]),
    negGroup("neg_secret_fun", ["neg_ping_panic", "neg_setup_jenga"]),
  ],
  awards: [], pinned_codes: [], pinned: [], next_up: [],
  hidden: { total: 15, earned: 0, sealed: [] },
  progress: { count: 0, points: 0, categories: {}, negative: 7, member: true, category_progress: {}, categories_complete: 0 },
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

async function axe(page, root, { contrastOnly = false } = {}) {
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  return page.evaluate(async ([selector, onlyContrast]) => {
    const options = onlyContrast ? { runOnly: { type: "rule", values: ["color-contrast"] } } : { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } };
    const result = await window.axe.run(document.querySelector(selector) || document, options);
    return result.violations
      .filter((v) => onlyContrast || ["serious", "critical"].includes(v.impact))
      .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`);
  }, [root, contrastOnly]);
}

test.describe("Blechplaketten (#2741, Teil B)", () => {
  // Scharfe Bilder zum Abnehmen.
  test.use({ deviceScaleFactor: 2 });

  test("Vorschau zeigt alle 50 Plaketten mit Namen - eingeklappt, Antippen wackelt und spielt die Szene", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1440, height: 1300 });
    await mockAdmin(page);
    await page.goto("/admin/achievements/preview");
    await expect(page.getByTestId("preview-plaques-closed")).toBeVisible();
    await expect(page.getByTestId("preview-plaques")).toHaveCount(0);
    await page.getByTestId("preview-plaques-open").click();
    const gallery = page.getByTestId("preview-plaques");
    await expect(gallery).toHaveAttribute("data-count", "50");
    for (const tier of CATALOG.tiers) {
      const tile = page.getByTestId(`preview-plaque-${tier.scene_id}`);
      await expect(tile.locator("svg")).toHaveAttribute("data-shape", "plaque");
      await expect(tile).toContainText(tier.name);
    }
    await expect(gallery.getByTestId("preview-plaque-group")).toHaveCount(7);
    // Drei Bilder an den Gruppengrenzen (Gruppen 1–3, 4–6, 7), kurz nach dem Laden - die Szenen sind dann in Bewegung.
    const groups = gallery.getByTestId("preview-plaque-group");
    for (const [index, [from, to]] of [[0, 2], [3, 5], [6, 6]].entries()) {
      await groups.nth(from).evaluate((node) => node.scrollIntoView({ block: "start" }));
      await page.evaluate(() => window.scrollBy(0, -12));
      await page.waitForTimeout(900);
      const first = await groups.nth(from).boundingBox();
      const last = await groups.nth(to).boundingBox();
      const scrollY = await page.evaluate(() => window.scrollY);
      const clip = { x: first.x - 8, y: first.y + scrollY - 8, width: first.width + 16, height: last.y + last.height - first.y + 16 };
      await keep(testInfo, `galerie-plaketten-${index + 1}.png`, await page.screenshot({ fullPage: true, clip }));
    }

    // Antippen: drei Momente - Wandmagnet (Wackeln), Tilt (Kippen), Ping (Lag-Sprünge).
    for (const [code, shake] of [["neg_invalid_lap", "wobble"], ["neg_tilt_master", "tilt"], ["neg_ping_panic", "lag"]]) {
      const tile = page.getByTestId(`preview-plaque-${NEG[code]}`);
      await tile.scrollIntoViewIfNeeded();
      await page.waitForTimeout(200);
      await tile.click();
      const layer = page.locator(`.tls-scene-burst[data-scene='${NEG[code]}']`);
      await expect(layer).toHaveCount(1);
      await expect(layer).toHaveAttribute("data-kind", "negative");
      await expect(layer).toHaveAttribute("data-shake", shake);
      expect(await layer.evaluate((node) => [node.parentElement === document.body, getComputedStyle(node).position])).toEqual([true, "fixed"]);
      await expect(tile.locator("svg")).toHaveAttribute("data-tapped", "");
      await page.waitForTimeout(450);
      const at = await tile.boundingBox();
      await keep(testInfo, `antippen-${code.replace(/^neg_/, "").replace(/_/g, "-")}.png`, await page.screenshot({ clip: { x: Math.max(0, at.x - 120), y: Math.max(0, at.y - 140), width: at.width + 240, height: at.height + 240 } }));
      await expect(layer).toHaveCount(0, { timeout: 8000 });
      await expect(tile.locator("svg")).not.toHaveAttribute("data-tapped", "");
    }
  });

  test("bei „Bewegung reduzieren“ keine Ebene beim Antippen und keine Bewegung in der Plakette", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockAdmin(page);
    await page.goto("/admin/achievements/preview");
    await page.getByTestId("preview-plaques-open").click();
    const tile = page.getByTestId(`preview-plaque-${NEG.neg_afk}`);
    await expect(tile.locator("svg")).toHaveAttribute("data-shape", "plaque");
    await expect(tile.locator("svg")).not.toHaveClass(/tls-badge--animate/);
    await tile.click();
    await page.waitForTimeout(300);
    await expect(page.locator(".tls-scene-burst")).toHaveCount(0);
    await expect(tile.locator("svg")).not.toHaveAttribute("data-tapped", "");
  });

  test("Verwaltung „Negativ & Vorfälle“: vergebene Plaketten und die Plakette des gewählten Vorfalls", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await mockAdmin(page);
    await page.goto("/admin/achievements?tab=negative");
    await expect(page.getByTestId("negative-plaque-neg_invalid_lap").locator("svg")).toHaveAttribute("data-scene", NEG.neg_invalid_lap);
    await expect(page.getByTestId("negative-plaque-neg_ping_panic").locator("svg")).toHaveAttribute("data-shape", "plaque");
    await page.getByTestId("negative-type").selectOption("rage_quit");
    const preview = page.getByTestId("negative-type-plaque");
    await expect(preview.locator("svg")).toHaveAttribute("data-scene", NEG.neg_rage_quit);
    await preview.click();
    await expect(page.locator(`.tls-scene-burst[data-scene='${NEG.neg_rage_quit}']`)).toHaveCount(1);
    await page.waitForTimeout(500);
    await keep(testInfo, "verwaltung-negativ.png", await page.getByTestId("ach-negative").screenshot());
  });

  for (const width of [390, 1440]) {
    test(`Profil bei ${width} px: die Plaketten der Gruppe „Geheim / Fun“ - axe und Kontrast`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: width < 600 ? 844 : 1000 });
      await mockProfile(page);
      await page.goto("/u/sternfahrer?tab=achievements");
      await expect(page.getByTestId("profile-achievements-tab")).toBeVisible();
      const section = page.getByTestId("achievement-category-negative");
      await expect(section).toBeVisible();
      for (const code of ["neg_fastlap", "neg_misc", "neg_secret_fun"]) {
        const card = page.getByTestId(`achievement-group-${code}`);
        await expect(card.locator("svg[data-shape='plaque']").first()).toBeVisible();
        await card.locator("button").first().click();
      }
      for (const code of ["neg_invalid_lap", "neg_slowest", "neg_reverse", "neg_holzmedaille", "neg_tilt_master", "neg_ping_panic", "neg_setup_jenga"]) {
        await expect(page.getByTestId(`achievement-celebrate-${code}`).locator(`svg[data-scene='${NEG[code]}']`)).toBeVisible();
      }
      await section.scrollIntoViewIfNeeded();
      await page.waitForTimeout(800);
      await keep(testInfo, `profil-plaketten-${width}.png`, await section.screenshot());
      expect(await axe(page, "[data-testid='achievement-category-negative']")).toEqual([]);
      expect(await axe(page, "[data-testid='achievement-category-negative']", { contrastOnly: true })).toEqual([]);
      // Antippen im Profil: die Ebene liegt über der Seite, die Plakette wackelt.
      await page.getByTestId("achievement-celebrate-neg_tilt_master").click();
      const layer = page.locator(`.tls-scene-burst[data-scene='${NEG.neg_tilt_master}']`);
      await expect(layer).toHaveCount(1);
      await expect(layer).toHaveAttribute("data-shake", "tilt");
      expect(await layer.evaluate((node) => node.parentElement === document.body)).toBe(true);
    });
  }
});

test.describe("Blechplaketten in Echtgröße (#2741, Teil B)", () => {
  // Ein Bildpunkt je CSS-Pixel: so groß, wie Nutzer die Plaketten im Profil sehen (56 px).
  test.use({ deviceScaleFactor: 1 });

  test("die Vorschau zeigt alle 50 zusätzlich in Echtgröße", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await mockAdmin(page);
    await page.goto("/admin/achievements/preview");
    await page.getByTestId("preview-plaques-open").click();
    const row = page.getByTestId("preview-plaques-actual");
    for (const tier of CATALOG.tiers) {
      const svg = page.getByTestId(`preview-plaque-actual-${tier.scene_id}`).locator("svg");
      await expect(svg).toHaveAttribute("data-shape", "plaque");
      expect(Math.round((await svg.boundingBox()).width)).toBe(56);
    }
    await row.scrollIntoViewIfNeeded();
    await page.waitForTimeout(600);
    await keep(testInfo, "galerie-plaketten-echtgroesse.png", await row.screenshot());
  });
});

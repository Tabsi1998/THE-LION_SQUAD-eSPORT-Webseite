const { test, expect } = require("@playwright/test");

// Angeheftete Medaille antippen (#2763) bei 390 und 1440 px: Im öffentlichen Profil („Lieblingserfolge“), im eigenen
// Panel „Angeheftet“ und in der Dashboard-Kachel spielt das Antippen die Animation in einer festen Ebene über der Seite
// (nichts wird abgeschnitten), Legendär reicht doppelt so weit und ist als Karte hervorgehoben. Tastatur geht, Ziehen
// zum Sortieren feiert nicht, „Bewegung reduzieren“ lässt nur kurz aufleuchten. Server nachgestellt, Daten erfunden.
// Mit SHOTS_2763=<Ordner> legt der Lauf Bilder für die Abnahme ab.

const SHOTS = process.env.SHOTS_2763 || "";
const ME = { id: "u-stern", username: "sternfalke", display_name: "Sternfalke", role: "player", is_club_member: true };
const PROFILE = {
  ...ME, privacy_public_profile: true, created_at: "2023-03-01T10:00:00Z",
  stats: { points: 900, wins: 1, top3: 2, tournaments: 3, fast_laps: 0 },
  achievement_level: { level: 9, points: 900, next_level_points: 1000, progress: 40 },
  teams: [], awards: [], honours: [], tournaments: [], f1_bests: [], references: { items: [], stats: {} },
};
const award = (code, name, material, materialName, rank, earnedAt, extra = {}) => ({
  code, award_id: `aw-${code}`, name, group_code: code.replace(/_\d+$/, ""), group_name: name.replace(/ [IVX]+$/, ""), material, material_name: materialName,
  rank, level: rank >= 8 ? 5 : 3, points: 40, icon: "swords", earned_at: earnedAt, ...extra,
});
const LEGEND = award("club_founder", "Gründungsmitglied", "legendary", "Legendär", 8, "2026-03-01T10:00:00Z", { icon: "crown", art: "founding-flag" });
const GOLD = award("matches_played_5", "Spielmacher V", "gold", "Gold", 5, "2026-11-20T10:00:00Z", { art: "gamepad" });
const DIAMOND = award("wins_7", "Siegesserie VII", "diamond", "Diamant", 7, "2026-10-02T10:00:00Z", { icon: "trophy", art: "star" });
const AWARDS = [GOLD, DIAMOND, LEGEND];
const PINNED = [LEGEND, GOLD, DIAMOND];
const SUMMARY = {
  level: { level: 9, xp: 900, next_level_xp: 1000, progress: 40, title: "Jäger", prestige: 0 },
  next_up: { code: "matches_played_6", name: "Spielmacher VI", current: 410, target: 500, group_accent: "#23AAE1" },
  last_award: GOLD, count: 3, points: 120, hidden: { total: 13, earned: 0 },
};

async function mockServer(page, { user = null } = {}) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  const saved = [];
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return user ? json(user) : json({ detail: "Bitte melde dich an." }, 401);
    if (path === "/achievements/evaluate") return json({ newly_awarded: 0 });
    if (path === "/achievements/me/pins") {
      const codes = request.postDataJSON()?.tier_codes || [];
      saved.push(codes);
      return json({ pinned_codes: codes, pinned: codes.map((code) => AWARDS.find((a) => a.code === code)).filter(Boolean) });
    }
    if (request.method() !== "GET") return json({ ok: true });
    if (path === "/users/public/sternfalke") return json({ ...PROFILE, relationship: { status: user ? "self" : "none" } });
    if (path === "/achievements/user/u-stern") return json({ groups: [], awards: AWARDS, pinned: PINNED, hidden: { total: 0, earned: 0 }, achievements_hidden: false });
    if (path === "/achievements/me") return json({ level: SUMMARY.level, groups: [], awards: AWARDS, pinned_codes: PINNED.map((a) => a.code), pinned: PINNED, next_up: [] });
    if (path === "/achievements/me/summary") return json(SUMMARY);
    if (path === "/users/me/profile-completeness") return json({ score: 80, missing: [] });
    if (path === "/users/me/level") return json(SUMMARY.level);
    if (path === "/seasonal/active") return json({ now: "2026-12-01T12:00:00+01:00", enabled: true, preview: false, weather: null, seasons: [] });
    if (path === "/friends") return json({ incoming: [], friends: [], outgoing: [] });
    if (path === "/mobile/dashboard") return json({ me: { tournaments: [], events: [], matches: [], staff_matches: [], actions: [] }, season: null, stats: {} });
    const objects = ["/settings/public", "/home/about", "/users/me/notification-preferences", "/chats/unread", "/prizes/me/open-count"];
    return json(objects.includes(path) ? {} : []);
  });
  return { saved };
}

const bursts = (page) => page.locator("body > .tls-medal-burst");
const noSidewaysScroll = (page) => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
async function shot(page, name, target = null) {
  if (!SHOTS) return;
  const options = { path: `${SHOTS}/${name}.png`, animations: "allow" };
  if (target) await target.screenshot(options);
  else await page.screenshot(options);
}

for (const [width, height] of [[390, 844], [1440, 900]]) {
  test.describe(`${width} px`, () => {
    test.skip(({ isMobile }) => Boolean(isMobile), "die Breiten stehen hier ausdrücklich");
    test.use({ viewport: { width, height } });

    test("angeheftete Medaille antippen: Lieblingserfolge im öffentlichen Profil", async ({ page }) => {
      await mockServer(page);
      await page.goto("/u/sternfalke");
      const section = page.getByTestId("profile-pinned-awards");
      await expect(section).toBeVisible();
      const legend = page.getByTestId("profile-pinned-club_founder");
      await expect(legend).toHaveClass(/tls-pinned--legendary/);
      await expect(page.getByTestId("profile-pinned-matches_played_5-stage")).toHaveText("Gold V");
      await expect(page.getByTestId("profile-pinned-matches_played_5-date")).toContainText("November");
      expect(await noSidewaysScroll(page)).toBe(true);
      await section.scrollIntoViewIfNeeded();
      await shot(page, `profil-lieblingserfolge-${width}`, section);

      // Antipp-Fläche mindestens 44 px, als Button mit „… feiern“.
      const goldMedal = page.getByTestId("profile-pinned-matches_played_5-medal");
      await expect(goldMedal).toHaveAccessibleName("Spielmacher V feiern");
      const box = await goldMedal.boundingBox();
      expect(box.width).toBeGreaterThanOrEqual(44);
      expect(box.height).toBeGreaterThanOrEqual(44);

      // Antippen: die Ebene hängt direkt unter <body> (fest über der Seite) - von keiner Karte abgeschnitten.
      await goldMedal.click();
      await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");

      // Legendär per Tastatur: doppelt so weit, ein Bild mitten in der Animation.
      const legendMedal = page.getByTestId("profile-pinned-club_founder-medal");
      await legendMedal.focus();
      await page.keyboard.press("Enter");
      const layer = page.locator("body > .tls-medal-burst[data-material='legendary']");
      await expect(layer).toHaveAttribute("data-reach", "2");
      await page.waitForTimeout(320);
      await shot(page, `profil-legendaer-antippen-${width}`);
    });

    test("angeheftete Medaille antippen: eigenes Panel, Ziehen feiert nicht", async ({ page }) => {
      const { saved } = await mockServer(page, { user: ME });
      await page.goto("/u/sternfalke?tab=achievements");
      const panel = page.getByTestId("achievement-pinned");
      await expect(panel).toBeVisible();
      await expect(page.getByTestId("pinned-award-club_founder")).toHaveClass(/tls-pinned--legendary/);
      await expect(page.getByTestId("pinned-award-matches_played_5-stage")).toHaveText("Gold V");
      await panel.scrollIntoViewIfNeeded();
      await shot(page, `panel-angeheftet-${width}`, panel);

      // Ziehen an der Medaille: die Karte wandert, gefeiert wird nicht.
      const medal = page.getByTestId("pinned-award-matches_played_5-medal");
      const from = await medal.boundingBox();
      await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
      await page.mouse.down();
      for (let step = 1; step <= 8; step += 1) await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2 - step * 14);
      await page.mouse.up();
      await page.waitForTimeout(400);
      await expect(bursts(page)).toHaveCount(0);

      // Die neue Reihenfolge wird gespeichert (falls die Karte einen Platz gewandert ist), die Karten bleiben stehen.
      await page.waitForTimeout(800);
      for (const codes of saved) expect(codes.slice().sort()).toEqual(PINNED.map((a) => a.code).sort());
      await expect(page.getByTestId("pinned-award-matches_played_5")).toBeVisible();

      // Antippen feiert.
      await medal.click();
      await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");
    });

    test("Dashboard-Kachel: die letzte Medaille feiert, die Kachel führt weiter zu den Erfolgen", async ({ page }) => {
      await mockServer(page, { user: ME });
      await page.goto("/dashboard");
      const tile = page.getByTestId("dashboard-achievements");
      await expect(tile).toBeVisible();
      await expect(page.getByTestId("dashboard-achievements-last")).toContainText("Gold V");
      await tile.scrollIntoViewIfNeeded();
      await shot(page, `dashboard-kachel-${width}`, tile);
      await page.getByTestId("dashboard-achievements-last-medal").click();
      await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");
      await expect(page).toHaveURL(/\/dashboard$/);
      // Ein Klick irgendwo sonst auf der Kachel (hier auf „Level 9“) trifft den überspannenden Link.
      const level = await page.getByTestId("dashboard-achievements-level").boundingBox();
      await page.mouse.click(level.x + level.width / 2, level.y + level.height / 2);
      await expect(page).toHaveURL(/\/u\/me\?tab=achievements|\/u\/sternfalke/);
    });

    test("„Bewegung reduzieren“: nur ein kurzes Aufleuchten, keine Ebene", async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await mockServer(page);
      await page.goto("/u/sternfalke");
      await page.getByTestId("profile-pinned-club_founder-medal").click();
      await page.waitForTimeout(200);
      await expect(bursts(page)).toHaveCount(0);
    });
  });
}

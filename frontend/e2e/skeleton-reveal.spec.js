const { test, expect } = require("@playwright/test");

// Laden ohne Springen (#1679): Startseite, Turnierseite, Vereinsmitglied und Spielerprofil bei 390 und 1440 px über
// eine langsame Verbindung (die Antworten kommen 1,5 s später). Solange steht ein Skelett in der Form des Inhalts da,
// kein Kreisel; danach blendet der Inhalt weich ein und der Layout-Sprung (CLS) bleibt nahe null (unter 0,05).
// SHOT_DIR=… legt je Seite ein Bild vom Skelett und eines vom fertigen Inhalt für die Abnahme ab.
// Die API ist nachgestellt, alle Namen sind erfunden.

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const SHOTS = process.env.SHOT_DIR || "";
const DELAY = 1500;
const LONG = "Ein langer Absatz, damit die Seite wie im Alltag mehr als einen Bildschirm füllt. ".repeat(6);

const HOME = { has_live: false, live: {}, today: {}, soon: {}, upcoming: {}, news: [], featured_news: [], stats: {}, club_numbers: {} };
const TOURNAMENT = {
  id: "t1", slug: "winter-cup", title: "Winter-Cup 2026", status: "registration_open", format: "single_elim", platform: "PC",
  game: { display_name: "Rocket League", short_name: "RL" }, start_date: "2026-11-14T10:00:00+01:00", max_participants: 16,
  participant_count: 0, registration_enabled: true, description: LONG, rules: [LONG],
  public_phase: { state: "registration", label: "Anmeldung offen" },
};
const MEMBER = {
  id: "mp1", slug: "kiwikomet", display_name: "KiwiKomet", gamertag: "KiwiKomet", role_title: "Kassier", bio: LONG,
  games: [], platforms: [], references: [], reference_stats: {},
};
const PROFILE = {
  id: "u5", username: "neonfalke", display_name: "NeonFalke", role: "player", country: "AT", bio: LONG,
  created_at: "2025-03-01T10:00:00+00:00", stats: {}, teams: [], tournaments: [], awards: [], achievement_level: { level: 7, progress: 40 },
};

const PAGES = [
  { name: "startseite", path: "/" },
  { name: "turnier", path: "/tournaments/winter-cup", ready: "tournament-title" },
  { name: "vereinsmitglied", path: "/members/kiwikomet", ready: "member-profile-content" },
  { name: "spielerprofil", path: "/u/neonfalke", ready: "profile-content" },
];

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
    // Layout-Sprünge mitzählen wie Chrome für CLS (ohne Sprünge direkt nach einer Eingabe).
    window.__cls = 0;
    new window.PerformanceObserver((list) => {
      for (const entry of list.getEntries()) if (!entry.hadRecentInput) window.__cls += entry.value;
    }).observe({ type: "layout-shift", buffered: true });
  });
  const late = (body) => (route) => setTimeout(() => route.fulfill(json(body)).catch(() => {}), DELAY);
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path === "/auth/me") return route.fulfill(json({ detail: "anonym" }, 401));
    if (path === "/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.example" }));
    if (path === "/home/state") return late(HOME)(route);
    if (path === "/tournaments/winter-cup") return late(TOURNAMENT)(route);
    if (path === "/membership/profiles/kiwikomet") return late(MEMBER)(route);
    if (path === "/users/public/neonfalke") return late(PROFILE)(route);
    return route.fulfill(json([]));
  });
}

test.describe("Laden ohne Springen (#1679)", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breiten werden hier selbst gesetzt");

  for (const entry of PAGES) {
    for (const width of [390, 1440]) {
      test(`${entry.name} bei ${width} px: Skelett, weich ein, CLS nahe null`, async ({ page }) => {
        await page.setViewportSize({ width, height: width < 600 ? 844 : 900 });
        await mockServer(page);
        await page.goto(entry.path, { waitUntil: "domcontentloaded" });
        await expect(page.locator(".tls-skeleton").first()).toBeVisible();
        expect(await page.locator(".animate-spin").count(), "kein Kreisel").toBe(0);
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/${entry.name}-${width}-skelett.png` });
        if (entry.ready) {
          const content = page.getByTestId(entry.ready);
          await expect(content).toBeVisible({ timeout: 10000 });
          if (entry.ready !== "tournament-title") await expect(content).toHaveClass(/tls-content-enter/);
        }
        await expect(page.locator("main [aria-busy='true']")).toHaveCount(0, { timeout: 10000 });
        await page.waitForTimeout(800);
        const cls = await page.evaluate(() => window.__cls);
        test.info().annotations.push({ type: "CLS", description: `${entry.name} ${width} px: ${cls.toFixed(4)}` });
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/${entry.name}-${width}-inhalt.png` });
        expect(cls, `CLS ${entry.name}`).toBeLessThan(0.05);
      });
    }
  }

  test("mit „Bewegung reduzieren“ läuft kein Schimmer", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width: 390, height: 844 });
    await mockServer(page);
    await page.goto("/members/kiwikomet", { waitUntil: "domcontentloaded" });
    const bone = page.locator(".tls-skeleton").first();
    await expect(bone).toBeVisible();
    const shimmer = await bone.evaluate((node) => window.getComputedStyle(node, "::after").display);
    expect(shimmer).toBe("none");
  });
});

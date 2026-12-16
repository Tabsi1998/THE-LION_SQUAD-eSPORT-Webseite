const { test, expect } = require("@playwright/test");

// Bildvergleich der Vereinsseiten (#1309): „Über uns“ und Vorstand bei 390, 768, 1440 und 2560 px - die Seiten, an denen
// die linke Kante umgebaut wurde. Rahmen, Uhr und Ablauf wie in hauptseiten.spec.js (#3060); läuft nur im Projekt „pc“,
// die Breiten setzt der Test selbst. Alle Daten sind erfunden. Anleitung: docs/entwicklung/bildvergleich.md.

const NOW = new Date("2026-06-17T10:00:00+00:00");
const WIDTHS = [390, 768, 1440, 2560];
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const ABOUT = {
  texts: {
    hero_eyebrow: "Über uns", hero_title: "", hero_text: "Ein eingetragener eSports-Verein: wir spielen gemeinsam, organisieren Turniere und treffen uns auch offline.",
    values_title: "Mehr als nur Zocken", values_text: "Gemeinschaft, Spaß und Zusammenhalt.",
    values: [
      { title: "Fairplay", text: "Wir gratulieren auch, wenn wir verlieren.", example: "Nach jedem Match ein „GG“." },
      { title: "Rudel-Mentalität", text: "Niemand wird zurückgelassen." },
      { title: "Ambition", text: "Spaß zuerst – aber wir wollen besser werden." },
    ],
    goals: ["**Eine Heimat schaffen** für eSports-Begeisterte.", "**Vereinsevents** online und offline."],
    timeline: [
      { year: "2023", title: "Gründung in Musterdorf", text: "Sieben Leute, ein Discord, eine Idee." },
      { year: "2024", title: "Erste LAN", text: "42 Gäste, zwei Turniere." },
    ],
    games_title: "Vom Casual bis zum Cup", games_text: "Wir spielen, worin wir auch antreten.",
    offline_title: "Gaming endet nicht am Bildschirm", offline_text: "Grillabende und LAN-Partys.", offline_items: ["Grillabende", "LAN-Partys"],
    cta_title: "Du willst Teil des Rudels werden?", cta_text: "Registriere dich und lerne uns kennen.",
  },
  organization: { name: "Beispielverein", founded_year: 2023, nonprofit: true, source: "manual" },
  numbers: { members: 42, tournaments_completed: 14, years_active: 3 }, numbers_shown: ["members", "tournaments_completed", "years_active"],
  games: [], offline_events: [],
};

const BOARD = [
  { id: "p-obmann", slug: "obmann", display_title: "Obmann", neutral_title: "Obmann/Obfrau", is_active: true, order_index: 1,
    user: { id: "u-leo", display_name: "Leo Beispiel", gamertag: "LeoLöwe", avatar_url: "", photo_url: "", profile_url: "/members/leoloewe" } },
  { id: "p-kassier", slug: "kassier", display_title: "Kassierin", neutral_title: "Kassier:in", is_active: true, order_index: 2,
    user: { id: "u-mira", display_name: "Mira Muster", gamertag: "MiraMaus", avatar_url: "", photo_url: "", profile_url: "/members/miramaus" } },
  { id: "p-jugend", slug: "jugendreferent", display_title: "Jugendreferent", neutral_title: "Jugendreferent:in", is_active: true, order_index: 10,
    user: null, vacant: true, vacancy_text: "Zwei Stunden im Monat – du planst Turniere für Jugendliche." },
];

const OBJECTS = new Set(["/settings/public", "/settings/auth", "/home/about"]);

async function mockApi(page) {
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    if (path === "/auth/me") return route.fulfill(json({ detail: "anonym" }, 401));
    if (request.method() !== "GET") return route.fulfill(json({ ok: true }));
    if (path === "/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/seasonal/active") return route.fulfill(json({ now: NOW.toISOString(), enabled: false, preview: false, weather: null, seasons: [] }));
    if (path === "/home/about") return route.fulfill(json(ABOUT));
    if (path === "/board") return route.fulfill(json(BOARD));
    if (path === "/board/statutes") return route.fulfill(json({ available: false }));
    return route.fulfill(json(OBJECTS.has(path) ? {} : []));
  });
}

async function settle(page) {
  await expect(page.locator("#main-content h1").first()).toBeVisible();
  await expect(page.locator("[aria-busy='true']")).toHaveCount(0, { timeout: 15_000 }).catch(() => {});
  await page.evaluate(() => document.fonts.ready);
}

const PAGES = [
  { name: "ueber-uns", path: "/about" },
  { name: "vorstand", path: "/board" },
];

test.describe("Bildvergleich der Vereinsseiten", () => {
  test.skip(process.env.BILDVERGLEICH !== "1", "nur mit BILDVERGLEICH=1 (docs/entwicklung/bildvergleich.md)");

  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "pc", "die Breiten setzt der Test selbst - einmal reicht");
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  });

  for (const entry of PAGES) {
    for (const width of WIDTHS) {
      test(`${entry.name} bei ${width} px`, async ({ page }) => {
        await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
        await mockApi(page);
        await page.goto(entry.path);
        await settle(page);
        await expect(page).toHaveScreenshot(`verein-${entry.name}-${width}.png`, { fullPage: true, mask: [page.getByTestId("footer-version")] });
      });
    }
  }
});

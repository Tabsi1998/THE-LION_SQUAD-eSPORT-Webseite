const { test, expect } = require("@playwright/test");

// Bildvergleich der Kartenarten (#1310, „Kein Kasten im Kasten“): die sechs Seiten aus e2e/kasten-im-kasten.spec.js -
// Startseite, Turnier, Dashboard, Mitgliederbereich, Event und Profil - bei 390, 768, 1440 und 2560 px. Start, Turnier
// und Profil nimmt hauptseiten.spec.js schon am PC und am Handy auf; hier kommen für sie nur Tablet (768) und
// Breitbild (2560) dazu. Rahmen, Uhr und Ablauf wie in hauptseiten.spec.js (#3060); läuft nur im Projekt „pc“, die
// Breiten setzt der Test selbst. Die Datei muss für sich stehen - der Workflow kopiert nur e2e/bildvergleich auf main.
// Alle Namen und Daten sind erfunden. Anleitung: docs/entwicklung/bildvergleich.md.

const NOW = new Date("2026-06-17T10:00:00+00:00");
const ALL_WIDTHS = [390, 768, 1440, 2560];
const EXTRA_WIDTHS = [768, 2560];
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const ME = { id: "u1", username: "neonfalke", display_name: "NeonFalke", role: "player", email: "neonfalke@example.invalid", is_club_member: true, areas: [], mfa_enabled: false };
const TOURNAMENT = {
  id: "t1", slug: "sommer-cup", title: "Sommer-Cup", status: "registration_open", format: "single_elim", platform: "PlayStation 5",
  game: { display_name: "EA SPORTS FC 26", short_name: "FC26" }, start_date: "2026-06-27T16:00:00+00:00", max_participants: 16,
  participant_count: 4, registration_enabled: true, team_mode: "solo",
  public_phase: { state: "registration", label: "Anmeldung offen", target_at: "2026-06-26T18:00:00+00:00", countdown_kind: "registration_close" },
};
const REGISTRATIONS = ["KiwiKomet", "Sternenstaub Lena", "Morgenrot", "Quantenquokka"].map((name, index) => ({ id: `r${index + 1}`, display_name: name, status: "approved" }));
const EVENT = {
  id: "e1", slug: "sommer-lan", name: "Sommer-LAN", status: "upcoming", visibility: "public", event_type: "lan",
  start_date: "2026-06-20T07:00:00+00:00", end_date: "2026-06-20T20:00:00+00:00", location: "Vereinsheim", city: "Musterstadt",
  description: "Ein Tag LAN mit Turnieren und Fast Laps.", public_phase: { state: "announced", label: "Angekündigt" },
  registrations: [], sponsors: [], albums: [], news: [], f1_challenges: [],
  tournaments: [{ id: "t1", slug: "sommer-cup", title: TOURNAMENT.title, status: "registration_open", start_date: TOURNAMENT.start_date }],
};
const HOME = {
  has_live: false,
  live: { events: [], tournaments: [], challenges: [] },
  today: { events: [], tournaments: [], challenges: [] },
  soon: { events: [EVENT], tournaments: [], challenges: [] },
  upcoming: { events: [], tournaments: [TOURNAMENT], challenges: [] },
  news: [
    { id: "n1", slug: "neue-season", title: "Die neue Season startet", excerpt: "Alles zur Anmeldung.", published_at: "2026-06-16T09:00:00+00:00", category: "verein" },
    { id: "n2", slug: "rueckblick", title: "Rückblick Frühjahrs-LAN", excerpt: "Danke an alle.", published_at: "2026-06-02T18:00:00+00:00", category: "event" },
  ],
  featured_news: [], stats: {}, club_numbers: {},
};
const DASHBOARD = {
  me: {
    tournaments: [{ ...TOURNAMENT, my_registration: { status: "approved" } }], events: [EVENT], matches: [], staff_matches: [],
    actions: [{ id: "checkin-t1", type: "tournament_checkin", label: "Turnier Check-in offen", detail: TOURNAMENT.title, target_type: "tournament", target_id: "sommer-cup", priority: 10 }],
  },
  public: { tournaments: [TOURNAMENT], events: [EVENT] }, news: [], streams: [],
  season: { id: "s1", slug: "2026", name: "Saison 2026", my_rank: 3, my_points: 42, participant_count: 20, leader: { display_name: "KiwiKomet", points: 99 } },
  stats: {},
};
const PROFILE = {
  ...ME, privacy_public_profile: true, created_at: "2023-03-01T10:00:00Z", relationship: { status: "none" },
  stats: { points: 900, wins: 1, top3: 2, tournaments: 3, fast_laps: 0 },
  achievement_level: { level: 9, points: 900, next_level_points: 1000, progress: 40 },
  teams: [], awards: [], honours: [], tournaments: [], f1_bests: [], references: { items: [], stats: {} },
};

// Antworten, die ein Objekt sein müssen; alles Unbekannte bekommt eine leere Liste.
const OBJECTS = new Set(["/settings/auth", "/home/about", "/users/me/notification-preferences", "/chats/unread", "/setup/status", "/me/platform-links"]);

async function mockApi(page, me) {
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
    if (path === "/auth/me") return route.fulfill(me ? json(me) : json({ detail: "anonym" }, 401));
    if (request.method() !== "GET") return route.fulfill(json({ ok: true }));
    if (path === "/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/seasonal/active") return route.fulfill(json({ now: NOW.toISOString(), enabled: false, preview: false, weather: null, seasons: [] }));
    if (path === "/home/state") return route.fulfill(json(HOME));
    if (path === "/tournaments/sommer-cup") return route.fulfill(json(TOURNAMENT));
    if (/^\/tournaments\/(t1|sommer-cup)\/registrations$/.test(path)) return route.fulfill(json(REGISTRATIONS));
    if (/^\/tournaments\/(t1|sommer-cup)\/bracket$/.test(path)) return route.fulfill(json({ matches: [], registrations: REGISTRATIONS }));
    if (path === "/events/sommer-lan") return route.fulfill(json(EVENT));
    if (path === "/mobile/dashboard") return route.fulfill(json(DASHBOARD));
    if (path === "/users/public/neonfalke") return route.fulfill(json(PROFILE));
    if (path === "/achievements/user/u1") return route.fulfill(json({ groups: [], awards: [], pinned: [], hidden: { total: 0, earned: 0 }, achievements_hidden: false }));
    if (path === "/achievements/evaluate") return route.fulfill(json({ newly_awarded: 0 }));
    if (path === "/achievements/me/ceremony") return route.fulfill(json({ seen_until: "2099-01-01T00:00:00Z", seen_codes: [] }));
    if (path === "/prizes/me/open-count") return route.fulfill(json({ count: 0 }));
    if (path === "/users/me/profile-completeness") return route.fulfill(json({ score: 80, missing: [] }));
    if (path === "/users/me") return route.fulfill(json(me || {}));
    return route.fulfill(json(OBJECTS.has(path) ? {} : []));
  });
}

async function settle(page) {
  await expect(page.locator("#main-content h1").first()).toBeVisible();
  await expect(page.locator("[aria-busy='true']")).toHaveCount(0, { timeout: 15_000 }).catch(() => {});
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => document.fonts.ready);
}

const PAGES = [
  { name: "start", path: "/", me: null, widths: EXTRA_WIDTHS },
  { name: "turnier", path: "/tournaments/sommer-cup", me: null, widths: EXTRA_WIDTHS },
  { name: "dashboard", path: "/dashboard", me: ME, widths: ALL_WIDTHS },
  { name: "mitgliederbereich", path: "/members/area", me: ME, widths: ALL_WIDTHS },
  { name: "event", path: "/events/sommer-lan", me: null, widths: ALL_WIDTHS },
  { name: "profil", path: "/u/neonfalke", me: null, widths: EXTRA_WIDTHS },
];

test.describe("Bildvergleich der Kartenarten", () => {
  test.skip(process.env.BILDVERGLEICH !== "1", "nur mit BILDVERGLEICH=1 (docs/entwicklung/bildvergleich.md)");

  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "pc", "die Breiten setzt der Test selbst - einmal reicht");
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  });

  for (const entry of PAGES) {
    for (const width of entry.widths) {
      test(`${entry.name} bei ${width} px`, async ({ page }) => {
        await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
        await mockApi(page, entry.me);
        await page.goto(entry.path);
        await settle(page);
        await expect(page).toHaveScreenshot(`karten-${entry.name}-${width}.png`, { fullPage: true, mask: [page.getByTestId("footer-version")] });
      });
    }
  }
});

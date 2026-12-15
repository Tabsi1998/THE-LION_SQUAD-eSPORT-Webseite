const { test, expect } = require("@playwright/test");

// Bildvergleich der Hauptseiten (#3060): Start, Turnier, Profil und Admin-Start, je am PC und am Handy
// (Projekte in playwright.bildvergleich.config.js). Der Workflow .github/workflows/bildvergleich.yml nimmt die Bilder
// erst mit main auf und vergleicht dann den PR damit - Abweichungen landen als Bericht im Artefakt.
// Damit nur Änderungen am Code auffallen, steht alles fest: die Uhr (Mittwoch, 17. Juni 2026, 12:00 in Wien - keine
// Saison), die API (nachgestellt, erfundene Testdaten), Cookie-Wahl, Farbschema und Bewegung.
// Läuft nur mit BILDVERGLEICH=1; Anleitung: docs/entwicklung/bildvergleich.md.

const NOW = new Date("2026-06-17T10:00:00+00:00");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const PLAYER = { id: "user-1", username: "testspieler", display_name: "Test Spieler", role: "player", mfa_enabled: false };
const ADMIN = {
  id: "admin-1", username: "admin", display_name: "Admin", email: "admin@example.test", role: "superadmin",
  is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true,
};

const TOURNAMENTS = [
  {
    id: "t-sommer", slug: "sommer-cup", title: "Sommer-Cup", game_name: "Rocket League",
    game: { short_name: "RL", display_name: "Rocket League" }, format: "single_elim", platform: "PC", platforms: ["PC"],
    start_date: "2026-06-27T16:00:00+00:00", registration_deadline: "2026-06-26T20:00:00+00:00", status: "registration_open",
    public_phase: { state: "registration_open", label: "Anmeldung offen" }, max_participants: 16, participant_count: 6,
    registration_enabled: true, event_mode: "local", team_size: 1, description: "Ein Abend, ein Pokal: das Sommer-Turnier im Vereinsheim.",
  },
  {
    id: "t-kart", slug: "kart-abend", title: "Kart-Abend", game: { short_name: "MK8DX", display_name: "Mario Kart 8 Deluxe" },
    format: "single_elim", platform: "Switch 2", platforms: ["Switch 2"], start_date: "2026-07-04T16:00:00+00:00", status: "scheduled",
    public_phase: { state: "scheduled", label: "Bald" }, max_participants: 32, participant_count: 0, event_mode: "online",
  },
];
const EVENT = {
  id: "e-lan", slug: "sommer-lan", name: "Sommer-LAN", title: "Sommer-LAN", start_date: "2026-06-19T15:00:00+00:00",
  end_date: "2026-06-19T20:00:00+00:00", status: "scheduled", location: "Vereinsheim",
};
const NEWS = [
  { id: "n1", slug: "neue-saison", title: "Die Sommer-Saison startet", excerpt: "Alles zur Anmeldung.", published_at: "2026-06-17T08:30:00+00:00", category: "verein" },
  { id: "n2", slug: "rueckblick", title: "Rückblick Frühjahrs-LAN", excerpt: "Danke an alle.", published_at: "2026-06-12T18:00:00+00:00", category: "event" },
  { id: "n3", slug: "termine", title: "Termine für den Sommer", excerpt: "Was ansteht.", published_at: "2026-06-01T09:00:00+00:00", category: "verein" },
];
const HOME = {
  has_live: false,
  live: { events: [], tournaments: [], challenges: [] },
  today: { events: [], tournaments: [], challenges: [] },
  soon: { events: [EVENT], tournaments: [], challenges: [] },
  upcoming: { events: [], tournaments: TOURNAMENTS, challenges: [] },
  news: NEWS, featured_news: [], stats: {}, club_numbers: {},
};
const REGISTRATIONS = ["Anna", "Ben", "Cleo", "Dario", "Emil", "Test Spieler"].map((name, index) => ({
  id: `r-${index}`, status: "approved", user_id: `u-${index}`, display_name: name, username: name.toLowerCase().replace(" ", ""),
  created_at: "2026-06-10T12:00:00+00:00",
}));
const PROFILE = {
  ...PLAYER, privacy_public_profile: true, created_at: "2024-03-01T10:00:00Z", bio: "Spielt am liebsten Rocket League.",
  stats: { points: 420, wins: 2, top3: 4, tournaments: 9, fast_laps: 3 },
  achievement_level: { level: 7, points: 420, next_level_points: 500, progress: 60 },
  teams: [], awards: [], honours: [], tournaments: [], f1_bests: [], references: { items: [], stats: {} }, relationship: { status: "self" },
};
const ADMIN_DASHBOARD = {
  player_count: 42, team_count: 7, active_tournaments: 2, registration_open: 1, today_matches: 3, active_f1: 0, total_events: 11,
  open_disputes: 0, membership_applications: { pending: 0 }, tournament_registrations: { pending: 0 }, prize_pickups: { pending: 0, ready: 0 },
  mobile_push: { active_tokens: 12, ticket_errors: 0, receipt_errors: 0 }, client_logs: { open: 0, critical_open: 0, high_open: 0 },
  recent_audit_logs: [],
};
const SYSTEM_STATUS = {
  database: { ok: true }, smtp: { ok: true, provider: "resend" }, discord: { ok: false }, scheduler: { running: true, jobs: [] },
  mail_queue: { pending: 0, failed: 0 },
};

// Antworten, die ein Objekt sein müssen; alles Unbekannte bekommt eine leere Liste.
const OBJECTS = new Set(["/settings/public", "/settings/auth", "/home/about", "/users/me/notification-preferences", "/chats/unread", "/setup/status", "/me/platform-links"]);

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
    if (path === "/settings/auth") return route.fulfill(json({ password_login_enabled: true, google_login_enabled: false, registration_enabled: true }));
    if (path === "/seasonal/active") return route.fulfill(json({ now: NOW.toISOString(), enabled: false, preview: false, weather: null, seasons: [] }));
    if (path === "/home/state") return route.fulfill(json(HOME));
    if (path === "/tournaments") return route.fulfill(json({ items: TOURNAMENTS, total: TOURNAMENTS.length, games: [] }));
    if (path === "/tournaments/sommer-cup") return route.fulfill(json(TOURNAMENTS[0]));
    if (path === "/tournaments/t-sommer/registrations") return route.fulfill(json(REGISTRATIONS));
    if (path === "/users/public/testspieler") return route.fulfill(json(PROFILE));
    if (path === "/users/me/level") return route.fulfill(json({ level: 7, title: "Jäger", prestige: 0 }));
    if (path === "/users/me/profile-completeness") return route.fulfill(json({ score: 80, missing: [] }));
    if (path === "/achievements/evaluate") return route.fulfill(json({ newly_awarded: 0 }));
    if (path === "/achievements/me/ceremony") return route.fulfill(json({ seen_until: "2099-01-01T00:00:00Z", seen_codes: [] }));
    if (path.startsWith("/achievements/user/")) return route.fulfill(json({ groups: [], awards: [], hidden: [] }));
    if (path === "/friends") return route.fulfill(json({ incoming: [], friends: [], outgoing: [] }));
    if (path === "/admin/dashboard") return route.fulfill(json(ADMIN_DASHBOARD));
    if (path === "/admin/system-status") return route.fulfill(json(SYSTEM_STATUS));
    if (path === "/admin/growth-stats") return route.fulfill(json({ days: [] }));
    return route.fulfill(json(OBJECTS.has(path) ? {} : []));
  });
}

async function settle(page) {
  await expect(page.locator("#main-content")).toBeVisible();
  await expect(page.locator("[aria-busy='true']")).toHaveCount(0, { timeout: 15_000 }).catch(() => {});
  await page.evaluate(() => document.fonts.ready);
}

const PAGES = [
  { name: "start", path: "/", me: null },
  { name: "turnier", path: "/tournaments/sommer-cup", me: null },
  { name: "profil", path: "/u/testspieler", me: PLAYER },
  { name: "admin-start", path: "/admin", me: ADMIN },
];

test.describe("Bildvergleich der Hauptseiten", () => {
  test.skip(process.env.BILDVERGLEICH !== "1", "nur mit BILDVERGLEICH=1 (docs/entwicklung/bildvergleich.md)");

  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  });

  for (const entry of PAGES) {
    test(entry.name, async ({ page }) => {
      await mockApi(page, entry.me);
      await page.goto(entry.path);
      await settle(page);
      // Die Versionsnummer im Fuß unterscheidet sich zwischen main und einem älteren PR-Stand - abgedeckt.
      await expect(page).toHaveScreenshot(`${entry.name}.png`, { fullPage: true, mask: [page.getByTestId("footer-version")] });
    });
  }
});

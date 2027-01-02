// Erfundene Daten und nachgestellte API für die Platzhalter-Bilder (#1319). Der Bildvergleich
// (platzhalter.spec.js hier) und die normale Prüfung von Buchstaben, Farbe und Krone (e2e/platzhalter.spec.js) nutzen
// dieselben. Die Datei liegt in e2e/bildvergleich, weil der Workflow nur diesen Ordner auf main kopiert.
// Alle Namen und Daten sind erfunden.

const { expect } = require("@playwright/test");

const NOW = new Date("2026-06-17T10:00:00+00:00");
const WIDTHS = [390, 768, 1440, 2560];
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

// Ein Wort, zwei Wörter, zusammengeschrieben, Umlaut und Emoji - jede der sechs Farben kommt vor.
const PEOPLE = [
  { id: "u1", username: "neonfalke", display_name: "NeonFalke", level: 9, member: true },
  { id: "u2", username: "kiwi", display_name: "kiwi", level: 3, member: false },
  { id: "u3", username: "morgenrot", display_name: "Morgen Rot", level: 14, member: true },
  { id: "u4", username: "oelfan", display_name: "Ölfan", level: 1, member: false },
  { id: "u5", username: "loewenherz", display_name: "🦁 Löwenherz", level: 22, member: false },
  { id: "u6", username: "kartkoenigin", display_name: "KartKönigin", level: 6, member: true },
];
const PLAYERS = {
  total: PEOPLE.length,
  items: PEOPLE.map(({ id, username, display_name, level }) => ({
    id, username, display_name, avatar_url: null, achievements_count: level * 2, achievement_level: { level, prestige: 0 },
  })),
};
const MEMBERS = PEOPLE.filter((person) => person.member).map(({ username, display_name }) => ({ username, display_name }));

const TOURNAMENT = {
  id: "t1", slug: "sommer-cup", title: "Sommer-Cup", status: "live", format: "single_elim", platform: "PlayStation 5",
  game: { display_name: "EA SPORTS FC 26", short_name: "FC26" }, start_date: "2026-06-17T08:00:00+00:00", max_participants: 4,
  participant_count: 4, team_mode: "solo", visibility: "public", public_phase: { state: "live", label: "Läuft" },
};
// Drei Konten und ein Gast ohne Konto (Farbe aus dem Namen).
const REGISTRATIONS = [
  { id: "r1", display_name: "NeonFalke", status: "approved", user: { id: "u1", username: "neonfalke", display_name: "NeonFalke" } },
  { id: "r2", display_name: "kiwi", status: "approved", user: { id: "u2", username: "kiwi", display_name: "kiwi" } },
  { id: "r3", display_name: "Morgen Rot", status: "approved", user: { id: "u3", username: "morgenrot", display_name: "Morgen Rot" } },
  { id: "r4", display_name: "Gast Quokka", status: "approved" },
];
const filled = (slot, registration_id) => ({ slot, registration_id, status: "filled" });
const BRACKET = {
  tournament: TOURNAMENT,
  registrations: REGISTRATIONS,
  matches_v2: [
    { id: "m1", section: "WB", round: 1, order: 0, match_key: "WA1", status: "completed", slots: [filled(1, "r1"), filled(2, "r2")], results: [{ registration_id: "r1", rank: 1, score: 2 }, { registration_id: "r2", rank: 2, score: 0 }] },
    { id: "m2", section: "WB", round: 1, order: 1, match_key: "WA2", status: "scheduled", scheduled_at: "2026-06-17T12:30:00+00:00", slots: [filled(1, "r3"), filled(2, "r4")], results: [] },
    { id: "m3", section: "WB", round: 2, order: 0, match_key: "WF", status: "pending", slots: [filled(1, "r1"), { slot: 2, registration_id: null, status: "empty", source: { raw: "WA2" } }], results: [] },
  ],
};

async function mockApi(page, { bracket = BRACKET } = {}) {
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
    if (path === "/users/public-list") return route.fulfill(json(PLAYERS));
    if (path === "/membership/public") return route.fulfill(json(MEMBERS));
    if (path === "/achievements/crowns") return route.fulfill(json({ crowns: {} }));
    if (path === "/tournaments/sommer-cup") return route.fulfill(json(TOURNAMENT));
    if (/^\/tournaments\/t1\/bracket$/.test(path)) return route.fulfill(json(bracket));
    if (/^\/tournaments\/t1\/registrations$/.test(path)) return route.fulfill(json(REGISTRATIONS));
    if (path === "/setup/status" || path === "/home/about") return route.fulfill(json({}));
    return route.fulfill(json([]));
  });
}

async function settle(page, ready) {
  await expect(ready).toBeVisible();
  await expect(page.locator("[aria-busy='true']")).toHaveCount(0, { timeout: 15_000 }).catch(() => {});
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => document.fonts.ready);
}

module.exports = { NOW, WIDTHS, PEOPLE, REGISTRATIONS, BRACKET, mockApi, settle };

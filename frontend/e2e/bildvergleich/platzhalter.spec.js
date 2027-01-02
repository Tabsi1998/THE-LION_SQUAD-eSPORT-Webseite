const { test, expect } = require("@playwright/test");

// Bildvergleich der Platzhalter-Bilder (#1319): Spielerliste und Turnierbaum bei 390, 768, 1440 und 2560 px - dieselbe
// Person ohne Foto trägt an beiden Stellen dieselben zwei Buchstaben und dieselbe Farbe, Vereinsmitglieder in der
// Spielerliste die kleine Krone. Rahmen, Uhr und Ablauf wie in kartenarten.spec.js; läuft nur im Projekt „pc“, die
// Breiten setzt der Test selbst. Die Datei steht für sich - der Workflow kopiert nur e2e/bildvergleich auf main.
// Alle Namen und Daten sind erfunden. Anleitung: docs/entwicklung/bildvergleich.md.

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
    if (path === "/users/public-list") return route.fulfill(json(PLAYERS));
    if (path === "/membership/public") return route.fulfill(json(MEMBERS));
    if (path === "/achievements/crowns") return route.fulfill(json({ crowns: {} }));
    if (path === "/tournaments/sommer-cup") return route.fulfill(json(TOURNAMENT));
    if (/^\/tournaments\/t1\/bracket$/.test(path)) return route.fulfill(json(BRACKET));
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

test.describe("Bildvergleich der Platzhalter-Bilder", () => {
  test.skip(process.env.BILDVERGLEICH !== "1", "nur mit BILDVERGLEICH=1 (docs/entwicklung/bildvergleich.md)");

  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "pc", "die Breiten setzt der Test selbst - einmal reicht");
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  });

  for (const width of WIDTHS) {
    test(`Spielerliste bei ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      await mockApi(page);
      await page.goto("/players");
      await settle(page, page.getByTestId("player-card-kartkoenigin"));
      // Dieselben Buchstaben und Farben wie im Baum; die Krone nur bei Mitgliedern.
      await expect(page.getByTestId("player-avatar-neonfalke-initials")).toHaveText("NF");
      await expect(page.getByTestId("player-avatar-neonfalke-initials")).toHaveAttribute("data-tone", "tuerkis");
      await expect(page.getByTestId("player-avatar-neonfalke-crown")).toBeVisible();
      await expect(page.getByTestId("player-avatar-kiwi-crown")).toHaveCount(0);
      await expect(page).toHaveScreenshot(`platzhalter-spielerliste-${width}.png`, { fullPage: true, mask: [page.getByTestId("footer-version")] });
    });

    test(`Turnierbaum bei ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      await mockApi(page);
      await page.goto("/tournaments/sommer-cup/bracket");
      const first = page.getByTestId("bracket-match-v2-m1");
      await settle(page, first);
      await expect(first.getByTestId("bracket-initials-initials").first()).toHaveText("NF");
      await expect(first.getByTestId("bracket-initials-initials").first()).toHaveAttribute("data-tone", "tuerkis");
      await expect(page).toHaveScreenshot(`platzhalter-turnierbaum-${width}.png`, { fullPage: true, mask: [page.getByTestId("footer-version")] });
    });
  }
});

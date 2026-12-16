const { test, expect } = require("@playwright/test");
const BASELINE = require("./kasten-im-kasten.json");

// Kein Kasten im Kasten (#1310): höchstens eine Ebene Rahmen. Auf Startseite, Turnier, Dashboard, Mitgliederbereich,
// Event und Profil zählt der Test jedes Element mit Rahmen (alle vier Seiten sichtbar), das in einem Element mit Rahmen
// steckt. Die Zahl je Seite und Breite steht in kasten-im-kasten.json und darf nur sinken (Ratsche): mehr schlägt fehl,
// weniger auch - dann die Grundlinie im selben PR senken. Formularfelder und Knöpfe (tls-btn) zählen nicht, sie brauchen
// ihre Kante. Dazu: höchstens eine Bühne je Seite, und eine Fläche (tls-surface) hebt sich nicht wie eine Karte.
// KASTEN_ZAEHLEN=1 schreibt die Funde ins Protokoll, KASTEN_BILDER=<Ordner> legt Bilder ab.
// Die API ist nachgestellt, alle Namen sind erfunden.

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const NOW = new Date("2026-11-04T10:00:00+00:00");
const WIDTHS = [390, 1440];

const ME = { id: "u1", username: "neonfalke", display_name: "NeonFalke", role: "player", email: "neonfalke@example.invalid", is_club_member: true, areas: [] };
const TOURNAMENT = {
  id: "t1", slug: "herbst-cup", title: "Herbst-Cup", status: "registration_open", format: "single_elim", platform: "PlayStation 5",
  game: { display_name: "EA SPORTS FC 26", short_name: "FC26" }, start_date: "2026-11-14T10:00:00+01:00", max_participants: 16,
  participant_count: 4, registration_enabled: true, team_mode: "solo",
  public_phase: { state: "registration", label: "Anmeldung offen", target_at: "2026-11-13T18:00:00+01:00", countdown_kind: "registration_close" },
};
const REGISTRATIONS = ["KiwiKomet", "Sternenstaub Lena", "Morgenrot", "Quantenquokka"].map((name, index) => ({ id: `r${index + 1}`, display_name: name, status: "approved" }));
const EVENT = {
  id: "e1", slug: "herbst-lan", name: "Herbst-LAN", status: "upcoming", visibility: "public", event_type: "lan",
  start_date: "2026-11-14T09:00:00+01:00", end_date: "2026-11-14T22:00:00+01:00", location: "Vereinsheim", city: "Linz",
  description: "Ein Tag LAN mit Turnieren und Fast Laps.", public_phase: { state: "announced", label: "Angekündigt" },
  registrations: [], sponsors: [], albums: [], news: [], f1_challenges: [],
  tournaments: [{ id: "t1", slug: "herbst-cup", title: TOURNAMENT.title, status: "registration_open", start_date: TOURNAMENT.start_date }],
};
const HOME = {
  has_live: false,
  live: { events: [], tournaments: [], challenges: [] },
  today: { events: [], tournaments: [], challenges: [] },
  soon: { events: [EVENT], tournaments: [], challenges: [] },
  upcoming: { events: [], tournaments: [TOURNAMENT], challenges: [] },
  news: [
    { id: "n1", slug: "neue-season", title: "Die neue Season startet", excerpt: "Alles zur Anmeldung.", published_at: "2026-11-03T09:00:00+00:00", category: "verein" },
    { id: "n2", slug: "rueckblick", title: "Rückblick Sommer-LAN", excerpt: "Danke an alle.", published_at: "2026-10-20T18:00:00+00:00", category: "event" },
  ],
  featured_news: [], stats: {}, club_numbers: {},
};
const DASHBOARD = {
  me: {
    tournaments: [{ ...TOURNAMENT, my_registration: { status: "approved" } }], events: [EVENT], matches: [], staff_matches: [],
    actions: [{ id: "checkin-t1", type: "tournament_checkin", label: "Turnier Check-in offen", detail: TOURNAMENT.title, target_type: "tournament", target_id: "herbst-cup", priority: 10 }],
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

const PAGES = [
  { name: "Startseite", path: "/", ready: "hero-title", user: null },
  { name: "Turnier", path: "/tournaments/herbst-cup", ready: "tournament-title", user: null },
  { name: "Dashboard", path: "/dashboard", ready: "dashboard-timeline", user: ME },
  { name: "Mitgliederbereich", path: "/members/area", ready: null, user: ME },
  { name: "Event", path: "/events/herbst-lan", ready: null, user: null },
  { name: "Profil", path: "/u/neonfalke", ready: null, user: null },
];

async function mockServer(page, user) {
  await page.clock.install({ time: NOW });
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path === "/auth/me") return route.fulfill(user ? json(user) : json({ detail: "anonym" }, 401));
    if (path === "/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.example" }));
    if (path === "/seasonal/active") return route.fulfill(json({ now: NOW.toISOString(), enabled: false, preview: false, weather: null, seasons: [] }));
    if (path === "/home/state") return route.fulfill(json(HOME));
    if (path === "/tournaments/herbst-cup") return route.fulfill(json(TOURNAMENT));
    if (/^\/tournaments\/(t1|herbst-cup)\/registrations$/.test(path)) return route.fulfill(json(REGISTRATIONS));
    if (/^\/tournaments\/(t1|herbst-cup)\/bracket$/.test(path)) return route.fulfill(json({ matches: [], registrations: REGISTRATIONS }));
    if (path === "/events/herbst-lan") return route.fulfill(json(EVENT));
    if (path === "/mobile/dashboard") return route.fulfill(json(DASHBOARD));
    if (path === "/users/public/neonfalke") return route.fulfill(json(PROFILE));
    if (path === "/achievements/user/u1") return route.fulfill(json({ groups: [], awards: [], pinned: [], hidden: { total: 0, earned: 0 }, achievements_hidden: false }));
    if (path === "/prizes/me/open-count") return route.fulfill(json({ count: 0 }));
    if (path === "/users/me/profile-completeness") return route.fulfill(json({ score: 80, missing: [] }));
    if (path === "/users/me") return route.fulfill(json(user || {}));
    if (["/home/about", "/users/me/notification-preferences", "/chats/unread"].includes(path)) return route.fulfill(json({}));
    return route.fulfill(json([]));
  });
}

async function open(page, entry, width) {
  await page.setViewportSize({ width, height: 900 });
  await mockServer(page, entry.user);
  await page.goto(entry.path);
  if (entry.ready) await expect(page.getByTestId(entry.ready).first()).toBeVisible();
  else await expect(page.locator("main h1").first()).toBeVisible();
  await page.waitForLoadState("networkidle");
}

/** Elemente mit Rahmen (alle vier Seiten sichtbar) in einem Element mit Rahmen - mit einer kurzen Beschreibung je Fund. */
async function nestedFrames(page) {
  return page.evaluate(() => {
    const visibleColor = (value) => !/^(transparent|rgba\([^)]*,\s*0\))$/.test(value.trim());
    const framed = (node) => {
      if (node.matches("input, select, textarea, .tls-btn")) return false;
      if (node.getClientRects().length === 0) return false;
      const style = getComputedStyle(node);
      if (style.visibility === "hidden" || style.display === "none") return false;
      return ["Top", "Right", "Bottom", "Left"].every((side) => parseFloat(style[`border${side}Width`]) >= 1
        && !["none", "hidden"].includes(style[`border${side}Style`]) && visibleColor(style[`border${side}Color`]));
    };
    const describe = (node) => {
      const id = node.getAttribute("data-testid");
      const text = (node.textContent || "").trim().replace(/\s+/g, " ").slice(0, 30);
      return `${node.tagName.toLowerCase()}${id ? `[${id}]` : ""} „${text}“`;
    };
    const main = document.querySelector("main");
    if (!main) return [];
    const found = [];
    for (const node of main.querySelectorAll("*")) {
      if (!framed(node)) continue;
      for (let parent = node.parentElement; parent && parent !== main; parent = parent.parentElement) {
        if (framed(parent)) {
          found.push(`${describe(node)} in ${describe(parent)}`);
          break;
        }
      }
    }
    return found;
  });
}

test.describe("Kein Kasten im Kasten", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");
  test.use({ reducedMotion: "reduce" });

  for (const entry of PAGES) {
    for (const width of WIDTHS) {
      test(`${entry.name} bei ${width} px: Rahmen in Rahmen nur weniger, höchstens eine Bühne`, async ({ page }) => {
        await open(page, entry, width);
        const key = `${entry.name}@${width}`;
        const found = await nestedFrames(page);
        // Vorher/Nachher für Umbau-PRs: KASTEN_BILDER=<Ordner> legt je Seite und Breite ein Bild ab (Testdaten).
        if (process.env.KASTEN_BILDER) await page.screenshot({ path: `${process.env.KASTEN_BILDER}/${entry.name}-${width}.png`, fullPage: true });
        if (process.env.KASTEN_ZAEHLEN) console.log(`ZAHL ${key} ${found.length}\n${found.join("\n")}`);
        const allowed = BASELINE[key];
        expect(allowed, `Grundlinie für ${key} fehlt in kasten-im-kasten.json`).toBeDefined();
        expect(found.length, `Mehr Rahmen in Rahmen als erlaubt (${allowed}):\n${found.join("\n")}`).toBeLessThanOrEqual(allowed);
        expect(found.length, `Weniger Rahmen in Rahmen - Grundlinie ${key} in kasten-im-kasten.json auf ${found.length} senken`).toBe(allowed);
        const stages = await page.locator("main :is(.tls-surface--stage, .tls-card--stage):visible").count();
        expect(stages, "Höchstens eine Bühne je Seite").toBeLessThanOrEqual(1);
      });
    }
  }
});

test("eine Fläche hebt sich nicht, eine Karte schon", async ({ page, isMobile }) => {
  test.skip(Boolean(isMobile), "Anheben nur mit Maus");
  await open(page, PAGES[0], 1440);
  await page.evaluate(() => {
    const main = document.querySelector("main");
    main.insertAdjacentHTML("afterbegin", `
      <div style="display:flex;gap:24px;padding:24px">
        <div class="tls-surface" data-testid="probe-surface" data-season-anchor="card" style="width:240px;height:120px">Fläche</div>
        <a class="tls-card border border-white/10" data-testid="probe-card" href="#" style="width:240px;height:120px">Karte</a>
      </div>`);
  });
  const shift = (testId) => page.getByTestId(testId).evaluate((node) => new window.DOMMatrixReadOnly(getComputedStyle(node).transform).m42);
  await page.getByTestId("probe-surface").hover();
  await page.waitForTimeout(400);
  expect(await shift("probe-surface")).toBe(0);
  await page.getByTestId("probe-card").hover();
  await expect.poll(() => shift("probe-card")).toBe(-5);
});

const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder der öffentlichen Seite am Handy (#2733): „Heute im Einsatz“ auf der Startseite, der Saison-Deko-Schalter im
// Menü und die FAQ. Die API ist nachgestellt (Menü wie DEFAULT_NAV in backend/routes/phase_fg_routes.py), alle Namen sind
// erfunden.

const kids = (rows) => rows.map(([to, label, auth_only]) => ({ to, label, auth_only }));
const NAV = [
  { key: "home", to: "/", label: "Home", order: 0 },
  { key: "news", to: "/news", label: "News", order: 1 },
  { key: "events", to: "/events", label: "Events", order: 2 },
  { key: "calendar", to: "/kalender", label: "Kalender", order: 3 },
  { key: "club", to: "/about", label: "Verein", order: 4, children: kids([["/about", "Über uns"], ["/board", "Vorstand"], ["/members", "Vereinsmitglieder"], ["/membership/join", "Mitglied werden"]]) },
  { key: "esports", to: "/esports", label: "eSports", order: 5, children: kids([["/esports", "Übersicht"], ["/tournaments", "Turniere"], ["/fastlap", "Fast Lap"]]) },
  { key: "community", label: "Community", order: 6, children: kids([["/community", "Übersicht"], ["/messages", "Chats", true], ["/players", "Community-Spieler"], ["/teams", "Teams"]]) },
  { key: "contact", to: "/contact", label: "Kontakt", order: 7 },
  { key: "faq", to: "/faq", label: "FAQ", order: 8 },
];
const HOME = { has_live: false, live: {}, today: {}, soon: {}, upcoming: {}, stats: {}, featured_news: [], news: [] };
const SNOW = { key: "snow", label: "Schnee", phase: "schnee", intensity: "full", channels: ["web", "app"], texts: {}, starts_at: "2026-11-29T00:00:00+01:00",
  ends_at: "2027-01-06T23:59:59+01:00", forced: false, data: { night: false, snowcap_stage: 2 } };
const NOW = "2026-12-10T12:00:00+01:00";

// Zwei Saisons mit Termin heute: ein Rennen und ein Liga-Spieltag (Antwort von /reference-series/public/running).
const RUNNING = { items: [
  { today: true, club_count: 3, next: { code: "R5", time: "20:00" },
    lineage: { slug: "probe-langstrecke", title: "Probe Langstrecken-Meisterschaft der virtuellen Rennfahrer", kind: "racing", game_name: "Probe Racing" },
    series: { season_slug: "2026", title: "2026", season: "Liga 2" }, game: { name: "Probe Racing", short_name: "PRO" } },
  { today: true, club_count: 4, next: { code: "ST2", time: "19:30" },
    lineage: { slug: "probe-liga", title: "Probe Liga 4vs4", kind: "team_league", game_name: "Rocket League" },
    series: { season_slug: "herbst-2026", title: "Herbst 2026" }, game: { name: "Rocket League", short_name: "RL" } },
] };

async function oeffentlich(page) {
  const json = await grundServer(page);
  await page.route("**/api/nav", json({ items: NAV }));
  await page.route("**/api/settings/public", json({ club_name: "THE LION SQUAD", tagline: "eSports" }));
  await page.route("**/api/home/state", json(HOME));
  await page.route("**/api/streams/live", json([]));
  await page.route("**/api/seasonal/active", json({ now: NOW, enabled: false, preview: false, weather: null, seasons: [] }));
  return json;
}

test.describe("Doku-Bilder: Startseite, Menü und FAQ am Handy", () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.clock.setFixedTime(new Date(NOW));
    await page.setViewportSize({ width: 390, height: 844 });
  });

  test("Startseite: Streifen „Heute im Einsatz“", async ({ page }) => {
    const json = await oeffentlich(page);
    await page.route("**/api/reference-series/public/running", json(RUNNING));
    await page.goto("/");
    const strip = page.getByTestId("home-today");
    await expect(strip.getByTestId("home-today-item-probe-langstrecke-2026")).toContainText("Rennen R5 · 20:00 Uhr · 3 Vereinsfahrer");
    await expect(strip.getByTestId("home-today-item-probe-liga-herbst-2026")).toContainText("Spieltag ST2 · 19:30 Uhr · 4 Vereinsspieler");
    await dokuBild(page, "docs/assets/startseite/heute-im-einsatz-handy.png");
  });

  test("Menü: Saison-Deko-Schalter bei laufender Saison", async ({ page }) => {
    const json = await oeffentlich(page);
    // Hier soll die Deko laufen: Saison im Winter, Vorliebe „an“ (grundServer stellt sie sonst ab).
    await page.addInitScript(() => window.localStorage.setItem("tls-season-preference", "on"));
    await page.route("**/api/seasonal/active", json({ now: NOW, enabled: true, preview: false, weather: null, seasons: [SNOW] }));
    await page.goto("/");
    await page.getByTestId("nav-mobile-toggle").click();
    const menu = page.locator("#mobile-navigation");
    const deko = menu.getByTestId("menu-deco-switch");
    await expect(deko).toBeVisible();
    await expect(deko.getByTestId("menu-deco-on")).toHaveAttribute("aria-pressed", "true");
    // Die Schneeflocke im Kopf lädt mit der Saison nach - erst dann steht die Deko wirklich im Bild.
    await expect(page.getByTestId("snow-flake")).toBeVisible();
    await dokuBild(page, "docs/assets/jahreszeiten/deko-schalter-handy-menue.png");
  });

  test("FAQ: oberer Teil mit aufgeklappter Frage", async ({ page }) => {
    const json = await oeffentlich(page);
    await page.route("**/api/faq", json({ darf: { angemeldet: false, mitglied: false, turnierleitung: false }, fragen: [], anleitungen: [] }));
    await page.goto("/faq");
    await expect(page.getByTestId("faq-haeufig")).toBeVisible();
    const knopf = page.getByTestId("faq-frage-knopf-team-beitreten");
    await knopf.focus();
    await page.keyboard.press("Enter");
    await expect(knopf).toHaveAttribute("aria-expanded", "true");
    await page.evaluate(() => window.scrollTo(0, 0));
    await dokuBild(page, "docs/handbuch/bilder/faq-handy.png");
  });
});

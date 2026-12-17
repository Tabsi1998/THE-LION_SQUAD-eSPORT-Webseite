const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder der News (#2733): der angepinnte Aufmacher auf der News-Seite, die Anmelde-Karten im Beitrag am Handy und im
// Editor die Auswahl „Wo erscheint der Beitrag?“. Die API ist nachgestellt, die Uhr steht, alle Namen sind erfunden.

const NOW = "2026-11-10T10:00:00+01:00";
const EDITOR = { id: "u-red", username: "rita", display_name: "Rita Redaktion", role: "club_admin", areas: ["content"], mfa_enabled: true, auth_mfa_verified: true };
// Ein erfundenes Titelbild: Verlauf von Rot nach Gelb mit einem Ring.
const BANNER = `<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900"><defs><linearGradient id="g" x1="0" x2="1">
<stop offset="0" stop-color="#E02D2D"/><stop offset="1" stop-color="#FBBF24"/></linearGradient></defs><rect width="1600" height="900" fill="url(#g)"/>
<circle cx="800" cy="450" r="190" fill="none" stroke="#FFFFFF" stroke-width="18"/></svg>`;
const LEAD = {
  id: "n-cup", slug: "mario-kart-cup-november", title: "Anmeldung für den Mario Kart Cup im November ist geöffnet", category: "tournaments",
  excerpt: "16 Plätze, Start am 14. November im Vereinsheim. Meldet euch an, solange noch Plätze frei sind.",
  banner_url: "/api/static/doku-news-banner.svg", pinned: true, published: true, published_at: NOW, created_at: NOW, visibility: "public",
};
const OTHERS = [
  { id: "n-2", slug: "herbst-lan", title: "Herbst-LAN im Vereinsheim", category: "club", excerpt: "Drei Tage zocken.", published_at: NOW, created_at: NOW },
  { id: "n-3", slug: "rueckblick-sommer", title: "Rückblick Sommerturnier", category: "recap", excerpt: "So lief der Sommer.", published_at: NOW, created_at: NOW },
];
const POST = {
  ...LEAD, banner_url: "", pinned: false, content_embeds: [], mentioned_users: [],
  content: "Am 14. November fahren wir wieder im Vereinsheim. Gespielt wird im K.-o.-System, Controller sind vorhanden.\n\nAlles Weitere steht auf der Turnierseite.",
  linked_tournaments: [{ id: "t-1", slug: "mario-kart-cup-november", title: "Mario Kart Cup November",
    signup: { state: "open", start_date: "2026-11-14T15:00:00+01:00", max: 16, spots_left: 5, taken: 11 } }],
  linked_events: [{ id: "e-1", slug: "lan-party-dezember", name: "LAN-Party Dezember",
    signup: { state: "full", start_date: "2026-12-12T14:00:00+01:00", max: 40, spots_left: 0, taken: 40 } }],
};

test.describe("Doku-Bilder: News", () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.clock.setFixedTime(new Date(NOW));
  });

  test("News-Seite: angepinnter Beitrag als Aufmacher", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const json = await grundServer(page);
    await page.route("**/api/static/doku-news-banner.svg", (route) => route.fulfill({ status: 200, contentType: "image/svg+xml", body: BANNER }));
    await page.route("**/api/news-meta", json({ categories: [], visibilities: [], in_use: [] }));
    await page.route("**/api/news?**", json([LEAD, ...OTHERS]));
    await page.goto("/news");
    const lead = page.getByTestId(`news-lead-${LEAD.slug}`);
    await expect(lead).toContainText(LEAD.title);
    await expect(lead.getByLabel("Angepinnt")).toBeVisible();
    await expect(lead.locator("img")).toBeVisible();
    await expect.poll(() => lead.locator("img").evaluate((img) => img.complete && img.naturalWidth > 0)).toBe(true);
    await lead.scrollIntoViewIfNeeded();
    await dokuBild(lead, "docs/assets/news/news-aufmacher.png");
  });

  test("Beitrag am Handy: Anmelde-Karten für Turnier und Event", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    const json = await grundServer(page);
    await page.route("**/api/news?**", json([]));
    await page.route(`**/api/news/${POST.slug}`, json(POST));
    await page.goto(`/news/${POST.slug}`);
    const cards = page.getByTestId("news-signups");
    await expect(cards.getByTestId("news-signup-mario-kart-cup-november")).toContainText("Noch 5 von 16 Plätzen frei");
    await expect(cards.getByTestId("news-signup-lan-party-dezember")).toContainText("Alle 40 Plätze vergeben");
    await expect(cards.getByTestId("news-signup-lan-party-dezember")).toContainText("Ausgebucht");
    // Mitten ins Fenster - unten liegt die feste Leiste der Website.
    await cards.evaluate((node) => node.scrollIntoView({ block: "center" }));
    await dokuBild(cards, "docs/assets/news/news-anmeldekarte-handy.png");
  });

  test("Editor: Veröffentlichung mit „Nur App“ als Entwurf", async ({ page }) => {
    // Hoch genug, dass die feste Speichern-Leiste unten nicht über dem Abschnitt liegt.
    await page.setViewportSize({ width: 1440, height: 1600 });
    const json = await grundServer(page, EDITOR);
    await page.route("**/api/news-meta", json({ categories: [{ k: "club", l: "Verein" }], visibilities: [{ k: "public", l: "Öffentlich" }], in_use: [] }));
    await page.route("**/api/settings/newsletter/audience**", json({ kind: "news", visibility: "public", internal: false, recipients: 214, announcement: "" }));
    await page.route("**/api/admin/news**", json([]));
    await page.goto("/admin/news/new");
    const channels = page.getByTestId("news-channels");
    await channels.selectOption("app");
    await expect(page.getByText("Erscheint nur in der LionsAPP", { exact: false })).toBeVisible();
    await expect(page.getByTestId("news-publish-choice")).toContainText("Entwurf");
    const section = channels.locator("xpath=ancestor::section[1]");
    await expect(section).toContainText("Veröffentlichung");
    await section.evaluate((node) => node.scrollIntoView({ block: "start" }));
    await dokuBild(section, "docs/assets/news/news-kanal-editor.png");
  });
});

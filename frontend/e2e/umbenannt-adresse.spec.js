const { test, expect } = require("@playwright/test");

// Umbenannte Inhalte (#2709): Die alte Adresse leitet der Server weiter (301 auf /api/<art>/<neu>, #2608). Der Browser folgt
// still, die Seite tauscht danach die Adresszeile gegen die neue - Suche und Anker bleiben, geladen wird nicht öfter als
// unter der neuen Adresse, und „Zurück“ führt nicht wieder auf die alte Adresse. Die API ist nachgestellt; Namen sind erfunden.
//
// Nachgestellt wird die Antwort, wie sie nach der Weiterleitung ankommt (das Objekt mit dem neuen Slug): Playwright leitet
// den Folgeabruf einer nachgestellten 301 nicht noch einmal durch page.route, er ginge ans echte Backend.

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const EVENT = {
  id: "e-quarnbach", slug: "sommerabend-quarnbach", name: "Sommerabend Quarnbach", status: "scheduled", visibility: "public",
  event_type: "lan", start_date: "2030-04-10T09:00:00+00:00", end_date: "2030-04-10T18:00:00+00:00", location: "Gemeindesaal",
  city: "Quarnbach", has_registration: false, registrations: [], sponsors: [], albums: [], news: [], f1_challenges: [],
  partners: [], tournaments: [],
};

const NEWS = {
  id: "n-zetakorn", slug: "zetakorn-finale", title: "Zetakorn Finale", excerpt: "Kurz.", content: "Text zum Finale.",
  published: true, published_at: "2026-09-01T10:00:00+00:00", created_at: "2026-09-01T10:00:00+00:00", visibility: "public",
};

const EVENT_PATHS = ["/api/events/fruehjahrsabend-quarnbach", "/api/events/sommerabend-quarnbach"];
const NEWS_PATHS = ["/api/news/zetakorn-cup", "/api/news/zetakorn-finale"];

async function mockApi(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  const hits = [];
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    hits.push(path);
    // Alte und neue Adresse liefern dasselbe Objekt mit dem heutigen Slug - wie nach der Weiterleitung des Servers.
    if (EVENT_PATHS.includes(path)) return route.fulfill(json(EVENT));
    if (NEWS_PATHS.includes(path)) return route.fulfill(json(NEWS));
    if (path === "/api/news") return route.fulfill(json([]));
    if (/^\/api\/events\/[^/]+\/(friends|notices)$/.test(path)) return route.fulfill(json({ items: [], sharing: true, hint: false, friends: [] }));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/auth/me") return route.fulfill(json({ detail: "anonym" }, 401));
    return route.abort();
  });
  return hits;
}

const count = (hits, paths) => hits.filter((hit) => paths.includes(hit)).length;

/** So oft lädt die Seite das Objekt, wenn man gleich die heutige Adresse öffnet (eigener Tab, eigener Verlauf). */
async function baseline(context, url, heading, paths) {
  const page = await context.newPage();
  const hits = await mockApi(page);
  await page.goto(url);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  await page.waitForTimeout(400);
  const loads = count(hits, paths);
  await page.close();
  return loads;
}

test.describe("Umbenannt: Adresszeile zeigt die neue Adresse", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");

  test("Event bei 390 px: alte Adresse → neue, Suche und Anker bleiben, Zurück ohne Schleife", async ({ page, context }, testInfo) => {
    const expected = await baseline(context, "/events/sommerabend-quarnbach", "Sommerabend Quarnbach", EVENT_PATHS);
    await page.setViewportSize({ width: 390, height: 844 });
    const hits = await mockApi(page);
    await page.goto("/events/fruehjahrsabend-quarnbach?ref=newsletter#programm");

    await expect(page.getByRole("heading", { level: 1, name: "Sommerabend Quarnbach" })).toBeVisible();
    await expect(page).toHaveURL(/\/events\/sommerabend-quarnbach\?ref=newsletter#programm$/);
    // Der Tausch der Adresse lädt das Event nicht noch einmal - nicht öfter als unter der neuen Adresse.
    await page.waitForTimeout(400);
    expect(count(hits, EVENT_PATHS)).toBe(expected);
    await testInfo.attach("event-neue-adresse-390.png", { body: await page.screenshot({ fullPage: false }), contentType: "image/png" });

    // Zurück führt vor die Seite, nicht auf die alte Adresse; Vor wieder auf die neue.
    await page.goBack();
    await expect(page).not.toHaveURL(/fruehjahrsabend-quarnbach/);
    await page.goForward();
    await expect(page.getByRole("heading", { level: 1, name: "Sommerabend Quarnbach" })).toBeVisible();
    await expect(page).toHaveURL(/\/events\/sommerabend-quarnbach\?ref=newsletter#programm$/);
  });

  test("News bei 1440 px: alte Adresse → neue, nicht öfter geladen", async ({ page, context }) => {
    const expected = await baseline(context, "/news/zetakorn-finale", "Zetakorn Finale", NEWS_PATHS);
    await page.setViewportSize({ width: 1440, height: 900 });
    const hits = await mockApi(page);
    await page.goto("/news/zetakorn-cup");

    await expect(page.getByRole("heading", { level: 1, name: "Zetakorn Finale" })).toBeVisible();
    await expect(page).toHaveURL(/\/news\/zetakorn-finale$/);
    await page.waitForTimeout(400);
    expect(count(hits, NEWS_PATHS)).toBe(expected);

    // Neu laden unter der neuen Adresse: kein Sprung zurück auf die alte.
    await page.reload();
    await expect(page.getByRole("heading", { level: 1, name: "Zetakorn Finale" })).toBeVisible();
    await expect(page).toHaveURL(/\/news\/zetakorn-finale$/);
  });

  // Ein alter Slug darf später einem anderen Event gehören (#2708). Nach dem Neuladen lädt die Seite über die neue Adresse
  // - nicht über den alten Slug -, und das Token des Begleit-Links gilt weiter und geht nur an das eigene Event.
  test("Event bei 1440 px: Neuladen nach Wiedervergabe des alten Slugs, Begleit-Link gilt weiter", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const COMPANION = { ...EVENT, companion_access: true };
    const NEWCOMER = { ...EVENT, id: "e-newcomer", slug: "fruehjahrsabend-quarnbach", name: "Frühjahrsabend Neu" };
    let reused = false;
    const hits = await mockApi(page);
    await page.route("**/api/events/*", (route) => {
      const url = new URL(route.request().url());
      hits.push(`${url.pathname}${url.search}`);
      if (url.pathname === "/api/events/fruehjahrsabend-quarnbach") return route.fulfill(json(reused ? NEWCOMER : COMPANION));
      if (url.pathname === "/api/events/sommerabend-quarnbach") {
        return url.searchParams.get("access") === "TOKEN-QUARNBACH" ? route.fulfill(json(COMPANION)) : route.fulfill(json({ detail: "nicht sichtbar" }, 403));
      }
      return route.fallback();
    });

    await page.goto("/events/fruehjahrsabend-quarnbach?access=TOKEN-QUARNBACH");
    await expect(page.getByRole("heading", { level: 1, name: "Sommerabend Quarnbach" })).toBeVisible();
    await expect(page).toHaveURL(/\/events\/sommerabend-quarnbach$/);
    await page.waitForTimeout(400);

    reused = true;
    hits.length = 0;
    await page.reload();
    await expect(page.getByRole("heading", { level: 1, name: "Sommerabend Quarnbach" })).toBeVisible();
    await expect(page).toHaveURL(/\/events\/sommerabend-quarnbach$/);
    await page.waitForTimeout(400);
    expect(hits.filter((hit) => hit.startsWith("/api/events/fruehjahrsabend-quarnbach"))).toEqual([]);
    expect(hits).toContain("/api/events/sommerabend-quarnbach?access=TOKEN-QUARNBACH");
  });
});

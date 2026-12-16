const { test, expect } = require("@playwright/test");

// Neue Website-Version ohne Klick (#3024, QA TAB-681): `version.json` wechselt während der Sitzung (page.route). Die
// Seite zeigt dabei keine Meldung und lädt erst in einem sicheren Moment neu - beim nächsten Seitenwechsel oder nach
// einer Weile im Hintergrund. Ein Formular mit Eingaben lädt nicht neu. Ein fehlender Baustein (ChunkLoadError) lädt
// genau einmal neu, nicht im Kreis.
// Im Entwicklungsserver prüft die Seite `version.json` nur mit dem Schalter „tls_version_watch“
// (serviceWorkerRegistration.js); der fertige Build tut es immer.

const V1 = "a".repeat(20);
const V2 = "b".repeat(20);
const V3 = "c".repeat(20);

async function mockServer(page) {
  const site = { version: V1, versionReads: 0, loads: 0 };
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_version_watch", "true");
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
    // Hintergrund nachstellen: document.hidden folgt window.__tlsHidden.
    Object.defineProperty(document, "hidden", { configurable: true, get: () => Boolean(window.__tlsHidden) });
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => (window.__tlsHidden ? "hidden" : "visible") });
  });
  page.on("load", () => { site.loads += 1; });
  await page.route("**/version.json", (route) => {
    site.versionReads += 1;
    return route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: JSON.stringify({ version: site.version }) });
  });
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/auth/me") return json({ detail: "Nicht angemeldet" }, 401);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", tagline: "eSports" });
    if (path === "/nav") return json({ items: [{ key: "home", to: "/", label: "Start", order: 0 }] });
    if (path === "/seasonal/active") return json({ now: new Date().toISOString(), enabled: false, preview: false, weather: null, seasons: [] });
    if (path === "/notifications/unread-count") return json({ count: 0 });
    return json([]);
  });
  return site;
}

/** Öffnet die Seite, bis sie ihre Version kennt, und setzt einen Merker, den nur ein echtes Neuladen löscht. */
async function open(page, site, path) {
  await page.goto(path);
  await expect.poll(() => site.versionReads).toBeGreaterThan(0);
  await page.evaluate(() => { window.__tlsSameLife = true; });
}

/** Neue Version auf dem Server; das `online`-Ereignis lässt die Seite gleich nachsehen (sonst alle fünf Minuten). */
async function deploy(page, site, version) {
  site.version = version;
  const before = site.versionReads;
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect.poll(() => site.versionReads).toBeGreaterThan(before);
  // Der Abruf ist durch, die Seite hatte einen Takt zum Reagieren.
  await page.waitForTimeout(300);
}

const sameLife = (page) => page.evaluate(() => window.__tlsSameLife === true).catch(() => false);

async function goHidden(page, ms) {
  await page.evaluate(() => {
    window.__tlsHidden = true;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.clock.runFor(ms);
}

test.describe("Website-Version wechselt während der Sitzung (#3024)", () => {
  test("keine Meldung - neu geladen wird erst beim nächsten Seitenwechsel, und nur einmal", async ({ page }) => {
    const site = await mockServer(page);
    await open(page, site, "/faq");
    await deploy(page, site, V2);

    expect(await sameLife(page)).toBe(true);
    await expect(page.locator("[data-sonner-toast]")).toHaveCount(0);
    await expect(page.getByText(/neue Website-Version|Neu laden/i)).toHaveCount(0);

    await page.getByTestId("footer-privacy").click();
    await expect(page).toHaveURL(/\/privacy$/);
    await expect.poll(() => site.loads).toBe(2);
    expect(await sameLife(page)).toBe(false);

    // Die neu geladene Seite kennt die neue Version: kein zweites Neuladen.
    await page.waitForTimeout(1000);
    expect(site.loads).toBe(2);
    await expect(page.locator("[data-sonner-toast]")).toHaveCount(0);
  });

  test("eine saubere Seite lädt nach einer Weile im Hintergrund neu", async ({ page }) => {
    await page.clock.install();
    const site = await mockServer(page);
    await open(page, site, "/faq");
    await deploy(page, site, V2);
    expect(await sameLife(page)).toBe(true);

    await goHidden(page, 11_000);
    await expect.poll(() => site.loads).toBe(2);
  });

  test("ein offenes Formular mit Eingaben lädt nicht neu - auch nicht im Hintergrund", async ({ page }) => {
    await page.clock.install();
    const site = await mockServer(page);
    await open(page, site, "/contact");
    await page.getByTestId("contact-name").fill("Kiwi");
    await deploy(page, site, V2);
    expect(await sameLife(page)).toBe(true);

    // Fokus weg, Tab im Hintergrund: die Eingabe zählt weiter.
    await page.getByTestId("contact-name").blur();
    await goHidden(page, 11_000);
    await page.waitForTimeout(300);
    expect(await sameLife(page)).toBe(true);
    expect(site.loads).toBe(1);
    await page.evaluate(() => {
      window.__tlsHidden = false;
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await expect(page.getByTestId("contact-name")).toHaveValue("Kiwi");
    await expect(page.locator("[data-sonner-toast]")).toHaveCount(0);
  });

  test("wechselt die Version gleich nach dem Neuladen wieder, lädt die Seite nicht noch einmal", async ({ page }) => {
    const site = await mockServer(page);
    await open(page, site, "/faq");
    await deploy(page, site, V2);
    await page.getByTestId("footer-privacy").click();
    await expect.poll(() => site.loads).toBe(2);
    await expect.poll(() => site.versionReads).toBeGreaterThan(2);

    await page.evaluate(() => { window.__tlsSameLife = true; });
    await deploy(page, site, V3);
    await page.getByTestId("footer-imprint").click();
    await expect(page).toHaveURL(/\/imprint$/);
    await page.waitForTimeout(1000);
    expect(site.loads).toBe(2);
    expect(await sameLife(page)).toBe(true);
  });
});

test("ein fehlender Baustein (ChunkLoadError) lädt genau einmal neu - keine Schleife", async ({ page }) => {
  const site = await mockServer(page);
  let blocked = 0;
  // Der Baustein der Datenschutz-Seite ist nach dem „Deploy“ weg - auch nach dem Neuladen noch.
  await page.route(/\/src\/pages\/public\/LegalPages\.jsx/, (route) => {
    blocked += 1;
    return route.fulfill({ status: 404, contentType: "text/plain", body: "weg" });
  });
  await open(page, site, "/faq");

  await page.getByTestId("footer-privacy").click();
  await expect.poll(() => site.loads).toBe(2);
  await expect(page).toHaveURL(/\/privacy$/);

  // Nach dem einen Neuladen fehlt der Baustein noch immer: Die Seite bleibt stehen (Fehlerseite) statt im Kreis zu laden.
  await page.waitForTimeout(2000);
  expect(site.loads).toBe(2);
  expect(blocked).toBeGreaterThanOrEqual(2);
});

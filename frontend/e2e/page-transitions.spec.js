const { test, expect } = require("@playwright/test");

// Seitenwechsel (#1073): Wo der Browser es kann, blendet er die alte Seite in die neue über (View Transitions) - nur
// nach einem Klick auf einen Link der Seite. Die neue Seite steht oben, der Inhalt ist genau einmal da und danach voll
// sichtbar; Zurück läuft wie bisher ohne Übergang. Mit „Bewegung reduzieren“ gibt es keinen Übergang. Bilder in SHOT_DIR.

const SHOTS = process.env.SHOT_DIR || "";
const EMPTY = { events: [], tournaments: [], challenges: [] };
const HOME = { has_live: false, live: EMPTY, today: EMPTY, soon: EMPTY, upcoming: EMPTY, news: [], featured_news: [], stats: {}, club_numbers: {} };

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 86400000 }));
    // Jeden Übergang mitzählen, ohne ihn zu verändern.
    window.__transitions = 0;
    const original = window.Document.prototype.startViewTransition;
    if (typeof original === "function") {
      window.Document.prototype.startViewTransition = function counted(...args) {
        window.__transitions += 1;
        return original.apply(this, args);
      };
    }
  });
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ status: 401, body: "{}" }));
  await page.route("**/api/settings/public", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ club_name: "THE LION SQUAD", tagline: "eSports", domain: "lionsquad.at" }) }));
  await page.route("**/api/home/state", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(HOME) }));
}

const transitions = (page) => page.evaluate(() => window.__transitions);
const scrollY = (page) => page.evaluate(() => Math.round(window.scrollY));

async function settled(page) {
  // Der Übergang ist vorbei: keine Übergangs-Klasse mehr, genau ein Inhaltsbereich, voll sichtbar.
  await expect(page.locator("html")).not.toHaveClass(/\btls-vt\b/);
  await expect(page.locator("main#main-content")).toHaveCount(1);
  await expect.poll(() => page.locator("main#main-content").evaluate((node) => getComputedStyle(node).opacity)).toBe("1");
}

test.describe("Seitenwechsel mit der Übergangs-Funktion des Browsers", () => {
  test("drei Wechsel hin und zurück: Übergang nur nach Klicks, neue Seite oben, Inhalt einmal und sichtbar", async ({ page, browserName }) => {
    test.skip(browserName !== "chromium", "Die Übergangs-Funktion wird hier in Chromium geprüft");
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    await page.goto("/");
    await expect(page.getByTestId("footer-imprint")).toBeVisible();

    // 1: Start → Impressum, geklickt unten im Footer: die neue Seite steht oben.
    await page.getByTestId("footer-imprint").scrollIntoViewIfNeeded();
    expect(await scrollY(page)).toBeGreaterThan(200);
    await page.getByTestId("footer-imprint").click();
    await expect(page).toHaveURL(/\/imprint$/);
    await expect.poll(() => transitions(page)).toBe(1);
    await settled(page);
    expect(await scrollY(page)).toBe(0);
    // Der Browser blendet über - der Inhalt blendet nicht noch selbst ein.
    await expect(page.locator("main#main-content")).not.toHaveAttribute("data-route-fade", /.+/);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/seitenwechsel-impressum.png` });

    // 2: Impressum → Datenschutz.
    await page.getByTestId("footer-privacy").scrollIntoViewIfNeeded();
    await page.getByTestId("footer-privacy").click();
    await expect(page).toHaveURL(/\/privacy$/);
    await expect.poll(() => transitions(page)).toBe(2);
    await settled(page);
    expect(await scrollY(page)).toBe(0);

    // 3: Datenschutz → Start (Logo im Kopf).
    await page.locator("header a[href='/']").first().click();
    await expect(page).toHaveURL(/\/$/);
    await expect.poll(() => transitions(page)).toBe(3);
    await settled(page);

    // Zurück dreimal: wie bisher, ohne Übergang, jede Seite wieder voll da.
    for (const url of [/\/privacy$/, /\/imprint$/, /\/$/]) {
      await page.goBack();
      await expect(page).toHaveURL(url);
      await settled(page);
    }
    expect(await transitions(page)).toBe(3);
  });

  test("mit „Bewegung reduzieren“ kein Übergang, der Wechsel klappt trotzdem", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockServer(page);
    await page.goto("/");
    await page.getByTestId("footer-imprint").scrollIntoViewIfNeeded();
    await page.getByTestId("footer-imprint").click();
    await expect(page).toHaveURL(/\/imprint$/);
    await settled(page);
    expect(await transitions(page)).toBe(0);
  });

  // Flüssige Seitenübergänge (#1678): die angeklickte Karte wächst in den Turnierkopf. Während des Übergangs trägt
  // genau die Karte den Namen, danach niemand mehr; der Kopf springt nicht, die neue Seite steht oben.
  test("Karte → Turnierkopf: geteiltes Element, kein Springen des Layouts, neue Seite oben", async ({ page, browserName }) => {
    test.skip(browserName !== "chromium", "Die Übergangs-Funktion wird hier in Chromium geprüft");
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    const cup = { id: "t1", slug: "herbst-cup", title: "Herbst-Cup", status: "registration_open", format: "single_elim", platform: "Switch 2",
      start_date: "2099-11-21T10:00:00+01:00", max_participants: 16, participant_count: 9 };
    await page.route("**/api/tournaments?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ items: [cup], total: 1, games: [] }) }));
    await page.route("**/api/tournaments/herbst-cup", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(cup) }));
    await page.addInitScript(() => {
      // Beim Start des Übergangs festhalten, wer den Namen des geteilten Elements trägt.
      window.__morphs = [];
      const original = window.Document.prototype.startViewTransition;
      if (typeof original === "function") {
        window.Document.prototype.startViewTransition = function noted(...args) {
          window.__morphs.push([...document.querySelectorAll("[data-vt-morph]")].filter((node) => node.style.viewTransitionName).map((node) => node.getAttribute("data-vt-morph")));
          return original.apply(this, args);
        };
      }
    });
    await page.goto("/tournaments");
    const card = page.getByTestId("tournament-card-herbst-cup");
    await expect(card).toBeVisible();
    const headerBefore = await page.locator("header").first().boundingBox();
    await card.click();
    await expect(page).toHaveURL(/\/tournaments\/herbst-cup$/);
    await settled(page);
    expect(await page.evaluate(() => window.__morphs)).toEqual([["tournament-herbst-cup"]]);
    // Nach dem Übergang trägt niemand mehr den Namen.
    expect(await page.evaluate(() => [...document.querySelectorAll("[data-vt-morph]")].filter((node) => node.style.viewTransitionName).length)).toBe(0);
    expect(await scrollY(page)).toBe(0);
    const head = page.locator("[data-vt-morph='tournament-herbst-cup']");
    await expect(head).toBeVisible();
    const headerAfter = await page.locator("header").first().boundingBox();
    expect(headerAfter.y).toBe(headerBefore.y);
    // Kein Nachrutschen: der Turnierkopf steht nach dem Übergang still.
    const first = await head.boundingBox();
    await page.waitForTimeout(500);
    const later = await head.boundingBox();
    expect(Math.round(later.y)).toBe(Math.round(first.y));
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/seitenwechsel-turnierkopf.png` });

    // Hinauf zur Liste (Weg nach oben): läuft rückwärts, danach keine Klasse mehr.
    await page.evaluate(() => { window.__back = null; const original = window.Document.prototype.startViewTransition; window.Document.prototype.startViewTransition = function back(...args) { window.__back = document.documentElement.classList.contains("tls-vt-back"); return original.apply(this, args); }; });
    await page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("link", { name: "Turniere" }).click({ timeout: 5000 });
    await expect(page).toHaveURL(/\/tournaments$/);
    await settled(page);
    expect(await page.evaluate(() => window.__back)).toBe(true);
    await expect(page.locator("html")).not.toHaveClass(/tls-vt-back/);
  });
});

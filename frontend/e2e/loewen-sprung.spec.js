const { test, expect } = require("@playwright/test");

// Löwen-Sprung (#3018): das Mini-Spiel läuft eigenständig unter /spiel und eingebettet auf der 404-Seite. Geprüft wird
// echt im Browser: Start mit Leertaste und Tippen, Punkte steigen, Pause beim Tab-Wechsel, Ton aus, Bestwert bleibt,
// kein Querlauf am Handy. SHOT_DIR=… legt Bilder für die Abnahme ab. Die API ist nachgestellt.

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const SHOTS = process.env.SHOT_DIR || "";

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path === "/auth/me") return route.fulfill(json({ detail: "anonym" }, 401));
    if (path === "/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.example" }));
    return route.fulfill(json([]));
  });
}

test("eigenständige Seite: Leertaste bzw. Tippen startet, Tab-Wechsel pausiert", async ({ page, isMobile }) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/spiel/loewen-sprung.html");
  await expect(page.getByRole("heading", { name: "Löwen-Sprung" })).toBeVisible();
  const stage = page.getByRole("application");
  await expect(stage).toBeVisible();
  await expect(page.getByRole("button", { name: "Ton: aus" })).toHaveAttribute("aria-pressed", "false");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/loewen-sprung-start.png` });

  if (isMobile) await stage.tap();
  else await page.keyboard.press("Space");
  await expect(page.getByRole("button", { name: "Pause" })).toBeEnabled();
  await page.waitForTimeout(1200);
  const running = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(running, "kein Querlauf").toBeLessThanOrEqual(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/loewen-sprung-lauf.png` });

  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect(page.getByRole("button", { name: "Weiter" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("eine Runde endet, der Bestwert bleibt nach dem Neuladen", async ({ page }) => {
  await page.goto("/spiel/loewen-sprung.html");
  await page.getByRole("application").focus();
  await page.keyboard.press("Space");
  // Ohne weiteres Springen läuft der Löwe ins erste Hindernis.
  await expect(page.locator(".loewen-sprung__live")).toContainText("Punkte", { timeout: 15_000 });
  const best = await page.evaluate(() => Number(window.localStorage.getItem("loewen-sprung:bestwert")));
  expect(best).toBeGreaterThan(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/loewen-sprung-ende.png` });
  await page.reload();
  expect(await page.evaluate(() => Number(window.localStorage.getItem("loewen-sprung:bestwert")))).toBe(best);
});

test("404-Seite: Spiel im Rahmen, Startseite und Suche daneben", async ({ page }) => {
  await mockServer(page);
  await page.goto("/gibt-es-nicht");
  await expect(page.getByTestId("error-title-404")).toBeVisible();
  await expect(page.getByTestId("error-home-btn")).toHaveAttribute("href", "/");
  const frameElement = page.getByTestId("error-game-frame");
  await frameElement.scrollIntoViewIfNeeded();
  const game = page.frameLocator("[data-testid='error-game-frame']");
  await expect(game.getByRole("application")).toBeVisible();
  // Eingebettet ohne eigene Überschrift - die steht auf der Website.
  await expect(game.getByRole("heading", { name: "Löwen-Sprung" })).toBeHidden();
  const frameBox = await frameElement.boundingBox();
  const stageBox = await game.getByRole("application").boundingBox();
  expect(stageBox.width).toBeLessThanOrEqual(frameBox.width + 1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/loewen-sprung-404.png`, fullPage: true });

  await page.getByTestId("error-search-btn").click();
  await expect(page.getByTestId("global-search-input")).toBeVisible();
});

// Teil 2 (#3018): Angemeldet holt der Rundenstart im Rahmen ein Startzeichen; eine kurze Runde (unter 500) schickt nichts
// weiter, eine Runde ab 500 geht mit dem Startzeichen an den Server. Die Meldung aus dem Rahmen ist echt (postMessage).
test("404-Seite angemeldet: Rundenstart holt ein Startzeichen, erst ab 500 Punkten geht die Runde an den Server", async ({ page }) => {
  await mockServer(page);
  const calls = [];
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path === "/auth/me") return route.fulfill(json({ id: "u-sprung", username: "sprung", display_name: "Sprung", role: "player" }));
    if (path === "/spiel/loewen-sprung/start") {
      calls.push({ path });
      return route.fulfill(json({ token: "1.abc", threshold: 500 }));
    }
    if (path === "/spiel/loewen-sprung/ende") {
      calls.push({ path, body: route.request().postDataJSON() });
      return route.fulfill(json({ counted: true, threshold: 500, newly_awarded: 0 }));
    }
    return route.fallback();
  });
  await page.goto("/gibt-es-nicht");
  const frameElement = page.getByTestId("error-game-frame");
  await frameElement.scrollIntoViewIfNeeded();
  const game = page.frameLocator("[data-testid='error-game-frame']");
  await game.getByRole("application").click();
  await expect.poll(() => calls.filter((call) => call.path.endsWith("/start")).length).toBe(1);
  // Ohne Springen läuft der Löwe ins erste Hindernis - weit unter 500 Punkten.
  await expect(game.locator(".loewen-sprung__live")).toContainText("Punkte", { timeout: 15_000 });
  await page.waitForTimeout(300);
  expect(calls.filter((call) => call.path.endsWith("/ende"))).toEqual([]);

  // Nächste Runde, deren Ende 640 Punkte meldet.
  await game.getByRole("application").click();
  await expect.poll(() => calls.filter((call) => call.path.endsWith("/start")).length).toBe(2);
  const frame = page.frames().find((item) => item.url().includes("/spiel/loewen-sprung.html"));
  await frame.evaluate(() => window.parent.postMessage({ type: "loewen-sprung", event: "ende", score: 640, coins: 2, seconds: 45.5 }, window.location.origin));
  await expect.poll(() => calls.filter((call) => call.path.endsWith("/ende")).length).toBe(1);
  expect(calls.find((call) => call.path.endsWith("/ende")).body).toEqual({ token: "1.abc", score: 640, coins: 2, seconds: 45.5 });
});

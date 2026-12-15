const { test, expect } = require("@playwright/test");

// Oberfläche, Paket 3 (#1081, #1082): Der wichtige Knopf hat überall dieselbe Sprache - blau, beim Drüberfahren läuft
// ein Licht hindurch. „Mitglied werden“ zeigt eine Schritt-Anzeige: ohne Konto beginnt der Weg beim Konto. Mit
// „Bewegung reduzieren“ läuft kein Licht. Bilder in SHOT_DIR.

const SHOTS = process.env.SHOT_DIR || "";

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ status: 401, body: "{}" }));
  await page.route("**/api/settings/public", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ club_name: "THE LION SQUAD", tagline: "eSports", domain: "lionsquad.at" }) }));
}

test.describe("Oberfläche, Paket 3: Knöpfe und Schritt-Anzeige", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Hover gibt es nur mit Maus");

  test("der wichtige Knopf: eine Klasse, beim Drüberfahren läuft das Licht durch", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    await page.goto("/");
    const button = page.getByTestId("nav-register");
    await expect(button).toHaveClass(/tls-btn--primary/);
    await expect(button).not.toHaveClass(/(?:^|\s)bg-(?:brand|\[#23AAE1\])(?:\s|$)/);
    const look = () => button.evaluate((node) => ({ color: getComputedStyle(node).backgroundColor, position: getComputedStyle(node).backgroundPosition }));
    const rest = await look();
    expect(rest.color).toBe("rgb(35, 170, 225)");
    expect(rest.position).toBe("150% 0px");
    await button.hover();
    await expect.poll(async () => (await look()).position).toBe("-50% 0px");
    expect((await look()).color).toBe("rgb(33, 134, 178)");
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/knopf-hover-1440.png`, clip: { x: 1100, y: 0, width: 340, height: 80 } });
  });

  test("Mitglied werden: die Schritt-Anzeige beginnt ohne Konto beim Konto", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    await page.goto("/membership/join");
    const steps = page.getByTestId("join-steps");
    await expect(steps).toBeVisible();
    await expect(steps).toHaveAttribute("aria-label", "Schritt 1 von 4: Konto");
    const states = await steps.locator("li").evaluateAll((nodes) => nodes.map((node) => node.dataset.state));
    expect(states).toEqual(["current", "open", "open", "open"]);
    await expect(steps).toHaveText(/Konto.*Antrag.*Prüfung.*Mitglied/);
    // Die gefüllte Leiste ist die des aktuellen Schritts, die offenen sind leer.
    const positions = await steps.locator(".tls-steps__bar").evaluateAll((nodes) => nodes.map((node) => getComputedStyle(node).backgroundPosition));
    expect(positions[0]).toBe("0px 0px");
    expect(positions[1]).toBe("100% 0px");
    if (SHOTS) {
      const box = await steps.boundingBox();
      await page.screenshot({ path: `${SHOTS}/schritte-1440.png`, clip: { x: Math.max(0, box.x - 16), y: Math.max(0, box.y - 16), width: box.width + 32, height: box.height + 32 } });
    }
  });

  test("mit „Bewegung reduzieren“ läuft kein Licht durch den Knopf", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockServer(page);
    await page.goto("/");
    const button = page.getByTestId("nav-register");
    await button.hover();
    await page.waitForTimeout(300);
    expect(await button.evaluate((node) => getComputedStyle(node).backgroundPosition)).toBe("150% 0px");
    // Die Farbe wechselt weiter - das ist keine Bewegung.
    expect(await button.evaluate((node) => getComputedStyle(node).backgroundColor)).toBe("rgb(33, 134, 178)");
  });

  // LionsAPP-Download (#1084): der Store-Knopf steht mit Play-Link im Streifen „Dabei sein“; beim Drüberfahren läuft
  // das Blau von links ein und die Schrift wird dunkel. Ohne Link steht „bald bei Google Play“.
  test("Download-Knopf: mit Play-Link, beim Drüberfahren läuft das Blau ein", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    await page.route("**/api/settings/public", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
      club_name: "THE LION SQUAD", tagline: "eSports", domain: "lionsquad.at", play_store_url: "https://play.google.com/store/apps/details?id=at.lionsquad.app",
    }) }));
    await page.goto("/");
    const button = page.getByTestId("footer-play-button");
    await button.scrollIntoViewIfNeeded();
    await expect(button).toHaveAttribute("href", "https://play.google.com/store/apps/details?id=at.lionsquad.app");
    await expect(button).toHaveClass(/tls-store--b/);
    await expect(page.getByTestId("footer-play-badge")).toHaveCount(0);
    const look = () => button.evaluate((node) => ({
      fill: getComputedStyle(node, "::before").transform, color: getComputedStyle(node).color,
    }));
    expect((await look()).fill).toBe("matrix(0, 0, 0, 1, 0, 0)");
    if (SHOTS) await page.getByTestId("footer-cta").screenshot({ path: `${SHOTS}/store-streifen-1440.png` });
    await button.hover();
    await expect.poll(async () => (await look()).fill).toBe("matrix(1, 0, 0, 1, 0, 0)");
    await expect.poll(async () => (await look()).color).toBe("rgb(4, 20, 27)");
    if (SHOTS) await button.screenshot({ path: `${SHOTS}/store-knopf-hover.png` });
    const box = await button.boundingBox();
    const strip = await page.getByTestId("footer-cta").boundingBox();
    expect(box.y + box.height).toBeLessThanOrEqual(strip.y + strip.height + 1);
  });

  test("Download-Knopf: am Handy brechen Knopf und Badge sauber um, kein Querlauf", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockServer(page);
    await page.route("**/api/settings/public", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
      club_name: "THE LION SQUAD", tagline: "eSports", domain: "lionsquad.at", play_store_url: "https://play.google.com/store/apps/details?id=at.lionsquad.app",
    }) }));
    await page.goto("/");
    const strip = page.getByTestId("footer-cta");
    await strip.scrollIntoViewIfNeeded();
    await expect(page.getByTestId("footer-play-button")).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);
    if (SHOTS) await strip.screenshot({ path: `${SHOTS}/store-streifen-390.png` });
  });

  test("Download-Knöpfe: ohne Links „bald bei Google Play“ und die iPhone-Beta über TestFlight (#3080)", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    await page.goto("/");
    await expect(page.getByTestId("footer-play-soon")).toContainText("bald bei Google Play");
    await expect(page.getByTestId("footer-play-button")).toHaveCount(0);
    const apple = page.getByTestId("footer-appstore-button");
    await expect(apple).toHaveAttribute("href", /^https:\/\/testflight\.apple\.com\/join\//);
    await expect(apple).toContainText("iPhone-Beta über");
    await expect(apple).toContainText("TestFlight");
  });

  test("Download-Knöpfe: Google Play und App Store nebeneinander, gleiche Sprache; ohne App-Store-Link die TestFlight-Beta", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    let links = { play_store_url: "https://play.google.com/store/apps/details?id=at.lionsquad.app", app_store_url: "https://apps.apple.com/at/app/lionsapp/id123456789" };
    await page.route("**/api/settings/public", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ club_name: "THE LION SQUAD", tagline: "eSports", domain: "lionsquad.at", ...links }) }));
    await page.goto("/");
    const apple = page.getByTestId("footer-appstore-button");
    await apple.scrollIntoViewIfNeeded();
    await expect(apple).toHaveAttribute("href", links.app_store_url);
    await expect(apple).toHaveClass(/tls-store--b/);
    await expect(apple).toContainText("App Store");
    await expect(page.getByTestId("footer-play-button")).toBeVisible();
    await expect(page.locator("[data-testid$='-soon']")).toHaveCount(0);
    await apple.hover();
    await expect.poll(async () => apple.evaluate((node) => getComputedStyle(node).color)).toBe("rgb(4, 20, 27)");
    if (SHOTS) await page.getByTestId("footer-cta").screenshot({ path: `${SHOTS}/store-beide-1440.png` });

    links = { play_store_url: "https://play.google.com/store/apps/details?id=at.lionsquad.app" };
    await page.goto("/");
    await expect(page.getByTestId("footer-play-button")).toBeVisible();
    await expect(page.getByTestId("footer-appstore-button")).toContainText("TestFlight");
    await expect(page.locator("[data-testid$='-soon']")).toHaveCount(0);
  });
});

const { test, expect } = require("@playwright/test");

// Geführte Tour „Zeig mir wie“ (#2296) auf der echten Teams-Seite: Der Ring liegt um den Knopf „Team erstellen“, die Karte
// steht ganz im Fenster, nichts schiebt die Seite seitlich. Escape beendet, „schon gesehen“ bleibt nach dem Neuladen. Mit
// „Bewegung reduzieren“ gleitet nichts. Bei 390 und 1440 px, API nachgestellt, erfundene Daten.

const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const USER = { id: "u-1", username: "testperson", display_name: "Testperson", role: "player", areas: [] };

async function mockApi(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: 4102444800000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const url = new URL(route.request().url());
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (url.pathname === "/api/auth/me") return json(USER);
    if (url.pathname === "/api/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (url.pathname === "/api/teams") return json({ items: [], total: 0 });
    return json(/notifications|games$|nav$|site-banners|sponsors|partners|invites|chat|squads|my$|mine$/.test(url.pathname) ? [] : {});
  });
}

async function box(locator) {
  const value = await locator.boundingBox();
  expect(value).not.toBeNull();
  return value;
}

for (const [label, width, height] of WIDTHS) {
  test.describe(`${label} (${width} px)`, () => {
    test.use({ viewport: { width, height } });

    test("Tour hebt „Team erstellen“ hervor, lässt sich beenden und merkt sich „gesehen“", async ({ page }) => {
      await mockApi(page);
      await page.goto("/teams");
      const start = page.getByTestId("tour-start-team-erstellen");
      await expect(start).toBeVisible();
      await expect(start).toHaveAttribute("data-seen", "false");
      await start.click();

      const card = page.getByTestId("tour-card");
      await expect(card).toBeVisible();
      await expect(page.getByTestId("tour-count")).toContainText("1 von 2");
      await expect(page.getByRole("heading", { name: "Team erstellen öffnen" })).toBeVisible();

      // Der Ring umschließt den echten Knopf.
      const ring = page.getByTestId("tour-highlight");
      await expect(ring).toBeVisible();
      await expect.poll(async () => {
        const [r, b] = [await ring.boundingBox(), await page.getByTestId("team-create-open").boundingBox()];
        return Boolean(r && b && r.x <= b.x && r.y <= b.y && r.x + r.width >= b.x + b.width && r.y + r.height >= b.y + b.height);
      }).toBe(true);

      // Die Karte steht ganz im Fenster, die Seite scrollt nicht seitlich.
      const c = await box(card);
      expect(c.x).toBeGreaterThanOrEqual(0);
      expect(c.x + c.width).toBeLessThanOrEqual(width);
      expect(c.y + c.height).toBeLessThanOrEqual(height);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);

      // Schritt ohne Stelle auf der Seite (das Fenster kommt erst nach dem Klick): Karte ohne Ring.
      await page.getByTestId("tour-next").click();
      await expect(page.getByRole("heading", { name: "Name und Kürzel" })).toBeVisible();
      await expect(ring).toHaveCount(0);

      await page.keyboard.press("Escape");
      await expect(page.getByTestId("tour-overlay")).toHaveCount(0);
      await expect(start).toHaveAttribute("data-seen", "true");
      await expect(start).toBeFocused();

      await page.reload();
      await expect(page.getByTestId("tour-start-team-erstellen")).toHaveAttribute("data-seen", "true");
    });
  });
}

test.describe("Bewegung reduzieren", () => {
  test.use({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });

  test("der Ring gleitet nicht", async ({ page }) => {
    await mockApi(page);
    await page.goto("/teams");
    await page.getByTestId("tour-start-team-erstellen").click();
    const ring = page.getByTestId("tour-highlight");
    await expect(ring).toBeVisible();
    const seconds = await ring.evaluate((node) => getComputedStyle(node).transitionDuration.split(",").map((part) => parseFloat(part)));
    for (const value of seconds) expect(value).toBeLessThan(0.01);
  });
});

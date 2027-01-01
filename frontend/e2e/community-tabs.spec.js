const { test, expect } = require("@playwright/test");

// Community als Reiterleiste (#1270): am Handy führt „Community“ in der unteren Leiste zum ersten Reiter, die Leiste ist
// einzeilig zum Wischen und „Community“ bleibt markiert; am PC steht im Menü „Community“ keine „Übersicht“ mehr. Der Server
// ist nachgestellt, Namen sind ausgedacht.

const ME = { id: "u-neon", username: "neonfalke", display_name: "NeonFalke", role: "player", seasonal_decorations: "off" };
const LABELS = ["Chats", "Teams", "Spieler", "Jahreswertung", "Erfolge", "Server"];

async function mockServer(page, { user = ME } = {}) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (request.method() !== "GET") return json({ ok: true });
    if (path === "/auth/me") return user ? json(user) : json({ detail: "Nicht angemeldet" }, 401);
    if (path === "/chats") return json({ unread_total: 0, items: [] });
    if (path === "/chats/unread") return json({ unread_total: 0 });
    if (path === "/seasonal/active") return json({ now: "2026-10-07T12:00:00+02:00", enabled: false, preview: false, weather: null, seasons: [] });
    const objects = ["/settings/public", "/home/about", "/achievements/me", "/users/me/notification-preferences"];
    return json(objects.includes(path) ? {} : []);
  });
}

async function tabTops(page) {
  return page.getByTestId("community-tabs").getByRole("link").evaluateAll((links) => links.map((link) => Math.round(link.getBoundingClientRect().top)));
}

test.describe("Handy (390 px)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("Leiste → Community öffnet die Chats; Reiter einzeilig zum Wischen, Community bleibt markiert", async ({ page }) => {
    await mockServer(page);
    await page.goto("/dashboard");
    await page.getByTestId("bottom-nav-community").click();
    await expect(page).toHaveURL(/\/messages$/);
    const tabs = page.getByTestId("community-tabs");
    await expect(tabs.getByRole("link")).toHaveText(LABELS);
    await expect(page.getByTestId("community-tab-chats")).toHaveAttribute("aria-current", "page");
    // Eine Zeile, breiter als das Handy: seitlich wischen, die Seite selbst bleibt schmal.
    expect(new Set(await tabTops(page)).size).toBe(1);
    const bar = tabs.locator(".tls-swipe");
    expect(await bar.evaluate((node) => node.scrollWidth > node.clientWidth)).toBe(true);
    const box = await bar.boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.wheel(400, 0);
    await expect.poll(() => bar.evaluate((node) => node.scrollLeft)).toBeGreaterThan(0);
    await expect(page.getByTestId("community-tab-servers")).toBeInViewport();
    await page.getByTestId("community-tab-servers").click();
    await expect(page).toHaveURL(/\/servers$/);
    await expect(page.getByTestId("community-tab-servers")).toHaveAttribute("aria-current", "page");
    await expect(page.getByTestId("community-tab-servers")).toBeInViewport();
    await expect(page.getByTestId("bottom-nav-community")).toHaveAttribute("aria-current", "page");
    for (const [tab, url] of [["players", /\/players$/], ["achievements", /\/achievements$/], ["season", /\/seasons\/current$/], ["teams", /\/teams$/]]) {
      await page.getByTestId(`community-tab-${tab}`).click();
      await expect(page).toHaveURL(url);
      await expect(page.getByTestId(`community-tab-${tab}`)).toHaveAttribute("aria-current", "page");
      await expect(page.getByTestId("bottom-nav-community")).toHaveAttribute("aria-current", "page");
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
  });

  test("als Gast: Community öffnet die Teams, keine Chats", async ({ page }) => {
    await mockServer(page, { user: null });
    await page.goto("/");
    await page.getByTestId("bottom-nav-community").click();
    await expect(page).toHaveURL(/\/teams$/);
    await expect(page.getByTestId("community-tabs").getByRole("link")).toHaveText(LABELS.slice(1));
    await expect(page.getByTestId("bottom-nav-community")).toHaveAttribute("aria-current", "page");
  });
});

test.describe("PC (1440 px)", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("Menü Community ohne Übersicht, Reiterleiste oben auf der Seite", async ({ page }) => {
    await mockServer(page);
    await page.goto("/players");
    await page.getByTestId("nav-community").click();
    const dropdown = page.getByTestId("nav-community-dropdown");
    await expect(dropdown).toBeVisible();
    await expect(dropdown.getByRole("link")).toHaveText(["Chats", "Server", "Community-Spieler", "Teams", "Jahreswertung", "Erfolge"]);
    await expect(dropdown.locator('a[href="/community"]')).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("community-tabs").getByRole("link")).toHaveText(LABELS);
    await expect(page.getByTestId("community-tab-players")).toHaveAttribute("aria-current", "page");
    expect(new Set(await tabTops(page)).size).toBe(1);
    // Direkt unter dem Kopf.
    const gap = await page.evaluate(() => {
      const header = document.querySelector('[data-testid="site-header"]').getBoundingClientRect();
      return document.querySelector('[data-testid="community-tabs"]').getBoundingClientRect().top - header.bottom;
    });
    expect(gap).toBeGreaterThanOrEqual(-1);
    expect(gap).toBeLessThan(40);
  });
});

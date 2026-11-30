const { test, expect } = require("@playwright/test");

// Suche findet Seiten und Antworten (#1237): „Statuten“ zeigt bei 390 und 1440 px die Seite als ersten Treffer in der
// Gruppe „Seiten“, das Wort fett, Antworten zuletzt. Am PC öffnen Strg+K und / die Suche, nicht beim Tippen in einem
// Feld; Pfeiltasten und Enter öffnen einen Treffer. Der Server ist nachgestellt, alle Namen sind erfunden.

const HITS = [
  { kind: "page", title: "Vorstand & Statuten", url: "/board", subtitle: "Wer den Verein führt, Statuten als PDF" },
  // Absichtlich vor den News: die Website stellt Antworten trotzdem ans Ende.
  { kind: "faq", title: "Wo finde ich Statuten und Protokolle?", url: "/faq#frage-vereinsdokumente", subtitle: "Im Mitgliederbereich unter Vereinsdokumente." },
  { kind: "news", title: "Neue Statuten beschlossen", url: "/news/neue-statuten", subtitle: "Verein", date: "2026-10-12T10:00:00Z" },
];

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/**", (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/auth/me") return json({ detail: "Nicht angemeldet" }, 401);
    if (path === "/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.example" });
    if (path === "/home/state") return json({ has_live: false, live: {}, today: {}, soon: {}, upcoming: {}, stats: {}, featured_news: [], news: [] });
    if (path === "/search") return json({ q: url.searchParams.get("q"), items: /statut/i.test(url.searchParams.get("q") || "") ? HITS : [] });
    if (path === "/notifications/unread-count") return json({ count: 0 });
    return json([]);
  });
}

test.describe("Suche mit Seiten und Antworten (#1237)", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breiten werden hier selbst gesetzt");

  for (const width of [390, 1440]) {
    test(`„Statuten“ bei ${width} px: Seite zuerst, Wort fett, Antworten zuletzt`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await mockServer(page);
      await page.goto("/");
      await page.getByTestId("global-search-open").filter({ visible: true }).first().click();
      const input = page.getByRole("combobox", { name: "Suchbegriff" });
      await expect(input).toBeFocused();
      await input.fill("Statuten");
      const list = page.getByRole("listbox", { name: "Treffer" });
      await expect(list).toBeVisible();
      const groups = list.getByRole("group");
      await expect(groups.first()).toHaveAccessibleName("Seiten");
      const first = list.getByRole("option").first();
      await expect(first).toContainText("Vorstand & Statuten");
      await expect(first).toHaveAttribute("aria-selected", "true");
      await expect(first.locator("mark").first()).toHaveText("Statuten");
      expect(await first.locator("mark").first().evaluate((node) => Number(getComputedStyle(node).fontWeight))).toBeGreaterThanOrEqual(700);
      await expect(groups.last()).toHaveAccessibleName("Antworten");
      // Nichts ragt über den Rand.
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      const box = await first.boundingBox();
      expect(box.x + box.width).toBeLessThanOrEqual(width);
      // Die Tasten-Zeile gibt es nur am PC.
      await expect(page.getByTestId("global-search-keys")).toBeVisible({ visible: width >= 768 });
      await first.click();
      await expect(page).toHaveURL(/\/board$/);
    });
  }

  test("am PC: Strg+K und / öffnen die Suche, Pfeile und Enter öffnen einen Treffer", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    await page.goto("/");
    await expect(page.getByTestId("global-search-open").first()).toBeVisible();
    const dialog = page.getByRole("dialog", { name: "Website durchsuchen" });
    await page.keyboard.press("Control+k");
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await page.keyboard.press("/");
    await expect(dialog).toBeVisible();
    const input = page.getByRole("combobox", { name: "Suchbegriff" });
    await expect(input).toBeFocused();
    await expect(input).toHaveValue("");
    await page.keyboard.type("statuten");
    await expect(page.getByRole("option").first()).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("option").nth(1)).toHaveAttribute("aria-selected", "true");
    await expect(input).toHaveAttribute("aria-activedescendant", await page.getByRole("option").nth(1).getAttribute("id"));
    await page.keyboard.press("ArrowUp");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/board$/);
    await expect(dialog).toHaveCount(0);
  });

  test("am PC: in einem Eingabefeld bleiben / und Strg+K beim Feld", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockServer(page);
    await page.goto("/contact");
    const field = page.locator("input[type='text'], input:not([type]), textarea").filter({ visible: true }).first();
    await field.click();
    await page.keyboard.type("a/b");
    await page.keyboard.press("Control+k");
    await expect(field).toHaveValue("a/b");
    await expect(page.getByRole("dialog", { name: "Website durchsuchen" })).toHaveCount(0);
  });
});

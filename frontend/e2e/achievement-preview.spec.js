const { test, expect } = require("@playwright/test");

// Abzeichen-Kunst und Zeremonien (E8, #618): die Vorschauseite zeigt jedes Material, jede Bewegung
// und jeden Sonderablauf - je Material ein Screenshot (als Diagnose-Anhang) und eine Farbprobe, die
// belegt, dass die Materialien sich wirklich unterscheiden; eine Zeremonie lässt sich abspielen und
// per Escape schließen. Admin-Konto und API sind Attrappen im Browser.

const MATERIALS = ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond", "legendary", "hidden"];

async function mockAdminSession(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/auth/me", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({ id: "admin-1", email: "admin@example.test", display_name: "Admin", username: "admin", role: "superadmin", is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true }),
    });
  });
  await page.route("**/api/**", async (route) => {
    if (route.request().method() !== "GET") return route.fulfill({ status: 405, contentType: "application/json", body: "{}" });
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/api/auth/me")) return route.fallback();
    const list = path.includes("/notifications") || path.endsWith("/games") || path.includes("/achievements/groups") || path.includes("/achievements/tiers");
    return route.fulfill({ status: 200, contentType: "application/json", body: list ? "[]" : "{}" });
  });
}

async function averageColor(page, selector) {
  return page.evaluate((sel) => {
    const svg = document.querySelector(sel);
    const data = new window.XMLSerializer().serializeToString(svg);
    const url = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(data);
    return new Promise((resolve) => {
      const img = new window.Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = 96; canvas.height = 96;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, 96, 96);
        const px = ctx.getImageData(24, 24, 48, 48).data;
        let r = 0, g = 0, b = 0, n = 0;
        for (let i = 0; i < px.length; i += 4) { if (px[i + 3] > 0) { r += px[i]; g += px[i + 1]; b += px[i + 2]; n += 1; } }
        resolve(n ? [Math.round(r / n), Math.round(g / n), Math.round(b / n)] : null);
      };
      img.onerror = () => resolve(null);
      img.src = url;
    });
  }, selector);
}

test.describe("Abzeichen-Kunst", () => {
  test("jedes Material sieht anders aus und lässt sich als Zeremonie abspielen", async ({ page }, testInfo) => {
    await mockAdminSession(page);
    await page.goto("/admin/achievements/preview");
    await expect(page.getByTestId("achievement-preview-page")).toBeVisible();
    await expect(page.getByTestId("preview-count")).toContainText(/\d+ Motive/);
    const colors = {};
    for (const material of MATERIALS) {
      await page.getByTestId("preview-material").selectOption(material);
      const first = page.getByTestId("preview-gallery").locator("svg.tls-badge").first();
      await expect(first).toHaveAttribute("data-material", material);
      const shot = await page.getByTestId("preview-material-row").screenshot();
      await testInfo.attach(`badges-${material}.png`, { body: shot, contentType: "image/png" });
      const color = await averageColor(page, `[data-testid="preview-gallery"] svg.tls-badge`);
      if (color) colors[material] = color;
    }
    const distinct = new Set(Object.values(colors).map((c) => c.join(",")));
    expect(distinct.size).toBeGreaterThanOrEqual(Math.min(6, Object.keys(colors).length));

    await page.getByTestId("ceremony-material").selectOption("legendary");
    await page.getByTestId("ceremony-play").click();
    const overlay = page.getByTestId("achievement-unlock-overlay");
    await expect(overlay).toBeVisible();
    await expect(overlay).toHaveAttribute("data-material", "legendary");
    await expect(page.getByTestId("ceremony-legendary-banner")).toBeVisible();
    await testInfo.attach("ceremony-legendary.png", { body: await page.screenshot(), contentType: "image/png" });
    await page.keyboard.press("Escape");
    await expect(overlay).toBeHidden();
  });

  // Verleihung neu (#2740): Einschlag je Material, Sammel-Verleihung ab zwei mit „Einzeln ansehen“ und Zähler,
  // Überspringen, Legendär mit Bannern unter der Kopfzeile - am PC und am Handy ohne Abschneiden.
  test("Verleihung neu (#2740): Sammel-Verleihung, Einzeln ansehen, Überspringen, Legendär-Banner", async ({ page }, testInfo) => {
    await mockAdminSession(page);
    await page.goto("/admin/achievements/preview");
    await expect(page.getByTestId("achievement-preview-page")).toBeVisible();
    const overlay = page.getByTestId("achievement-unlock-overlay");

    await page.getByTestId("ceremony-material").selectOption("gold");
    await page.getByTestId("ceremony-play").click();
    await expect(overlay).toHaveAttribute("data-entrance", "impact");
    // Der Text steht sofort, auch wenn die Medaille noch fällt.
    await expect(page.getByTestId("ceremony-why")).toBeAttached();
    await expect(page.getByTestId("ceremony-continue")).toBeFocused();
    await page.waitForTimeout(1600);
    await expect(page.getByTestId("ceremony-why")).toBeVisible();
    await testInfo.attach("verleihung-gold.png", { body: await page.screenshot(), contentType: "image/png" });
    await page.getByTestId("achievement-unlock-close").click();
    await expect(overlay).toBeHidden();

    await page.getByTestId("ceremony-sequence").selectOption("stack");
    await page.getByTestId("ceremony-count").selectOption("3");
    await page.getByTestId("ceremony-play").click();
    await expect(overlay).toHaveAttribute("data-mode", "overview");
    await expect(page.getByTestId("ceremony-grid").locator("li")).toHaveCount(3);
    await page.waitForTimeout(900);
    await testInfo.attach("verleihung-sammel-3.png", { body: await page.screenshot(), contentType: "image/png" });
    await page.getByTestId("ceremony-one-by-one").click();
    await expect(page.getByTestId("ceremony-counter")).toHaveText("1 von 3");
    await expect(page.getByTestId("achievement-unlock-close")).toHaveText("Alle überspringen");
    await page.getByTestId("ceremony-continue").click();
    await expect(page.getByTestId("ceremony-counter")).toHaveText("2 von 3");
    await page.getByTestId("achievement-unlock-close").click();
    await expect(overlay).toBeHidden();

    await page.getByTestId("ceremony-sequence").selectOption("single");
    await page.getByTestId("ceremony-material").selectOption("legendary");
    await page.getByTestId("ceremony-play").click();
    await expect(overlay).toHaveAttribute("data-entrance", "banners");
    await page.waitForTimeout(1800);   // Stangen da, Tücher abgerollt, Wappen eingeblendet
    const top = await page.getByTestId("ceremony-topbar").boundingBox();
    for (const side of ["l", "r"]) {
      const banner = await page.getByTestId(`ceremony-banner-${side}`).boundingBox();
      expect(banner.y).toBeGreaterThanOrEqual(top.y + top.height);
    }
    await expect(page.getByTestId("ceremony-crest").first()).toBeVisible();
    await testInfo.attach("verleihung-legendaer.png", { body: await page.screenshot(), contentType: "image/png" });
    await page.keyboard.press("Escape");
    await expect(overlay).toBeHidden();
  });

  test("Verleihung neu (#2740): am Handy (390 px) schneidet nichts ab - auch nicht neun Erfolge", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockAdminSession(page);
    await page.goto("/admin/achievements/preview");
    await expect(page.getByTestId("achievement-preview-page")).toBeVisible();
    const overlay = page.getByTestId("achievement-unlock-overlay");
    const noSideways = () => page.evaluate(() => {
      const card = document.querySelector(".tls-ceremony__card");
      return card.scrollWidth <= card.clientWidth + 1;
    });
    await page.getByTestId("ceremony-material").selectOption("legendary");
    await page.getByTestId("ceremony-play").click();
    await page.waitForTimeout(1800);
    for (const id of ["ceremony-sub", "ceremony-heading", "ceremony-why", "ceremony-points", "ceremony-continue"]) {
      const box = await page.getByTestId(id).boundingBox();
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(390);
    }
    expect(await noSideways()).toBe(true);
    await testInfo.attach("verleihung-legendaer-390.png", { body: await page.screenshot(), contentType: "image/png" });
    await page.keyboard.press("Escape");
    await expect(overlay).toBeHidden();

    await page.getByTestId("ceremony-sequence").selectOption("stack");
    await page.getByTestId("ceremony-count").selectOption("9");
    await page.getByTestId("ceremony-play").click();
    await expect(page.getByTestId("ceremony-grid").locator("li")).toHaveCount(9);
    expect(await noSideways()).toBe(true);
    // Die Aktionsleiste klebt unten: „Einzeln ansehen“ und „Fertig“ ohne Scrollen sichtbar und nicht verdeckt.
    await page.waitForTimeout(900);
    const onTop = async (id) => {
      await expect(page.getByTestId(id)).toBeInViewport({ ratio: 1 });
      const box = await page.getByTestId(id).boundingBox();
      return page.evaluate(([x, y]) => document.elementFromPoint(x, y)?.closest("[data-testid]")?.getAttribute("data-testid"), [box.x + box.width / 2, box.y + box.height / 2]);
    };
    for (const id of ["ceremony-one-by-one", "ceremony-continue"]) expect(await onTop(id)).toBe(id);
    // Die letzte Karte erreicht man durch Scrollen der Bühne - die Leiste bleibt dabei stehen.
    await page.getByTestId("ceremony-grid").locator("li").last().scrollIntoViewIfNeeded();
    await expect(page.getByTestId("ceremony-grid").locator("li").last()).toBeInViewport();
    expect(await onTop("ceremony-continue")).toBe("ceremony-continue");
    await testInfo.attach("verleihung-sammel-9-390.png", { body: await page.screenshot(), contentType: "image/png" });
  });

  test("Neuberechnung (#2340): eine Sammel-Zeremonie mit allen Abzeichen - am PC, auf dem Handy und reduziert", async ({ page }, testInfo) => {
    await mockAdminSession(page);
    await page.goto("/admin/achievements/preview");
    await expect(page.getByTestId("achievement-preview-page")).toBeVisible();
    await page.getByTestId("ceremony-sequence").selectOption("recount");
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: width > 800 ? 900 : 844 });
      await page.getByTestId("ceremony-play").click();
      const overlay = page.getByTestId("achievement-unlock-overlay");
      await expect(overlay).toHaveAttribute("data-sequence", "recount");
      await expect(page.getByTestId("ceremony-heading")).toHaveText("Du hast 9 Erfolge nachträglich bekommen");
      await expect(overlay.getByTestId("ceremony-recount-grid").locator("svg.tls-badge")).toHaveCount(9);
      await expect(page.getByTestId("ceremony-recount-count")).toHaveText("9");
      await page.waitForTimeout(1800);   // gestaffelt gelandet, Glanz durch, das oberste Abzeichen gehoben
      // Das Raster bleibt in der Karte - auch auf dem Handy.
      const card = await overlay.locator(".tls-ceremony__card").boundingBox();
      const grid = await overlay.getByTestId("ceremony-recount-grid").boundingBox();
      expect(grid.x).toBeGreaterThanOrEqual(card.x);
      expect(grid.x + grid.width).toBeLessThanOrEqual(card.x + card.width + 1);
      const shot = await page.screenshot({ path: testInfo.outputPath(`zeremonie-neuberechnung-${width}.png`) });
      await testInfo.attach(`zeremonie-neuberechnung-${width}.png`, { body: shot, contentType: "image/png" });
      await page.keyboard.press("Escape");
      await expect(overlay).toBeHidden();
    }
    await page.getByTestId("ceremony-reduced").click();
    await page.getByTestId("ceremony-play").click();
    const calm = page.getByTestId("achievement-unlock-overlay");
    await expect(calm).toHaveAttribute("data-reduced", "true");
    await expect(page.getByTestId("ceremony-recount-count")).toHaveText("9");
    await expect(page.getByTestId("ceremony-recount-sheen")).toHaveCount(0);
    await expect(page.getByTestId("ceremony-particles")).toHaveCount(0);
  });
});

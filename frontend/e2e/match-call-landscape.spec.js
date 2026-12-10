const { test, expect } = require("@playwright/test");

// Aufruf-Karte „Du bist dran“ (#1164) im Querformat am Handy: Bei 740×360 ist die Karte höher als das Bild. Station und
// beide Knöpfe müssen trotzdem erreichbar sein - die Fläche scrollt, nichts wird oben abgeschnitten. Erfundene Daten, der
// Server ist eine Attrappe; der Aufruf kommt über dasselbe Ereignis wie aus der Glocke.

const USER = { id: "u-anna", email: "anna@example.test", display_name: "Anna", username: "anna", role: "user", ceremony_sound: false };

test.use({ viewport: { width: 740, height: 360 }, isMobile: true, hasTouch: true });

test("Querformat 740×360: Station oben sichtbar, Knöpfe per Scrollen erreichbar", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/api/auth/me") return json(USER);
    if (request.method() !== "GET") return json({}, 405);
    const list = path.includes("/notifications") || path.endsWith("/games") || path.includes("stream");
    return json(list ? [] : {});
  });
  await page.goto("/");
  await expect(page.locator("body")).toBeVisible();

  const now = Date.now();
  // Erst senden, wenn der Hörer der Karte steht (PublicLayout) - bis dahin wiederholen.
  await expect(async () => {
    await page.evaluate(({ calledAt, dueAt }) => {
      window.dispatchEvent(new CustomEvent("tls-match-call", { detail: { close: [], show: {
        id: "n1", matchId: "m1", station: "PC 3", url: "/matches/m1", calledAt, dueAt, withdrawn: false,
        body: "Weberei Lions Cup: Anna gegen Ben – bitte bis 13:02 an PC 3 antreten.",
      } } }));
    }, { calledAt: now, dueAt: now + 2 * 60 * 1000 });
    await expect(page.getByTestId("match-call-alert")).toBeVisible({ timeout: 1000 });
  }).toPass({ timeout: 15_000 });

  const station = page.getByTestId("match-call-alert-station");
  const box = await station.boundingBox();
  expect(box.y).toBeGreaterThanOrEqual(0);
  // „PC 3“ steht in einer Zeile.
  expect(await page.getByText("PC 3", { exact: true }).evaluate((node) => node.getClientRects().length)).toBe(1);

  const overlay = page.getByTestId("match-call-alert");
  expect(await overlay.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);

  for (const id of ["match-call-alert-open", "match-call-alert-close"]) {
    const button = page.getByTestId(id);
    await button.scrollIntoViewIfNeeded();
    await expect(button).toBeInViewport();
  }
  await page.getByTestId("match-call-alert-close").click();
  await expect(overlay).toHaveCount(0);
});

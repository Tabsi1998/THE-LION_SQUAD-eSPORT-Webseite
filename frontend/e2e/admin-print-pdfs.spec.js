const { test, expect } = require("@playwright/test");

/**
 * Druck-PDFs am Event (#2781, Teil 2) bei drei Breiten: Druck-Einstellungen mit Platzhaltern aus dem Event, eigene
 * Sponsoren-Auswahl speichern, Vorschau als Bild mit Blättern und Link zur Bildschirm-PDF. Nichts darf seitlich
 * überstehen. Mit SHOT_DIR legt der Lauf Bildschirmfotos dort ab (nicht im Repo).
 */

const WIDTHS = [
  ["pc", 1440, 900],
  ["tablet", 768, 1024],
  ["handy", 390, 844],
];

test.use({ timezoneId: "Europe/Vienna" });

const json = (body) => ({ contentType: "application/json", body: JSON.stringify(body) });
// Ein graues PNG (1 × 1) als Vorschau - das echte Bild rastert der Server.
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNoAAAAggCBd81ytgAAAABJRU5ErkJggg==", "base64");

const EVENT = {
  id: "ev-next", name: "Winter-LAN 2099", slug: "winter-lan", status: "scheduled", event_type: "lan_party", visibility: "public",
  start_date: "2099-12-18T10:00:00+01:00", end_date: "2099-12-19T18:00:00+01:00", location: "Gemeindesaal Telfs",
};

const SETTINGS = {
  settings: { photo_url: null, focus_x: null, focus_y: null, title: null, kicker: null, message: null, cta: null, sponsor_mode: "event", sponsor_ids: [] },
  defaults: { title: "Winter-LAN 2099", kicker: "Mario Kart 8 Deluxe", message: "Zwei Tage zocken im Gemeindesaal.", cta: "Jetzt anmelden", sponsors: ["Pixelbäckerei"] },
  sponsors: [{ id: "s1", name: "Pixelbäckerei" }, { id: "s2", name: "Ein Sponsor mit einem wirklich sehr langen Namen GmbH & Co KG" }],
};

async function mockAdmin(page, saved) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/auth/me", (route) => route.fulfill(json({
    id: "admin-1", email: "admin@example.test", display_name: "Admin", username: "admin",
    role: "tournament_admin", is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true,
  })));
  await page.route("**/api/settings/public", (route) => route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" })));
  await page.route("**/api/games", (route) => route.fulfill(json([])));
  await page.route("**/api/partners**", (route) => route.fulfill(json([])));
  await page.route("**/api/access-links**", (route) => route.fulfill(json([])));
  await page.route("**/api/feedback/**", (route) => route.fulfill(json({ count: 0, items: [] })));
  await page.route("**/api/events**", (route) => route.fulfill(json([EVENT])));
  await page.route("**/api/events/meta", (route) => route.fulfill(json({
    types: [{ k: "lan_party", l: "LAN-Party" }], statuses: [{ k: "scheduled", l: "Angekündigt" }],
    visibilities: [{ k: "public", l: "Öffentlich", short: "Alle" }],
  })));
  await page.route("**/api/admin/events/ev-next", (route) => route.fulfill(json(EVENT)));
  await page.route("**/api/events/ev-next/program", (route) => route.fulfill(json({
    event: { id: "ev-next", name: EVENT.name }, tournaments: [], fastlaps: [], candidates: { tournaments: [], fastlaps: [] },
    defaults: { tournament: {}, fastlap: {} }, sponsors: { items: [], own_choice: false },
  })));
  await page.route("**/api/exports/events/ev-next/print/**", async (route) => {
    const request = route.request();
    if (request.url().includes(".png")) return route.fulfill({ contentType: "image/png", body: PNG });
    if (request.method() === "PUT") {
      const body = request.postDataJSON();
      saved.push(body);
      return route.fulfill(json({ ...SETTINGS, settings: body }));
    }
    return route.fulfill(json(SETTINGS));
  });
}

async function noHorizontalOverflow(page) {
  const overflow = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(2);
}

async function shot(target, name) {
  const dir = process.env.SHOT_DIR;
  if (dir) await target.screenshot({ path: `${dir}/${name}.png` });
}

for (const [width, w, h] of WIDTHS) {
  test(`Druck-PDFs am Event: Einstellungen, Vorschau, Bildschirm-PDF (${width})`, async ({ page }) => {
    const saved = [];
    await page.setViewportSize({ width: w, height: h });
    await mockAdmin(page, saved);
    await page.goto("/admin/events/ev-next");
    const section = page.getByTestId("event-section-print");
    await section.locator("summary").click();

    const title = page.getByTestId("event-print-settings-title");
    await expect(title).toHaveAttribute("placeholder", "Winter-LAN 2099");
    await expect(page.getByTestId("event-print-settings-event-sponsors")).toHaveText("Vom Event: Pixelbäckerei");
    await title.fill("Winter-LAN – der Flyer");
    await page.getByTestId("event-print-settings-sponsor-mode").selectOption("custom");
    await page.getByTestId("event-print-settings-sponsor-s2").check();
    await noHorizontalOverflow(page);
    await shot(section, `druck-einstellungen-${width}`);
    await page.getByTestId("event-print-settings-save").click();
    await expect.poll(() => saved.length).toBe(1);
    expect(saved[0]).toMatchObject({ title: "Winter-LAN – der Flyer", sponsor_mode: "custom", sponsor_ids: ["s2"] });

    await page.getByTestId("event-print-preview-select").selectOption("flyer-a6");
    const image = page.getByTestId("event-print-preview-image");
    await expect(image).toHaveAttribute("src", /flyer\.png\?format=a6&page=1&v=1$/);
    await page.getByTestId("event-print-preview-next").click();
    await expect(page.getByTestId("event-print-preview-page")).toHaveText("Seite 2 von 2 · Rückseite");
    await expect(page.getByTestId("event-print-screen")).toHaveAttribute("href", /flyer\.pdf\?format=a6&screen=true$/);
    await noHorizontalOverflow(page);
    await shot(page.getByTestId("event-print-preview"), `druck-vorschau-${width}`);
  });
}

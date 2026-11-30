const { test, expect } = require("@playwright/test");
const fs = require("node:fs");
const path = require("node:path");

// Crossplay (#2679): mehrere Plattformen kurz („PC · PS5 · Xbox Series“) mit dem ruhigen Schild „Crossplay“ auf
// Turnierliste, Turnierseite, Fast-Lap-Liste und -Seite; Chips in der Fast-Lap-Maske. Bei 390 und 1440 px läuft nichts
// seitlich hinaus. Mit CROSSPLAY_SHOTS=<Ordner> legen die Tests Bildschirmfotos ab. Erfundene Turniere und Challenges.

const SHOTS = process.env.CROSSPLAY_SHOTS || "";
const WIDTHS = [390, 1440];
const PLATFORMS = ["PC", "PlayStation 5", "Xbox Series"];
const TEXT = "PC · PlayStation 5 · Xbox Series";

const TOURNAMENTS = [
  { id: "t1", slug: "crossplay-cup", title: "Crossplay Cup", status: "registration_open", format: "single_elim", game: { short_name: "RL" },
    platform: TEXT, platforms: PLATFORMS, start_date: "2026-12-12T18:00:00+01:00", max_participants: 32, participant_count: 12, registration_enabled: true },
  { id: "t2", slug: "kart-abend", title: "Kart-Abend", status: "registration_open", format: "single_elim", game: { short_name: "MK8DX" },
    platform: "Switch 2", platforms: ["Switch 2"], start_date: "2026-12-13T18:00:00+01:00", max_participants: 16, participant_count: 3, registration_enabled: true },
];
const CHALLENGES = [
  { id: "c1", slug: "crossplay-lap", title: "Crossplay Fast Lap", status: "registration_open", visibility: "public", platform: TEXT, platforms: PLATFORMS,
    track_count: 2, participant_count: 7, public_phase: { state: "upcoming" }, vehicle: "Formel-Wagen", weather: "Trocken", tracks: [] },
  { id: "c2", slug: "einzel-lap", title: "Einzel Fast Lap", status: "registration_open", visibility: "public", platform: "PlayStation 5", platforms: ["PlayStation 5"],
    track_count: 1, participant_count: 2, public_phase: { state: "upcoming" }, tracks: [] },
];

async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: false });
}

async function consent(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
}

async function mockPublic(page) {
  await consent(page);
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ status: 401, body: "{}" }));
  await page.route("**/api/settings/public", (route) => route.fulfill({ contentType: "application/json", body: "{}" }));
  await page.route("**/api/tournaments?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(TOURNAMENTS) }));
  await page.route("**/api/tournaments/crossplay-cup", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(TOURNAMENTS[0]) }));
  await page.route("**/api/f1/challenges?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(CHALLENGES) }));
  await page.route("**/api/f1/challenges/crossplay-lap", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(CHALLENGES[0]) }));
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

async function inside(page, locator, width) {
  const box = await locator.boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(width);
}

for (const width of WIDTHS) {
  test.describe(`${width} px`, () => {
    test.beforeEach(async ({ page }) => {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 900 });
      await mockPublic(page);
    });

    test("Turnierliste: mehrere Plattformen kurz mit Schild, eine ohne", async ({ page }) => {
      await page.goto("/tournaments");
      const card = page.getByTestId("tournament-card-crossplay-cup");
      await expect(card.getByTestId("tournament-card-platform")).toHaveText("PC · PS5 · Xbox Series");
      const chip = card.getByTestId("tournament-card-crossplay");
      await expect(chip).toHaveText("Crossplay");
      await expect(chip).toHaveAttribute("data-variant", "quiet");
      await expect(page.getByTestId("tournament-card-kart-abend").getByTestId("tournament-card-crossplay")).toHaveCount(0);
      await inside(page, chip, width);
      await noSideScroll(page);
      await card.scrollIntoViewIfNeeded();
      await shot(page, `turnierliste-${width}`);
    });

    test("Turnierseite: Kachel Plattform mit Schild", async ({ page }) => {
      await page.goto("/tournaments/crossplay-cup");
      const tile = page.getByTestId("tournament-platform-tile");
      await expect(tile).toContainText("PC · PS5 · Xbox Series");
      await expect(page.getByTestId("tournament-crossplay")).toHaveText("Crossplay");
      await inside(page, tile, width);
      await noSideScroll(page);
      await tile.scrollIntoViewIfNeeded();
      await shot(page, `turnierseite-${width}`);
    });

    test("Fast Lap: Liste und Bedingungen mit Schild", async ({ page }) => {
      await page.goto("/fastlap");
      await expect(page.getByTestId("f1-card-platform-crossplay-lap")).toHaveText("PC · PS5 · Xbox Series");
      await expect(page.getByTestId("f1-card-crossplay-crossplay-lap")).toHaveText("Crossplay");
      await expect(page.getByTestId("f1-card-crossplay-einzel-lap")).toHaveCount(0);
      await noSideScroll(page);
      await shot(page, `fastlap-liste-${width}`);

      await page.goto("/fastlap/crossplay-lap");
      await expect(page.getByTestId("f1-platform-text")).toHaveText("PC · PS5 · Xbox Series");
      await expect(page.getByTestId("f1-platform-crossplay")).toHaveText("Crossplay");
      await inside(page, page.getByTestId("f1-conditions"), width);
      await noSideScroll(page);
      await page.getByTestId("f1-conditions").scrollIntoViewIfNeeded();
      await shot(page, `fastlap-seite-${width}`);
    });

    test("Fast-Lap-Maske: Chips, mindestens 44 px, nichts ragt hinaus", async ({ page }) => {
      await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
        id: "admin-1", email: "admin@example.test", display_name: "Admin", username: "admin", role: "superadmin",
        is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true }) }));
      await page.goto("/admin/f1/new");
      const field = page.getByTestId("f1-new-platform-field");
      await expect(field).toBeVisible();
      for (const value of ["PC", "PS5", "Xbox"]) await page.getByTestId(`f1-new-platform-${value}`).click();
      await page.getByTestId("f1-new-platform-andere").click();
      await expect(page.getByTestId("f1-new-platform-summary")).toContainText("PC · PS5 · Xbox Series");
      await expect(page.getByTestId("f1-new-platform-crossplay")).toHaveText("Crossplay");
      for (const chip of await page.getByRole("group", { name: "Plattform", exact: true }).getByRole("button").all()) {
        const box = await chip.boundingBox();
        expect(box.height).toBeGreaterThanOrEqual(44);
        expect(box.x + box.width).toBeLessThanOrEqual(width);
      }
      await inside(page, page.getByTestId("f1-new-platform-other"), width);
      await noSideScroll(page);
      await field.scrollIntoViewIfNeeded();
      await shot(page, `fastlap-maske-${width}`);
    });
  });
}

test("Bewegung reduzieren: das Schild steht still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 390, height: 844 });
  await mockPublic(page);
  await page.goto("/tournaments/crossplay-cup");
  const chip = page.getByTestId("tournament-crossplay");
  await expect(chip).toBeVisible();
  const animation = await chip.evaluate((node) => getComputedStyle(node).animationName);
  expect(["none", ""]).toContain(animation);
});

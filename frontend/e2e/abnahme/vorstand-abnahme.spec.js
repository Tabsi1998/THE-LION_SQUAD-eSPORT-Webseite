const fs = require("node:fs");
const path = require("node:path");
const { test, expect } = require("@playwright/test");
const { ENABLED, STATE_FILE, state, signIn, watch } = require("./abnahmeSession");

// Abnahme #1694 gegen den echten Server (docs/entwicklung/abnahme-lokal.md): Vorstands-Dashboard mit den Seed-Jahren aus
// scripts/seed_abnahme.py (ensure_board_years) am PC und am Handy - Kacheln, Kurven und Tabelle, nichts ragt seitlich
// hinaus, mit „Bewegung reduzieren“ steht alles sofort. Der Knopf lädt den einen Jahresbericht (das PDF des Vereinsjahrs);
// dort darf der Vorstand Einnahmen und Ausgaben herausnehmen. Ohne Vereinsverwaltung kein Dashboard. Läuft nur mit ABNAHME=1.

const SHOTS = process.env.ABNAHME_SHOTS || "";
const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 375, height: 812 };

async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, name), fullPage: true });
}

async function noSideScroll(page) {
  const widths = await page.evaluate(() => ({ page: document.documentElement.scrollWidth, view: window.innerWidth }));
  expect(widths.page, JSON.stringify(widths)).toBeLessThanOrEqual(widths.view);
}

async function expectDashboard(page) {
  await expect(page.getByTestId("vorstand-tiles")).toBeVisible();
  // Die Seed-Jahre haben Besuche und Helferstunden - nie ein Strich statt einer Zahl.
  for (const tile of ["vorstand-tile-members", "vorstand-tile-visits", "vorstand-tile-hours"]) {
    await expect(page.getByTestId(tile)).not.toContainText("–");
  }
  await expect(page.getByTestId("vorstand-curve-visits")).toBeVisible();
  const year = new Date().getFullYear();
  for (const back of [0, 1, 2]) await expect(page.getByTestId(`vorstand-row-${year - back}`)).toBeVisible();
}

test.describe("Abnahme: Vorstands-Dashboard gegen den echten Server", () => {
  test.skip(!ENABLED, "nur für die lokale Abnahme (ABNAHME=1, siehe docs/entwicklung/abnahme-lokal.md)");
  test.skip(ENABLED && !state, `Stand-Datei fehlt: ${STATE_FILE} - erst scripts/seed_abnahme.py ausführen`);

  test("am PC: Kacheln, Kurven, Tabelle und der Jahresbericht als PDF", async ({ page }) => {
    const problems = watch(page);
    await page.setViewportSize(DESKTOP);
    await signIn(page, "admin");
    await page.goto("/admin/vorstand-dashboard");
    await expectDashboard(page);
    await noSideScroll(page);
    await shot(page, "vorstand-pc.png");

    const year = new Date().getFullYear();
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("vorstand-pdf").click()]);
    expect(download.suggestedFilename()).toBe(`vereinsjahr-${year}.pdf`);
    const file = fs.readFileSync(await download.path());
    expect(file.subarray(0, 5).toString()).toBe("%PDF-");

    await page.getByTestId("vorstand-report-edit").click();
    await expect(page).toHaveURL(/\/admin\/vereinsjahr$/);
    await expect(page.getByTestId("vereinsjahr-money-toggle")).toBeChecked();
    await expect(page.getByTestId("vereinsjahr-preview")).toBeVisible({ timeout: 30_000 });
    const without = page.waitForResponse((response) => response.url().includes("/vorschau.png") && response.url().includes("finanzen=0"));
    await page.getByTestId("vereinsjahr-money-toggle").uncheck();
    expect((await without).status()).toBe(200);
    await expect(page.getByTestId("vereinsjahr-preview")).toBeVisible({ timeout: 30_000 });
    await shot(page, "vereinsjahr-ohne-geld-pc.png");
    expect(problems).toEqual([]);
  });

  test("am Handy: alles lesbar, nichts ragt seitlich hinaus", async ({ page }) => {
    const problems = watch(page);
    await page.setViewportSize(PHONE);
    await signIn(page, "admin");
    await page.goto("/admin/vorstand-dashboard");
    await expectDashboard(page);
    await noSideScroll(page);
    await shot(page, "vorstand-handy.png");
    expect(problems).toEqual([]);
  });

  test("mit „Bewegung reduzieren“ stehen Kurven und Zahlen sofort", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize(DESKTOP);
    await signIn(page, "admin");
    await page.goto("/admin/vorstand-dashboard");
    await expectDashboard(page);
    const seconds = await page.locator(".tls-trend-reveal").first().evaluate((node) => parseFloat(getComputedStyle(node).animationDuration));
    expect(seconds).toBeLessThan(0.05);
  });

  test("ohne Vereinsverwaltung kein Dashboard", async ({ page }) => {
    await signIn(page, "lead");
    expect((await page.request.get("/api/admin/vorstand")).status()).toBe(403);
  });
});

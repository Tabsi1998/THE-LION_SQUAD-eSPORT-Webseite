const { defineConfig, devices } = require("@playwright/test");
const { LADEZEIT_SPEC, PRUEFTOR_SPECS } = require("./e2e/prueftor-specs");

// Prüftor (#1660): Die Ladezeit misst nur gegen das gebaute dist (playwright.prueftor.config.js). Mit
// E2E_OHNE_PRUEFTOR=1 (Browser-Teile der CI) fehlen auch die übrigen Tor-Tests - die laufen dort im Job „Prüftor“.
const prueftorIgnore = process.env.E2E_OHNE_PRUEFTOR === "1"
  ? PRUEFTOR_SPECS.map((spec) => `**/${spec.file}`)
  : [`**/${LADEZEIT_SPEC}`];

const localPort = process.env.E2E_PORT || "3000";
const baseURL = process.env.E2E_BASE_URL || `http://127.0.0.1:${localPort}`;

module.exports = defineConfig({
  testDir: "./e2e",
  // Die Liga-Gesamtabnahme (#1632) braucht echtes Backend und MongoDB und läuft nachts in eigenem Workflow
  // (scripts/run_liga_g1.sh) - in den normalen Browser-Teilen der CI ist sie nicht einmal aufgelistet.
  // Der Bildvergleich der Hauptseiten (#3060) hat eigene Einstellungen (playwright.bildvergleich.config.js).
  testIgnore: [...(process.env.LIGA_ABNAHME === "1" ? [] : ["**/liga-abnahme/**"]), "**/bildvergleich/**", ...prueftorIgnore],
  timeout: 45_000,
  expect: { timeout: 10_000 },
  retries: process.env.CI ? 1 : 0,
  // Ohne Vorgabe startet Playwright halb so viele Worker wie Kerne. Auf einem
  // großen Rechner überlastet das den Vite-Entwicklungsserver, und Seiten hängen
  // beim Nachladen. E2E_WORKERS=2 entspricht dem 4-Kern-Rechner von GitHub.
  workers: process.env.E2E_WORKERS ? Number(process.env.E2E_WORKERS) : undefined,
  reporter: process.env.CI
    ? [
        ["line"],
        ["html", { open: "never" }],
        ["junit", { outputFile: "test-results/e2e-junit.xml" }],
        // Dauern je Test: daraus verteilt scripts/e2e-shards.mjs die CI-Teile (e2e/shard-durations.json, #2054).
        ["json", { outputFile: "test-results/e2e-report.json" }],
      ]
    : "list",
  use: {
    baseURL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  webServer: process.env.E2E_BASE_URL ? undefined : {
    command: `node node_modules/vite/bin/vite.js --host 127.0.0.1 --port ${localPort} --strictPort`,
    url: baseURL,
    reuseExistingServer: !process.env.CI && process.env.E2E_ISOLATED !== "1",
    timeout: 120_000,
    env: { BROWSER: "none", PORT: localPort },
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 5"] } },
    ...(process.env.E2E_EXTRA_BROWSERS === "1" ? [
      { name: "firefox", use: { ...devices["Desktop Firefox"] } },
      { name: "webkit", use: { ...devices["Desktop Safari"] } },
    ] : []),
  ],
});

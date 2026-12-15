const path = require("node:path");
const { defineConfig, devices } = require("@playwright/test");

// Bildvergleich der Hauptseiten (#3060): eigene Einstellungen für e2e/bildvergleich. Die Vergleichsbilder liegen nicht im
// Repository, sondern in BILDVERGLEICH_DIR - der Workflow nimmt sie mit main auf (--update-snapshots=all) und
// vergleicht den PR damit. Geprüft wird das gebaute dist (vorher `yarn build`), ausgeliefert wie beim Prüftor mit
// scripts/serve-dist.mjs - schneller und näher an der Website als der Entwicklungsserver.
// Anleitung: docs/entwicklung/bildvergleich.md.
const port = process.env.BILDVERGLEICH_PORT || "4174";
const baseURL = `http://127.0.0.1:${port}`;
const snapshotDir = path.resolve(process.env.BILDVERGLEICH_DIR || "bildvergleich-bilder");

module.exports = defineConfig({
  testDir: "./e2e/bildvergleich",
  snapshotPathTemplate: `${snapshotDir}/{projectName}/{arg}{ext}`,
  timeout: 60_000,
  retries: 0,
  workers: 2,
  reporter: process.env.CI ? [["line"], ["html", { open: "never" }]] : "list",
  expect: {
    timeout: 15_000,
    // Kleine Kantenglättung zwischen zwei Läufen ist kein Design-Bruch.
    toHaveScreenshot: { animations: "disabled", caret: "hide", scale: "css", threshold: 0.2, maxDiffPixelRatio: 0.001 },
  },
  use: {
    baseURL,
    locale: "de-AT",
    timezoneId: "Europe/Vienna",
    // Im gebauten dist meldet sich der Service Worker an; er soll keine alten Dateien ausliefern.
    serviceWorkers: "block",
    trace: "off",
  },
  webServer: {
    command: `node scripts/serve-dist.mjs ${port}`,
    url: baseURL,
    reuseExistingServer: false,
    timeout: 30_000,
  },
  projects: [
    { name: "pc", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "handy", use: { ...devices["Pixel 5"] } },
  ],
});

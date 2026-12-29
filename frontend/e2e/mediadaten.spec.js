const { test, expect } = require("@playwright/test");

// Mediadaten-Blatt (#1956) bei 390 und 1440 px: Schalter, Social von Hand, Vorschau als Bild, PDF laden und Link zum
// Weitergeben - ohne seitliches Scrollen. Alle Zahlen sind erfunden. Mit SHOT_DIR legt der Test Bildschirmfotos ab.

const SHOTS = process.env.SHOT_DIR || "";
const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const ME = { id: "u-vorstand", username: "vorstand", display_name: "Vera Vorstand", role: "player", areas: ["club"], mfa_enabled: true, auth_mfa_verified: true };
const SETTINGS = { intro: "Gemeinnütziger eSports-Verein mit Turnieren vor Ort und online.", hidden: [], contact_role: "Sponsoring im Vorstand", contact_email: "",
  social: [{ channel: "Kanal mit einem ziemlich langen Namen für den Test", followers: 2310, day: "2026-12-01" }] };
const KEYS = [
  ["kpi:members", "Mitglieder", true], ["kpi:discord", "Discord-Community", true], ["kpi:events", "Events und Turniere", true], ["kpi:onsite", "Teilnehmer vor Ort", true],
  ["reach:search", "Google-Suche", false], ["reach:sponsors", "Sponsorenflächen", true], ["reach:tv", "TV bei Events", true], ["reach:app", "LionsAPP", true],
  ["reach:social", "Social-Kanäle (von Hand)", true], ["chart", "Events und Turniere je Jahr", true], ["games", "Gespielt wird", true], ["honours", "Erfolge", false],
  ["qr", "QR-Code auf die Startseite", true],
].map(([key, label, available]) => ({ key, label, available }));
const VIEW = { period: { preset: "jahr", start: "2026-01-01", end: "2026-12-16", presets: {} }, settings: SETTINGS, keys: KEYS,
  document: { period: "01.01.–16.12.2026", filename: "mediadaten-2026-12-16.pdf" } };
// 1×1 Pixel weiß - die Vorschau ist im Test nur ein Platzhalter mit dem Seitenverhältnis aus width/height.
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg==", "base64");
const PDF = Buffer.from("%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n");

async function mockApi(page, calls) {
  await page.clock.install({ time: new Date("2026-12-16T11:00:00+01:00") });
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: 4102444800000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (method !== "GET") calls.push({ method, path, body: request.postDataJSON?.() ?? null });
    else if (path.startsWith("/api/admin/mediadaten")) calls.push({ method, path, query: url.search });
    if (path === "/api/auth/me") return json(ME);
    if (path === "/api/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/api/admin/mediadaten") return json(VIEW);
    if (path === "/api/admin/mediadaten/vorschau.png") return route.fulfill({ status: 200, contentType: "image/png", body: PNG });
    if (path === "/api/admin/mediadaten/pdf") return route.fulfill({ status: 200, contentType: "application/pdf", body: PDF });
    if (path === "/api/admin/mediadaten/einstellungen") return json({ settings: request.postDataJSON() });
    if (path === "/api/admin/mediadaten/link" && method === "POST") {
      return json({ active: true, path: `/api/mediadaten/blatt.pdf?key=${"erfunden".repeat(6)}`, expires_at: "2027-01-15T10:00:00+00:00", last_used_at: null, period: { preset: "jahr" } });
    }
    if (path === "/api/admin/mediadaten/link") return json({ active: false });
    const list = /notifications|games$|nav$|site-banners|sponsors|partners|events/.test(path);
    return json(list ? [] : {});
  });
}

async function overflow(page) {
  return page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
}

for (const [label, width, height] of WIDTHS) {
  test.describe(`${label} (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt");
      await page.setViewportSize({ width, height });
    });

    test("Schalter, Social, Vorschau und PDF ohne seitliches Scrollen", async ({ page }) => {
      const calls = [];
      await mockApi(page, calls);
      await page.goto("/admin/mediadaten");
      await expect(page.getByTestId("mediadaten-switches")).toBeVisible();
      await expect(page.getByTestId("mediadaten-empty-reach:search")).toHaveText("keine Daten");
      await expect(page.getByTestId("mediadaten-preview")).toBeVisible();
      const preview = await page.getByTestId("mediadaten-preview-box").boundingBox();
      const switches = await page.getByTestId("mediadaten-switches").boundingBox();
      // Vorschau rechts am PC, unter den Schaltern am Handy.
      if (width >= 1024) expect(preview.x).toBeGreaterThan(switches.x + switches.width - 1);
      else expect(preview.y).toBeGreaterThan(switches.y + switches.height);
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/mediadaten-${width}.png`, fullPage: true });

      await page.getByTestId("mediadaten-key-games").uncheck();
      await page.getByTestId("mediadaten-social-add").click();
      await page.getByTestId("mediadaten-save").click();
      await expect(page.getByTestId("mediadaten-notice")).toHaveText("Gespeichert.");
      const saved = calls.find((call) => call.method === "PUT");
      expect(saved.body.hidden).toEqual(["games"]);
      expect(saved.body.social).toHaveLength(2);

      const download = page.waitForEvent("download");
      await page.getByTestId("mediadaten-pdf").click();
      expect((await download).suggestedFilename()).toBe("mediadaten-2026-12-16.pdf");
      expect(calls.some((call) => call.path === "/api/admin/mediadaten/pdf" && call.query === "?zeitraum=jahr")).toBe(true);
      expect(await overflow(page)).toBeLessThanOrEqual(2);

      // Öffentlicher Link: die lange Adresse passt auch am Handy, ohne seitliches Scrollen.
      await expect(page.getByTestId("mediadaten-link-none")).toBeVisible();
      await page.getByTestId("mediadaten-link-create").click();
      await expect(page.getByTestId("mediadaten-link-url")).toHaveValue(/\/api\/mediadaten\/blatt\.pdf\?key=/);
      await expect(page.getByTestId("mediadaten-link-status")).toContainText("Fr 15. Jänner");
      expect(calls.find((call) => call.method === "POST" && call.path === "/api/admin/mediadaten/link").body).toEqual({ days: 30, preset: "jahr" });
      expect(await overflow(page)).toBeLessThanOrEqual(2);
    });
  });
}

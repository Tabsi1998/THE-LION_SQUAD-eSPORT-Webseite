const { test, expect } = require("@playwright/test");

// Vereinsjahr in Zahlen (#1959) bei 390 und 1440 px: Verwaltung, Beamer-Ansicht (auch mit „Bewegung reduzieren“) und öffentliche
// Seite zeigen dieselben Abschnitte, ohne seitliches Scrollen. Alle Zahlen und Namen sind erfunden. Mit SHOT_DIR legt der Test
// Bildschirmfotos ab.

const SHOTS = process.env.SHOT_DIR || "";
const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const ME = { id: "u-vorstand", username: "vorstand", display_name: "Vera Vorstand", role: "player", areas: ["club"], mfa_enabled: true, auth_mfa_verified: true };
const SECTIONS = [
  { key: "members", title: "Mitglieder", rows: [],
    tiles: [{ label: "Neue Mitglieder", value: 24, text: "24", note: "Beginn 2026" }, { label: "Mitglieder", value: 138, text: "138", note: "Stand 16.12.2026" }] },
  { key: "events", title: "Events und Turniere", rows_title: "Die größten",
    tiles: [{ label: "Events", value: 14, text: "14", note: "" }, { label: "Turniere", value: 22, text: "22", note: "" },
      { label: "Teilnehmer vor Ort", value: 1615, text: "1.615", note: "Check-ins bei Events" }, { label: "Turnier-Anmeldungen", value: 480, text: "480", note: "" }],
    rows: [{ label: "Probe-LAN mit einem ziemlich langen Namen für den Umbruch im Test", note: "07.03.2026", text: "90 vor Ort" }] },
  { key: "fastlap", title: "Fast-Lap-Bestzeiten", rows_title: "Bestzeit je Strecke",
    tiles: [{ label: "Gewertete Runden", value: 812, text: "812", note: "" }], rows: [{ label: "Probe-Ring", note: "", text: "1:21.234" }] },
  { key: "sponsors", title: "Sponsoren und Partner", rows: [], names: ["Probe GmbH", "Muster & Co"],
    tiles: [{ label: "Logo-Einblendungen", value: 96300, text: "96.300", note: "auf der Website" }] },
  { key: "helpers", title: "Danke an die Helferinnen und Helfer", lead: "Danke an alle, die mit angepackt haben.", rows: [],
    tiles: [{ label: "Schichten", value: 120, text: "120", note: "" }, { label: "Helferinnen und Helfer", value: 31, text: "31", note: "" }] },
];
const DOC = { year: 2026, title: "Das Vereinsjahr 2026", kicker: "Jahresrückblick · Generalversammlung", meta: "01.01.–16.12.2026 · nur Summen, keine Personen",
  stand: "16.12.2026", running: true, intro: "Ein Jahr mit vielen Turnieren und einer neuen Liga.\nDanke an alle, die dabei waren.",
  sections: SECTIONS, info: "Alle Werte sind Summen aus den Systemen des Vereins.", filename: "vereinsjahr-2026.pdf" };
const VIEW = { year: 2026, years: [2026, 2025, 2024], settings: { intro: DOC.intro, hidden: ["gallery"], public: true },
  sections: [["members", "Mitglieder"], ["events", "Events und Turniere"], ["fastlap", "Fast-Lap-Bestzeiten"], ["honours", "Erfolge und Referenzen"],
    ["gallery", "Highlights aus der Galerie"], ["sponsors", "Sponsoren und Partner"], ["helpers", "Danke an die Helferinnen und Helfer"]]
    .map(([key, label]) => ({ key, label, available: key !== "honours" })),
  document: DOC };
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg==", "base64");

async function mockApi(page, calls) {
  await page.clock.install({ time: new Date("2026-12-16T11:00:00+01:00") });
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: 4102444800000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (request.method() !== "GET") calls.push({ method: request.method(), path, query: url.search, body: request.postDataJSON?.() ?? null });
    if (path === "/api/auth/me") return json(ME);
    if (path === "/api/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/api/admin/vereinsjahr") return json(VIEW);
    if (path === "/api/admin/vereinsjahr/vorschau.png") return route.fulfill({ status: 200, contentType: "image/png", body: PNG });
    if (path === "/api/admin/vereinsjahr/einstellungen") return json({ settings: request.postDataJSON() });
    if (path === "/api/vereinsjahr/2026") return json({ document: { ...DOC, filename: undefined } });
    if (path === "/api/vereinsjahr/2025") return json({ detail: "Für dieses Jahr gibt es keinen öffentlichen Rückblick." }, 404);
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

    test("Verwaltung: Abschnitte, Einleitung, öffentlich, Vorschau - ohne seitliches Scrollen", async ({ page }) => {
      const calls = [];
      await mockApi(page, calls);
      await page.goto("/admin/vereinsjahr");
      await expect(page.getByTestId("vereinsjahr-key-members")).toBeChecked();
      await expect(page.getByTestId("vereinsjahr-key-gallery")).not.toBeChecked();
      await expect(page.getByTestId("vereinsjahr-empty-honours")).toBeVisible();
      await expect(page.getByTestId("vereinsjahr-preview")).toBeVisible();
      await expect(page.getByTestId("vereinsjahr-public-link")).toHaveAttribute("href", "/verein/jahr/2026");
      expect(await overflow(page)).toBeLessThanOrEqual(0);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/vereinsjahr-verwaltung-${label}.png`, fullPage: true });
      await page.getByTestId("vereinsjahr-key-fastlap").uncheck();
      await page.getByTestId("vereinsjahr-save").click();
      await expect(page.getByTestId("vereinsjahr-notice")).toHaveText("Gespeichert.");
      const put = calls.find((call) => call.method === "PUT");
      expect(put.query).toBe("?jahr=2026");
      expect(put.body).toEqual({ intro: DOC.intro, hidden: ["fastlap", "gallery"], public: true });
    });

    test("öffentliche Seite: dieselben Abschnitte, lange Namen brechen um", async ({ page }) => {
      await mockApi(page, []);
      await page.goto("/verein/jahr/2026");
      await expect(page.getByTestId("vereinsjahr-title")).toHaveText("Das Vereinsjahr 2026");
      const keys = await page.locator("[data-testid^='vereinsjahr-section-']").evaluateAll((nodes) => nodes.map((node) => node.dataset.testid.replace("vereinsjahr-section-", "")));
      expect(keys).toEqual(SECTIONS.map((section) => section.key));
      await expect(page.locator("meta[name='robots']")).toHaveAttribute("content", /noindex/);
      expect(await overflow(page)).toBeLessThanOrEqual(0);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/vereinsjahr-oeffentlich-${label}.png`, fullPage: true });
      await page.goto("/verein/jahr/2025");
      await expect(page.getByTestId("vereinsjahr-missing")).toBeVisible();
    });
  });
}

test.describe("Beamer (1920 × 1080)", () => {
  test.beforeEach(async ({ page, isMobile }) => {
    test.skip(isMobile, "nur im Desktop-Projekt");
    await page.setViewportSize({ width: 1920, height: 1080 });
  });

  test("Folien mit Tasten, Zahlen zählen hoch und stehen am Ende auf dem Wert", async ({ page }) => {
    await mockApi(page, []);
    await page.goto("/admin/vereinsjahr/beamer?jahr=2026");
    await expect(page.getByTestId("beamer-title")).toHaveText("Das Vereinsjahr 2026");
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/vereinsjahr-beamer-titel.png` });
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("beamer-slide-events")).toBeVisible();
    await page.clock.runFor(3000);
    await expect(page.getByTestId("vereinsjahr-tile-events-2")).toContainText("1.615");
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    const fits = await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight + 1);
    expect(fits).toBe(true);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/vereinsjahr-beamer-events.png` });
    await page.keyboard.press("End");
    await expect(page.getByTestId("beamer-slide-end")).toContainText("Danke!");
  });

  test("mit „Bewegung reduzieren“ steht der Wert sofort da", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockApi(page, []);
    await page.goto("/admin/vereinsjahr/beamer?jahr=2026");
    await expect(page.getByTestId("beamer-title")).toBeVisible();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("vereinsjahr-tile-members-1")).toContainText("138");
    const animation = await page.getByTestId("beamer-slide-members").evaluate((node) => getComputedStyle(node).animationName);
    expect(animation).toBe("none");
  });
});

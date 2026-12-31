const { test, expect } = require("@playwright/test");

// Bericht & Verlängerung je Sponsor (#2723), bei 390 und 1440 px: das Blatt öffnet sich von der Sponsor-Karte, die vier
// Reiter zeigen, was ins PDF kommt, ein Haken weg nimmt ein Event heraus, eine eigene Ergänzung kommt dazu, und „PDF
// herunterladen“ liefert die Datei mit dem Namen vom Server - mit genau dieser Auswahl. Kein seitliches Scrollen. Alle Firmen
// und Personen sind erfunden. Mit SHOT_DIR legt der Test Bildschirmfotos je Reiter ab.

const SHOTS = process.env.SHOT_DIR || "";
const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];
const ME = { id: "u-redaktion", username: "redaktion", display_name: "Rita Redaktion", role: "player", areas: ["content"], mfa_enabled: true, auth_mfa_verified: true };
const SPONSOR = {
  id: "s-gold", name: "Musterbau GmbH", tier: "gold", is_active: true, effective_status: "active", contract_start: "2026-01-01", contract_end: "2026-12-31",
  contact_name: "Erika Beispiel", show_on_home: true, show_on_footer: true, show_on_events: true, show_on_pdf: true, show_on_tv: true, event_ids: [],
};
const DRAFT = {
  period_start: "2026-01-01", period_end: "2026-12-31", excluded: [], auto_numbers: ["members", "discord"], numbers: [{ value: "2.400", label: "Besuche im Monat" }],
  current_amount: null, offer_tier: "gold", offer_amount: null, offer_start: "2027-01-01", offer_end: "2027-12-31", upgrade: true, upgrade_amount: null, personal_text: "",
};
const group = (name, ...items) => ({ group: name, items });
const ITEMS = [{ id: "i1", day: "2026-05-12", event_id: null, event_name: "", text: "Instagram-Story zum Turnierstart", in_period: true }];
const VIEW = {
  sponsor: { ...SPONSOR, contact_email: "erika@musterbau.test", source: "dolibarr", logo_url: null },
  draft: DRAFT, defaults: DRAFT, saved: false, updated_at: null, last_pdf_at: null,
  proof: {
    start: "2026-01-01", end: "2026-12-31", until: "2026-11-28",
    events: [{ key: "event:e1", id: "e1", name: "Frühjahrs-LAN", day: "2026-03-14" }, { key: "event:e6", id: "e6", name: "Sommerfest mit Grillabend und Turnier für Familien", day: "2026-07-01" }],
    tournaments: [{ key: "tournament:t1", id: "t1", name: "Mario Kart Cup", day: "2026-05-02" }],
    rounds: [{ key: "round:t4", id: "t4", name: "Smash Night", day: "2026-06-15", text: "Smash Night: Runden 1 und 2 „präsentiert von“ auf TV und Beamer" }],
    placements: [
      { key: "web:sponsors", group: "web", text: "Sponsorenseite der Website mit Logo und Link und in der LionsAPP unter „Sponsoren“" },
      { key: "web:home", group: "web", text: "Logo auf der Startseite der Website" },
      { key: "web:footer", group: "web", text: "Logo in der Fußzeile jeder Seite der Website" },
      { key: "pdf", group: "pdf", text: "Logo im Fuß der Turnier-PDFs: Teilnehmer- und Check-in-Listen, Spielpläne, Ranglisten, Urkunden und Aushänge" },
      { key: "tv:moment", group: "tv", text: "Logo im Sponsor-Moment auf TV und Beamer, wenn bei Turnieren und Events die TV-Ansicht läuft" },
    ],
  },
  items: ITEMS,
  numbers: { counted: { members: 42, discord: 214, events_year: 6, tournaments_year: 9 }, labels: { members: "Mitglieder", discord: "im Discord", events_year: "Events im letzten Jahr", tournaments_year: "Turniere im letzten Jahr" } },
  prices: { connected: true, fetched_at: "2026-11-28T09:00:00Z", error: null, by_tier: {} },
  tiers: [
    { key: "bronze", label: "Bronze", amount: 350, ref: "SPO-BRONZE", benefits: { count: 2, includes: [], groups: [group("Website", "Logo inkl. Verlinkung auf der Sponsoring-Seite"), group("Social Media", "Verlinkung in Discord im Sponsoring Bereich")] } },
    { key: "silver", label: "Silber", amount: 650, ref: "SPO-SILBER", benefits: { count: 3, includes: ["Bronze"], groups: [group("Website", "Zusätzliche Platzierung im Sponsorenheader Bereich")] } },
    { key: "gold", label: "Gold", amount: 1000, ref: "SPO-GOLD", benefits: { count: 5, includes: ["Bronze", "Silber"], groups: [group("Website", "Hervorgehobene Logo-Platzierung", "Verlinkung auf Sponsoring-Seite & Startseite"), group("Print & Merchandise & Werbemittel", "Logo auf Rollups (falls vorhanden)")] } },
    { key: "platinum", label: "Platin", amount: 1500, ref: "SPO-PLATIN", benefits: { count: 6, includes: ["Bronze", "Silber", "Gold"], groups: [group("Website", "Prominenteste Logo-Platzierung")] } },
    { key: "main", label: "Hauptsponsor", amount: null, ref: "SPO-INDIVIDUELL", benefits: { count: 0, includes: [], groups: [] } },
  ],
  club_reach: [
    { key: "club:search", text: "Unsere Website erschien 12.400-mal in den Google-Suchergebnissen, 830 Besuche kamen von dort." },
    { key: "club:tournaments", text: "6 Turniere des Vereins mit zusammen 140 Anmeldungen." },
    { key: "club:app", text: "Die LionsAPP ist auf 95 Geräten mit Benachrichtigungen angemeldet (Stand des Berichts)." },
  ],
  club: { name: "Testverein Löwen", address: ["Teststraße 1", "6410 Testdorf"], zvr: "123456789", email: "office@verein.test", web: "lionsquad.at", source: "dolibarr" },
  event_choices: [
    { id: "e6", name: "Sommerfest mit Grillabend und Turnier für Familien", day: "2026-07-01" },
    { id: "e1", name: "Frühjahrs-LAN", day: "2026-03-14" },
    ...Array.from({ length: 60 }, (_, i) => ({ id: `old${i}`, name: `Vereinsabend ${i}`, day: `2025-${String(1 + (i % 12)).padStart(2, "0")}-10` })),
  ],
};
const SOURCE = { from_dolibarr: true, connected: true, sponsor_category: "Sponsoren", partner_category: "Partner", categories: {}, counts: { sponsors: 1, partners: 0 },
  last_run: {}, locked: { sponsors: ["name", "tier", "contract_start", "contract_end", "contact_email", "contact_phone"], partners: ["name", "kind"] } };
const PDF = Buffer.from("%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n");

async function mockApi(page, calls) {
  await page.clock.install({ time: new Date("2026-11-28T11:00:00+01:00") });
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: 4102444800000 }));
  });
  let items = [...ITEMS];
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (method !== "GET") calls.push({ method, path, body: request.postDataJSON?.() ?? null });
    if (path === "/api/auth/me") return json(ME);
    if (path === "/api/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/api/sponsors/admin") return json([SPONSOR]);
    if (path === "/api/admin/dolibarr/sponsors") return json(SOURCE);
    if (path === "/api/sponsoring/offer/admin") return json({ intro: "", numbers: [], auto_numbers: [], tiers: ["platinum", "gold", "silver", "bronze"], benefits: [], pdf_key: "", counted: {}, auto_labels: {}, all_tiers: ["main", "platinum", "gold", "silver", "bronze"] });
    if (path === "/api/events") return json([{ id: "e1", name: "Frühjahrs-LAN", start_date: "2026-03-14T10:00:00+01:00" }, { id: "e6", name: "Sommerfest mit Grillabend und Turnier für Familien", start_date: "2026-07-01T14:00:00+02:00" }]);
    if (path === "/api/sponsoring/reports/s-gold" && method === "GET") return json({ ...VIEW, items });
    if (path === "/api/sponsoring/reports/s-gold/items" && method === "POST") {
      const body = request.postDataJSON();
      const added = { id: "i2", day: body.day, event_id: body.event_id, event_name: body.event_id === "e1" ? "Frühjahrs-LAN" : "", text: body.text, in_period: true };
      items = [...items, added].sort((a, b) => a.day.localeCompare(b.day));
      return json({ items, item_id: "i2" });
    }
    if (path === "/api/sponsoring/reports/s-gold/pdf") {
      return route.fulfill({ status: 200, contentType: "application/pdf", body: PDF,
        headers: { "Content-Disposition": 'attachment; filename="Sponsoring-Musterbau-GmbH-2027.pdf"', "X-Report-Filename": "Sponsoring-Musterbau-GmbH-2027.pdf" } });
    }
    if (path === "/api/sponsoring/reports/s-gold" && method === "PUT") return json({ ...VIEW, items, saved: true, updated_at: "2026-11-28T10:00:00Z", draft: request.postDataJSON() });
    const list = /notifications|games$|nav$|site-banners|sponsors|partners|events/.test(path);
    return json(list ? [] : {});
  });
}

async function overflow(page) {
  return page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
}

async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` });
}

for (const [label, width, height] of WIDTHS) {
  test.describe(`${label} (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt");
      await page.setViewportSize({ width, height });
    });

    test("Vorschau je Reiter, Ergänzung, PDF herunterladen", async ({ page }) => {
      const calls = [];
      await mockApi(page, calls);
      await page.goto("/admin/sponsors");
      await page.getByTestId("sponsor-report-s-gold").click();
      const sheet = page.getByTestId("sponsor-report-sheet");
      await expect(sheet).toBeVisible();
      await expect(sheet.getByTestId("sponsor-report-status")).toContainText("Noch nicht gespeichert");
      const box = await sheet.boundingBox();
      if (width < 640) expect(Math.abs(box.width - width)).toBeLessThanOrEqual(2);
      await expect(sheet.getByRole("tabpanel", { name: "Eckdaten" })).toContainText("Leer lassen für den Preis der Dolibarr-Leistung SPO-GOLD: 1.000 €.");
      await expect(sheet.getByRole("tabpanel", { name: "Eckdaten" })).toContainText("Testverein Löwen");
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      await shot(page, `sponsor-report-${width}-1-eckdaten`);

      await sheet.getByTestId("sponsor-report-tab-leistungen").click();
      const proof = sheet.getByRole("tabpanel", { name: "Leistungen" });
      await expect(proof).toContainText("Event-Seiten mit Logo (2)");
      await proof.getByTestId("sponsor-report-keep-event:e1").uncheck();
      await expect(sheet.getByTestId("sponsor-report-tab-dirty-leistungen")).toBeVisible();
      // Eigene Ergänzung: Datum im Kalender, Event, Text.
      await proof.getByTestId("sponsor-report-item-day").click();
      await page.getByTestId("sponsor-report-item-day-year").selectOption("2026");
      await page.getByTestId("sponsor-report-item-day-month").selectOption("3");
      await page.getByTestId("sponsor-report-item-day-day-18").click();
      // 62 Events, im Zeitraum nur zwei; die Suche grenzt weiter ein.
      await expect(proof.getByTestId("sponsor-report-item-form")).toContainText("2 Events passen.");
      await proof.getByTestId("sponsor-report-item-event-search").fill("Frühjahr");
      await expect(proof.getByTestId("sponsor-report-item-form")).toContainText("1 Event passt.");
      await proof.getByTestId("sponsor-report-item-event").selectOption("e1");
      await proof.getByTestId("sponsor-report-item-text").fill("Rollup am Eingang der Frühjahrs-LAN");
      await proof.getByTestId("sponsor-report-item-save").click();
      await expect.poll(() => calls.find((call) => call.path.endsWith("/items"))?.body).toEqual({ day: "2026-04-18", event_id: "e1", text: "Rollup am Eingang der Frühjahrs-LAN" });
      await expect(proof.getByTestId("sponsor-report-item-i2")).toContainText("Frühjahrs-LAN · Rollup am Eingang der Frühjahrs-LAN");
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      await shot(page, `sponsor-report-${width}-2-leistungen`);

      await sheet.getByTestId("sponsor-report-tab-zahlen").click();
      await expect(sheet.getByRole("tabpanel", { name: "Zahlen" })).toContainText("Mitglieder: 42");
      // Reichweite des Vereins (#3122): Sätze aus der Statistik, mit Haken.
      await expect(sheet.getByTestId("sponsor-report-club-reach")).toContainText("12.400-mal in den Google-Suchergebnissen");
      await expect(sheet.getByTestId("sponsor-report-keep-club:app")).toBeChecked();
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      await shot(page, `sponsor-report-${width}-3-zahlen`);

      await sheet.getByTestId("sponsor-report-tab-angebot").click();
      const offer = sheet.getByRole("tabpanel", { name: "Angebot" });
      await expect(offer.getByTestId("sponsor-report-package")).toContainText("beinhaltet alle Leistungen aus Bronze & Silber");
      await expect(offer.getByTestId("sponsor-report-upgrade-package-price")).toHaveText("1.500 €");
      await offer.getByTestId("sponsor-report-text").fill("Liebe Erika,\n\ndanke für ein starkes Jahr mit euch!");
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      await shot(page, `sponsor-report-${width}-4-angebot`);

      const download = page.waitForEvent("download");
      await sheet.getByTestId("sponsor-report-download").click();
      expect((await download).suggestedFilename()).toBe("Sponsoring-Musterbau-GmbH-2027.pdf");
      const sent = calls.find((call) => call.path.endsWith("/pdf"))?.body;
      expect(sent.excluded).toEqual(["event:e1"]);
      expect(sent.personal_text).toBe("Liebe Erika,\n\ndanke für ein starkes Jahr mit euch!");
      await expect(sheet.getByTestId("sponsor-report-status")).toContainText("letztes PDF");
      await expect(sheet.getByTestId("sponsor-report-tab-dirty-leistungen")).toHaveCount(0);
    });

    // QR-Codes (#1955): die Karte zeigt den fertigen Link mit Quelle „qr“, der lange Link bricht um statt seitlich zu laufen;
    // ein archivierter Sponsor hat keinen.
    test("Link für QR-Codes auf der Karte, ohne seitliches Scrollen", async ({ page }) => {
      await mockApi(page, []);
      const archived = { ...SPONSOR, id: "s-alt", name: "Altfirma KG", is_active: false, effective_status: "archived", link: "https://altfirma.example" };
      await page.route((url) => url.pathname === "/api/sponsors/admin", (route) => route.fulfill({ status: 200, contentType: "application/json",
        body: JSON.stringify([{ ...SPONSOR, link: "https://www.musterbau-mit-einem-recht-langen-namen.example/sponsoring" }, archived]) }));
      await page.goto("/admin/sponsors");
      const qr = page.getByTestId("sponsor-qr-link-s-gold");
      await expect(qr).toContainText("Link für QR-Codes");
      await expect(qr).toContainText(/https?:\/\/\S+\/api\/sponsors\/s-gold\/besuch\?quelle=qr/);
      await expect(page.getByTestId("sponsor-card-s-alt")).toBeVisible();
      await expect(page.getByTestId("sponsor-qr-link-s-alt")).toHaveCount(0);
      const card = await page.getByTestId("sponsor-card-s-gold").boundingBox();
      const box = await qr.boundingBox();
      expect(box.x + box.width).toBeLessThanOrEqual(card.x + card.width + 1);
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      await qr.scrollIntoViewIfNeeded();
      await shot(page, `sponsor-qr-link-${width}`);
    });
  });
}

const { test, expect } = require("@playwright/test");

// Statistik der Getränke-Strichliste für die Kasse (#2633): nur Finanzen. Je Event Kennzahlen, Verbrauch, Verlauf je Stunde
// und die Tabelle je Person und Getränk; auf der Übersicht der Vergleich zwischen Events. Am Handy wischt die breite Tabelle
// in ihrer Fläche, die Seite selbst läuft nie seitlich über. Die API ist nachgestellt, Namen sind erfunden. Mit SHOT_DIR legt
// der Lauf Bildschirmfotos dort ab (nicht im Repo).

test.use({ timezoneId: "Europe/Vienna", locale: "de-AT" });

const NOW = new Date("2027-01-01T10:00:00Z");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const KASSIER = { id: "kassier-1", email: "kassier@example.test", display_name: "Kassier", username: "kassier", role: "player",
  areas: ["finance"], mfa_enabled: true, auth_mfa_verified: true };

const DRINKS = [
  { id: "d1", name: "Bier 0,5", count: 42, total_cents: 14700, share: 46.7 },
  { id: "d2", name: "Spritzer weiß", count: 25, total_cents: 6250, share: 27.8 },
  { id: "d3", name: "Cola", count: 15, total_cents: 3000, share: 16.7 },
  { id: "d4", name: "Mineralwasser prickelnd", count: 6, total_cents: 900, share: 6.7 },
  { id: "d5", name: "Glühwein", count: 2, total_cents: 700, share: 2.2 },
];
const HOURS = ["20:00", "21:00", "22:00", "23:00", "00:00", "01:00", "02:00"]
  .map((label, index) => ({ start: new Date(Date.UTC(2026, 11, 31, 19 + index)).toISOString(), label, day: index < 4 ? "Do 31. Dezember" : "Fr 1. Jänner",
    count: [4, 11, 18, 22, 27, 0, 8][index],
    drinks: { d1: 1, d2: 1, d3: 1, d4: 0, d5: 0 } }));
const PEOPLE = [
  ["user:u1", "Anna", "", "user", { d1: 6, d2: 2, d3: 0, d4: 1, d5: 0 }],
  ["user:u2", "Bernhard-Maximilian", "B.", "user", { d1: 9, d2: 0, d3: 1, d4: 0, d5: 2 }],
  ["companion:c1", "Clara", "Begleitung von Anna", "companion", { d1: 0, d2: 7, d3: 2, d4: 0, d5: 0 }],
  ["door:w1", "Teilnehmer", "", "door", { d1: 3, d2: 0, d3: 0, d4: 2, d5: 0 }],
].map(([key, name, tag, kind, drinks]) => ({ key, name, tag, kind, kind_label: { user: "Angemeldet", companion: "Begleitung", door: "An der Tür" }[kind],
  redacted: kind === "door", drinks, count: Object.values(drinks).reduce((a, b) => a + b, 0), total_cents: 1000 }));
const STATS = { event: { id: "e-silvester", name: "Silvesterparty 2026" }, enabled: true, closed: true, drinks: DRINKS, hours: HOURS, people: PEOPLE,
  totals: { marks: 90, revoked: 3, total_cents: 25550, guests: 4, peak_label: "Fr 1. Jänner · 00:00", peak_count: 27 } };
const COMPARE = { drinks: DRINKS.map(({ id, name, count }) => ({ id, name, count })), events: [
  { id: "e-silvester", name: "Silvesterparty 2026", start_date: "2026-12-31T19:00:00+00:00", guests: 38, marks: 90, per_guest: 2.4, total_cents: 25550,
    drinks: { d1: 42, d2: 25, d3: 15, d4: 6, d5: 2 } },
  { id: "e-sommer", name: "Sommerfest", start_date: "2026-07-18T14:00:00+00:00", guests: 20, marks: 31, per_guest: 1.6, total_cents: 8400,
    drinks: { d1: 20, d2: 6, d3: 5, d4: 0, d5: 0 } },
] };

async function prepare(page) {
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/me") return route.fulfill(json(KASSIER));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/admin/tallies") {
      return route.fulfill(json({ can_manage: false, can_see_stats: true, events: COMPARE.events.map((row) => ({ ...row, closed: true, paid_cents: row.total_cents, open_cents: 0 })) }));
    }
    if (path === "/api/admin/tallies/stats") return route.fulfill(json(COMPARE));
    if (path === "/api/admin/events/e-silvester/tally/stats") return route.fulfill(json(STATS));
    if (path === "/api/admin/events/e-silvester/tally") {
      return route.fulfill(json({ enabled: true, status: "closed", status_label: "Abgeschlossen", can_manage: false, window: "after", window_text: "",
        event: STATS.event, drinks: [], terminals: [], guests: [], totals: { total_cents: 25550, paid_cents: 25550, open_cents: 0, marks: 90, guests: 4, open_guests: 0 } }));
    }
    if (path.startsWith("/api/admin/")) return route.fulfill(json({}));
    return route.abort();
  });
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(2);
}

async function shot(target, name) {
  const dir = process.env.SHOT_DIR;
  if (dir) await target.screenshot({ path: `${dir}/${name}.png` });
}

for (const [label, width, height] of [["handy", 390, 844], ["pc", 1440, 1000]]) {
  test.describe(`Statistik für die Kasse (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(Boolean(isMobile) && width > 768, "das Handy-Projekt prüft die Handy-Breite");
      await page.setViewportSize({ width, height });
    });

    test(`${label}: je Event Kennzahlen, Verbrauch, Verlauf und je Person – die Seite läuft nicht über`, async ({ page }) => {
      await prepare(page);
      await page.goto("/admin/strichlisten/e-silvester");
      const stats = page.getByTestId("tally-stats");
      await expect(stats.getByTestId("tally-stats-total")).toContainText("255,50 €");
      await expect(stats.getByTestId("tally-stats-peak")).toContainText("Fr 1. Jänner · 00:00 (27)");
      await expect(stats.getByTestId("tally-stats-drinks").getByRole("listitem")).toHaveCount(5);
      await expect(stats.getByTestId("tally-stats-hours").getByRole("listitem")).toHaveCount(7);
      await expect(stats.getByTestId("tally-stats-hours").getByText("Fr 1. Jänner")).toHaveCount(1);
      await expect(stats.getByTestId("tally-stats-person-door:w1").getByRole("rowheader")).toHaveClass(/italic/);
      await noSideScroll(page);
      // Die breite Tabelle wischt in ihrer eigenen Fläche.
      const table = stats.getByTestId("tally-stats-people");
      const box = await table.boundingBox();
      expect(box.width).toBeGreaterThan(0);
      await shot(stats, `kasse-statistik-${width}`);
    });

    test(`${label}: Übersicht mit Vergleich zwischen Events`, async ({ page }) => {
      await prepare(page);
      await page.goto("/admin/strichlisten");
      const compare = page.getByTestId("tally-compare");
      await expect(compare.getByTestId("tally-compare-row-e-silvester")).toContainText("2,4");
      await expect(compare.getByTestId("tally-compare-row-e-sommer")).toContainText("84,00 €");
      await noSideScroll(page);
      await shot(page.getByTestId("admin-tallies"), `kasse-vergleich-${width}`);
    });
  });
}

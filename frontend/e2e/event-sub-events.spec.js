const { test, expect } = require("@playwright/test");

/**
 * Unter-Events (#2663) bei 390 und 1440 px:
 * - Messe-Seite als Mitglied: Kasten „Dazu gehört“ mit Schild „Nur Vereinsmitglieder“, Titel, Zeit, Ort und Link.
 * - Dieselbe Seite anonym: kein Kasten, kein Titel (der Server schickt nichts).
 * - LAN-Seite: Rückverweis „Teil von …“.
 * - Verwaltung: Auswahl „Gehört zu Event“ mit Suche; Speichern schickt nur parent_event_id.
 * Die API ist nachgestellt, die Uhr steht fest. Namen sind erfunden. Mit SHOT_DIR legt der Lauf Bildschirmfotos dort ab.
 */

const WIDTHS = [["handy", 390, 844], ["pc", 1440, 900]];

test.use({ timezoneId: "Europe/Vienna", locale: "de-AT" });

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const PAGE_BASE = { registrations: [], sponsors: [], albums: [], news: [], f1_challenges: [], partners: [], tournaments: [], own_registration: null };
const SUB = {
  id: "ev-lan", slug: "aussteller-lan-2027", name: "Aussteller-LAN nach der Frühjahrsmesse", visibility: "members", status: "registration_open",
  start_date: "2027-04-11T16:00:00+00:00", end_date: "2027-04-12T08:00:00+00:00", location: "Vereinsheim Kellerraum", city: "Telfs",
};
const MESSE = {
  ...PAGE_BASE, id: "ev-messe", slug: "tiroler-fruehjahrsmesse-2027", name: "Tiroler Frühjahrsmesse 2027", status: "scheduled", visibility: "public",
  event_type: "expo", start_date: "2027-04-09T07:00:00+00:00", end_date: "2027-04-11T15:00:00+00:00", location: "Messe Innsbruck", city: "Innsbruck",
  public_phase: { state: "upcoming", label: "Bald" },
  description: "Wir sind mit Stand, Turnier und Konsolen auf der Messe.",
};
const LAN = {
  ...PAGE_BASE, ...SUB, event_type: "lan_party", description: "Die LAN für alle, die am Stand mitgeholfen haben.",
  public_phase: { state: "registration_open", label: "Anmeldung offen" },
  parent_event: { id: "ev-messe", slug: MESSE.slug, name: MESSE.name },
};
const MEMBER = { id: "user-1", email: "mitglied@example.test", display_name: "Testmitglied", username: "testmitglied", role: "user", is_club_member: true };

async function base(page) {
  await page.clock.setFixedTime(new Date("2027-03-20T10:00:00+00:00"));
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
}

async function shot(target, name) {
  const dir = process.env.SHOT_DIR;
  if (dir) await target.screenshot({ path: `${dir}/${name}.png`, fullPage: false });
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

async function mockPublic(page, { member }) {
  await base(page);
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === `/api/events/${MESSE.slug}`) return route.fulfill(json(member ? { ...MESSE, sub_events: [SUB] } : MESSE));
    if (path === `/api/events/${LAN.slug}`) return route.fulfill(json(LAN));
    if (path.endsWith("/friends")) return route.fulfill(json({ sharing: true, hint: false, friends: [] }));
    if (path.endsWith("/notices")) return route.fulfill(json([]));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/auth/me") return route.fulfill(member ? json(MEMBER) : json({ detail: "anonym" }, 401));
    return route.abort();
  });
}

const ADMIN_LAN = { ...LAN, parent_event: null, parent_event_id: null, sub_events: [], active_registration_count: 0 };
const LIST = [
  { id: "ev-lan", name: SUB.name, status: "registration_open" },
  { id: "ev-messe", name: MESSE.name, slug: MESSE.slug, status: "scheduled", start_date: MESSE.start_date },
  { id: "ev-herbst", name: "Herbst-LAN im Vereinsheim", status: "scheduled", start_date: "2027-10-02T15:00:00+00:00" },
  { id: "ev-kind", name: "Schon ein Unter-Event", status: "scheduled", parent_event_id: "ev-herbst" },
  { id: "ev-grill", name: "Grillabend", status: "draft", start_date: "2027-06-19T16:00:00+00:00" },
  { id: "ev-weih", name: "Weihnachtsfeier", status: "scheduled", start_date: "2027-12-18T17:00:00+00:00" },
  { id: "ev-silv", name: "Silvester im Vereinsheim", status: "scheduled", start_date: "2027-12-31T17:00:00+00:00" },
];

async function mockAdmin(page, patches) {
  await base(page);
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/auth/me") {
      return route.fulfill(json({ id: "admin-1", email: "leitung@example.test", display_name: "Leitung", username: "leitung", role: "tournament_admin",
        is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true }));
    }
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/events/meta") {
      return route.fulfill(json({ types: [{ k: "general", l: "Allgemein" }, { k: "lan_party", l: "LAN-Party" }], statuses: [{ k: "registration_open", l: "Anmeldung offen" }],
        visibilities: [{ k: "public", l: "Öffentlich" }, { k: "members", l: "Nur Vereinsmitglieder" }] }));
    }
    if (path === "/api/admin/events/ev-lan") return route.fulfill(json(ADMIN_LAN));
    if (path === "/api/events/ev-lan" && request.method() === "PATCH") {
      patches.push(request.postDataJSON());
      return route.fulfill(json({ ...ADMIN_LAN, parent_event_id: "ev-messe" }));
    }
    if (path === "/api/events/ev-lan/program") return route.fulfill(json({ event: { id: "ev-lan", name: SUB.name }, tournaments: [], fastlaps: [], candidates: { tournaments: [], fastlaps: [] }, defaults: {}, sponsors: { items: [], own_choice: false } }));
    if (path === "/api/events") return route.fulfill(json(LIST));
    if (path.startsWith("/api/partners") || path.startsWith("/api/access-links")) return route.fulfill(json([]));
    if (path.startsWith("/api/feedback/")) return route.fulfill(json({ count: 0, items: [] }));
    return route.fulfill(json({}));
  });
}

test.describe("Unter-Events", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");

  for (const [label, width, height] of WIDTHS) {
    test(`Messe-Seite als Mitglied bei ${width} px (${label}): Kasten „Dazu gehört“`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await mockPublic(page, { member: true });
      await page.goto(`/events/${MESSE.slug}`);
      const box = page.getByTestId("event-sub-events");
      await expect(box).toContainText("Dazu gehört");
      const row = page.getByTestId(`event-sub-event-${SUB.slug}`);
      await expect(row).toContainText(SUB.name);
      await expect(row).toContainText("Nur Vereinsmitglieder");
      await expect(row).toContainText("Vereinsheim Kellerraum, Telfs");
      await expect(row.getByRole("link")).toHaveAttribute("href", `/events/${SUB.slug}`);
      // Nichts abgeschnitten: Zeile so breit wie der Kasten, keine Seitwärts-Leiste.
      const fits = await row.evaluate((node) => node.scrollWidth <= node.clientWidth + 1);
      expect(fits).toBe(true);
      await noSideScroll(page);
      await box.scrollIntoViewIfNeeded();
      // Die Zeilen steigen beim ersten Sichtbarwerden auf (StaggerIn) - fotografiert wird der ruhige Endstand.
      await expect(box.locator("[data-stagger]")).toHaveAttribute("data-stagger", "done");
      await shot(page, `messe-mitglied-${width}`);
    });

    test(`Messe-Seite anonym bei ${width} px (${label}): kein Kasten`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await mockPublic(page, { member: false });
      await page.goto(`/events/${MESSE.slug}`);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(MESSE.name);
      await expect(page.getByTestId("event-sub-events")).toHaveCount(0);
      await expect(page.getByText(SUB.name)).toHaveCount(0);
      await noSideScroll(page);
      await shot(page, `messe-anonym-${width}`);
    });

    test(`LAN-Seite bei ${width} px (${label}): „Teil von …“`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await mockPublic(page, { member: true });
      await page.goto(`/events/${LAN.slug}`);
      const back = page.getByTestId("event-part-of");
      await expect(back).toContainText(`Teil von ${MESSE.name}`);
      await expect(page.getByTestId("event-part-of-link")).toHaveAttribute("href", `/events/${MESSE.slug}`);
      await noSideScroll(page);
      await shot(page, `lan-teil-von-${width}`);
    });

    test(`Verwaltung bei ${width} px (${label}): Auswahl „Gehört zu Event“`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      const patches = [];
      await mockAdmin(page, patches);
      await page.goto("/admin/events/ev-lan");
      const section = page.getByTestId("event-parent");
      await expect(section.getByTestId("event-parent-option-ev-messe")).toBeVisible();
      await expect(section.getByTestId("event-parent-option-ev-lan")).toHaveCount(0);
      await expect(section.getByTestId("event-parent-option-ev-kind")).toHaveCount(0);
      await section.getByTestId("event-parent-search").fill("messe");
      await section.getByTestId("event-parent-option-ev-messe").click();
      await expect(section.getByTestId("event-parent-current")).toContainText(`Gehört zu ${MESSE.name}`);
      await noSideScroll(page);
      await page.getByTestId("event-section-parent").scrollIntoViewIfNeeded();
      await shot(page, `verwaltung-auswahl-${width}`);
      await page.getByTestId("event-save").click();
      await expect.poll(() => patches.length).toBe(1);
      expect(patches[0]).toEqual({ parent_event_id: "ev-messe" });
    });
  }
});

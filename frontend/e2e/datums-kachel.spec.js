const { test, expect } = require("@playwright/test");

// Datums-Kachel (#1318): Startseite („Nächste Termine“) und Kalender bei 390, 768, 1440 und 2560 px. Die Kachel steht
// links in der Zeile, 52 px breit (im Kalender „Als Nächstes“ ab 1024 px 64 px), der Kopf trägt die Farbe der Art und
// besteht den Kontrast (axe color-contrast). Kein Querlauf. Die API ist nachgestellt, die Uhr steht fest:
// Mittwoch, 2. Dezember 2026, 11:00 in Wien. Bilder hängen am Test (und in SHOT_DIR, wenn gesetzt).

const SHOTS = process.env.SHOT_DIR || "";
const WIDTHS = [390, 768, 1440, 2560];
const NOW = new Date("2026-12-02T10:00:00+00:00");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
// Die dunklen Fassungen je Art (docs/category-colors.json, kindsDark) als rgb() - so meldet sie der Browser.
const HEAD = { event: "rgb(118, 85, 204)", tournament: "rgb(28, 109, 148)", fastlap: "rgb(14, 127, 115)" };

const TODAY_CUP = { id: "t-heute", slug: "heute-cup", title: "Abend-Cup", start_date: "2026-12-02T18:30:00+00:00", status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" }, max_participants: 8, participant_count: 2 };
const WINTER_CUP = { id: "t-cup", slug: "winter-cup", title: "Winter-Cup", start_date: "2026-12-12T18:00:00+00:00", status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" }, max_participants: 16, participant_count: 5 };
const LAP = { id: "f-lap", slug: "winter-lap", title: "Winter-Lap", start_date: "2026-12-05T09:00:00+00:00", status: "scheduled",
  public_phase: { state: "scheduled", label: "Bald" } };
const LAN = { id: "e-lan", slug: "winter-lan", name: "Winter-LAN", title: "Winter-LAN", start_date: "2026-11-30T09:00:00+00:00",
  end_date: "2026-12-02T20:00:00+00:00", status: "scheduled", location: "Vereinsheim",
  schedule: { multi_day: true, label: "3 Tage · Mo 30. November – Mi 2. Dezember" } };
const HOME = {
  has_live: false,
  live: { events: [], tournaments: [], challenges: [] },
  today: { events: [], tournaments: [TODAY_CUP], challenges: [] },
  soon: { events: [LAN], tournaments: [], challenges: [LAP] },
  upcoming: { events: [], tournaments: [WINTER_CUP], challenges: [] },
  news: [], featured_news: [], stats: {}, club_numbers: {},
};
const CALENDAR = [
  { id: "t-cup", kind: "tournament", slug: "winter-cup", title: "Winter-Cup", start: "2026-12-12T19:00:00+01:00", end: null, status: "registration_open",
    phase: { label: "Anmeldung offen", state: "registration_open" }, location: "Mario Kart 8", path: "/tournaments/winter-cup", visibility: "public", mine: false, marker: null },
  { id: "f-lap", kind: "fastlap", slug: "winter-lap", title: "Winter-Lap", start: "2026-12-05T10:00:00+01:00", end: null, status: "scheduled",
    phase: null, location: "Vereinsheim", path: "/fastlap/winter-lap", visibility: "public", mine: false, marker: null },
  ...[30, 1, 2].map((day, index) => ({
    id: `e-lan-tag-${index + 1}`, kind: "event", slug: "lan", title: `Winter-LAN – Tag ${index + 1}/3`,
    start: `2026-${index ? "12" : "11"}-${String(day).padStart(2, "0")}T10:00:00+01:00`, end: `2026-${index ? "12" : "11"}-${String(day).padStart(2, "0")}T22:00:00+01:00`,
    status: "scheduled", phase: null, location: "Vereinsheim", path: "/events/lan", visibility: "public", mine: false, marker: "event_day", event_id: "e-lan", event_name: "Winter-LAN",
  })),
];

async function mockApi(page, view) {
  // Ohne Einblenden: axe misst sonst die halb durchsichtige Fläche mitten in der Bewegung.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.clock.install({ time: NOW });
  await page.addInitScript((calendarView) => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
    if (calendarView) window.localStorage.setItem("tls_calendar_view", calendarView);
  }, view || "");
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/me") return route.fulfill(json({ detail: "anonym" }, 401));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/home/state") return route.fulfill(json(HOME));
    if (path === "/api/calendar") return route.fulfill(json({ items: CALENDAR, signed_in: false, feed_path: "/api/calendar/feed.ics" }));
    return route.fulfill(json([]));
  });
}

/** Kontrast der Kachel-Köpfe nach WCAG AA (axe color-contrast) - nur die Kacheln. */
async function headContrast(page) {
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  return page.evaluate(async () => {
    const result = await window.axe.run({ include: [[".tls-date-tile"]] }, { runOnly: { type: "rule", values: ["color-contrast"] } });
    return { violations: result.violations.flatMap((violation) => violation.nodes.map((node) => `${node.target.join(" ")} – ${node.any.map((check) => check.message).join(" ")}`)), passes: result.passes.length, incomplete: result.incomplete.flatMap((entry) => entry.nodes.map((node) => `${node.target.join(" ")} – ${node.any.map((check) => check.message).join(" ")}`)) };
  });
}

async function tileBox(tile) {
  return tile.evaluate((node) => {
    const box = node.getBoundingClientRect();
    const row = node.closest("a").getBoundingClientRect();
    return { width: Math.round(box.width), left: Math.round(box.left - row.left), head: getComputedStyle(node.querySelector(".tls-date-tile__head")).backgroundColor };
  });
}

test.describe("Datums-Kachel", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");

  for (const width of WIDTHS) {
    test(`Startseite und Kalender bei ${width} px`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: width < 768 ? 844 : 1000 });
      await mockApi(page);

      await page.goto("/");
      const next = page.getByTestId("home-next-up");
      await expect(next).toBeVisible();
      const cases = [
        ["tournament-heute-cup", "tournament", ["heute", "2", "Dez"]],
        ["event-winter-lan", "event", ["heute", "30.–2.", "Nov–Dez"]],
        ["fastlap-winter-lap", "fastlap", ["Sa", "5", "Dez"]],
        ["tournament-winter-cup", "tournament", ["Sa", "12", "Dez"]],
      ];
      for (const [key, kind, [head, day, month]] of cases) {
        const tile = next.getByTestId(`home-next-tile-${key}`);
        await expect(tile.locator(".tls-date-tile__head")).toHaveText(head);
        await expect(tile.locator(".tls-date-tile__day")).toHaveText(day);
        await expect(tile.locator(".tls-date-tile__month")).toHaveText(month);
        const box = await tileBox(tile);
        expect(box.width, key).toBe(52);
        expect(box.left, `${key}: links in der Zeile`).toBeLessThanOrEqual(12);
        expect(box.head, key).toBe(HEAD[kind]);
      }
      // Der Tag „30.–2.“ passt in die Kachel, nichts ragt hinaus.
      const clipped = await next.locator(".tls-date-tile__day, .tls-date-tile__month, .tls-date-tile__head").evaluateAll((nodes) => nodes.filter((node) => node.scrollWidth > node.clientWidth + 1).map((node) => node.textContent));
      expect(clipped).toEqual([]);
      // axe misst nur, was im Bild ist - erst hinscrollen.
      await next.scrollIntoViewIfNeeded();
      const homeContrast = await headContrast(page);
      expect(homeContrast.violations).toEqual([]);
      expect(homeContrast.passes, homeContrast.incomplete.join("\n")).toBeGreaterThan(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
      const homeShot = await next.screenshot();
      await testInfo.attach(`startseite-${width}.png`, { body: homeShot, contentType: "image/png" });
      if (SHOTS) await next.screenshot({ path: `${SHOTS}/kachel-start-${width}.png` });

      // Kalender: am Handy die Liste (52 px), ab Tablet der Monat mit „Als Nächstes“ (ab 1024 px 64 px).
      await page.goto("/calendar");
      const phone = width < 768;
      const scope = page.getByTestId(phone ? "calendar-list" : "calendar-upcoming");
      await expect(scope).toBeVisible();
      const lan = scope.getByTestId("calendar-tile-event-e-lan");
      await expect(lan.locator(".tls-date-tile__head")).toHaveText("heute");
      await expect(lan.locator(".tls-date-tile__day")).toHaveText("30.–2.");
      await expect(lan).toContainText("Montag, 30. November bis Mittwoch, 2. Dezember");
      const lanBox = await tileBox(lan);
      expect(lanBox.width).toBe(!phone && width >= 1024 ? 64 : 52);
      expect(lanBox.head).toBe(HEAD.event);
      const lapBox = await tileBox(scope.getByTestId("calendar-tile-fastlap-f-lap"));
      expect(lapBox.head).toBe(HEAD.fastlap);
      await expect(scope.getByTestId("calendar-item-tournament-t-cup")).toContainText("19:00");
      await lan.scrollIntoViewIfNeeded();
      const calendarContrast = await headContrast(page);
      expect(calendarContrast.violations).toEqual([]);
      expect(calendarContrast.passes).toBeGreaterThan(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
      await testInfo.attach(`kalender-${width}.png`, { body: await scope.screenshot(), contentType: "image/png" });
      if (SHOTS) await scope.screenshot({ path: `${SHOTS}/kachel-kalender-${width}.png` });
    });
  }
});

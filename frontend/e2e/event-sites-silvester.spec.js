const { test, expect } = require("@playwright/test");

// Pläne A/B/C je Standort (#2636) am Beispiel Silvester, bei 390 und 1440 px:
// - Event-Seite vorher: Ablauf mit Rodeln (Plan A · noch offen, Abstimmung beim Standort) und Party (fix); Anmeldung „komme nur zur Party“.
// - Event-Seite nachher: Rodeln abgesagt, durchgestrichen mit Grund, die Zeit des Events beginnt mit der Party.
// - Verwaltung: Standorte mit Plänen und Zahl je Standort, Plan absagen mit Grund, Vorschau und anpassbarem Text.
// Die API ist nachgestellt (nichts wird echt verschickt), die Uhr steht fest; Namen sind erfunden. Mit SHOT_DIR legt der Lauf
// Bildschirmfotos dort ab (nicht im Repo).

test.use({ timezoneId: "Europe/Vienna" });

const NOW = new Date("2026-12-20T09:00:00Z");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const plan = (key, index, name, extra = {}) => ({
  key, index, letter: "ABC"[index], label: `Plan ${"ABC"[index]}`, name, address: "", postal_code: "6410", city: "Telfs", country: "Österreich", note: "",
  start_date: null, end_date: null, door_time: null, own_time: false, address_line: `6410 Telfs, Österreich`, map_query: "6410 Telfs",
  status: "open", cancelled: false, cancel_reason: "", current: false, chosen: false, ...extra,
});
const PLANS = [
  plan("plan-a", 0, "Rodelbahn Hochegg", { address: "Hocheggweg 1", address_line: "Hocheggweg 1, 6410 Telfs, Österreich", note: "Treffpunkt Parkplatz", current: true }),
  plan("plan-b", 1, "Rodelbahn Gaisalm", { address: "Gaisweg 5", address_line: "Gaisweg 5, 6410 Telfs, Österreich" }),
  plan("plan-c", 2, "Rodelbahn Kühtai", { city: "Kühtai", address_line: "6183 Kühtai, Österreich", start_date: "2026-12-31T14:00:00+00:00", end_date: "2026-12-31T17:00:00+00:00", own_time: true }),
];
const RODELN = {
  key: "rodeln", name: "Rodeln", label: "Rodeln", order: 0, note: "", max_participants: null, place_name: "Rodelbahn Hochegg",
  address: "Hocheggweg 1", postal_code: "6410", city: "Telfs", country: "Österreich", address_line: "Hocheggweg 1, 6410 Telfs, Österreich", map_query: "Hocheggweg 1, 6410 Telfs",
  start_date: "2026-12-31T13:00:00+00:00", end_date: "2026-12-31T16:00:00+00:00", door_time: "2026-12-31T12:30:00+00:00", own_time: true,
  status: "active", cancelled: false, cancel_reason: "", has_plans: true, plans: PLANS, current_plan: "plan-a", decided: false, chosen_by: null, poll_id: "p-rodeln",
};
const PARTY = {
  key: "party", name: "Silvesterparty", label: "Silvesterparty", order: 1, note: "Im Vereinsheim, Dresscode: Glitzer", max_participants: 60, place_name: "Silvesterparty",
  address: "Dorfstraße 1", postal_code: "6410", city: "Telfs", country: "Österreich", address_line: "Dorfstraße 1, 6410 Telfs, Österreich", map_query: "Dorfstraße 1, 6410 Telfs",
  start_date: "2026-12-31T18:00:00+00:00", end_date: "2027-01-01T01:00:00+00:00", door_time: "2026-12-31T17:30:00+00:00", own_time: true,
  status: "active", cancelled: false, cancel_reason: "", has_plans: false, plans: [], current_plan: null, decided: true, chosen_by: null, poll_id: null,
};
const OWN_RIGHT = { right_id: "user:u1", for: "self", name: "", state: "open", choices: [], option: "", option_label: "", can_use: true };
const SITE_POLL = {
  id: "p-rodeln", question: "Rodeln: welcher Plan?", location_key: "rodeln", max_choices: 1, multiple: false, status: "open", status_label: "offen",
  options: PLANS.map((item) => ({ code: item.key, label: `${item.label}: ${item.name}` })), cancelled_options: [],
  closes_at: "2026-12-28T17:00:00+00:00", closed_at: null, results_visibility: "live", voters: "registered",
  rights: [OWN_RIGHT], can_vote: true, reason: null, reason_text: "", result_hidden: false,
  result: { outcome: "winner", outcome_label: "Mehrheit", valid: 5, winner: "plan-a", winner_label: "Plan A: Rodelbahn Hochegg",
    counts: [{ code: "plan-a", label: "Plan A: Rodelbahn Hochegg", count: 3 }, { code: "plan-b", label: "Plan B: Rodelbahn Gaisalm", count: 1 }, { code: "plan-c", label: "Plan C: Rodelbahn Kühtai", count: 1 }] },
};
const BEFORE = {
  id: "e-silvester", slug: "silvester", name: "Silvester 2026", status: "registration_open", visibility: "public", event_type: "general",
  start_date: "2026-12-31T13:00:00+00:00", end_date: "2027-01-01T01:00:00+00:00", door_time: "2026-12-31T12:30:00+00:00", show_map: false,
  location: "Rodelbahn Hochegg", address: "Hocheggweg 1", postal_code: "6410", city: "Telfs", country: "Österreich",
  locations: [RODELN, PARTY], has_registration: true, allow_companions: false, max_participants: 60,
  public_phase: { state: "registration_open", label: "Anmeldung offen" },
  registration_summary: { registered_count: 12, waitlist_count: 0, reserved_seats: 14, companion_count: 2, spots_left: 46 },
  registrations: [], sponsors: [], albums: [], news: [], f1_challenges: [], partners: [], tournaments: [], place_plan: null, place_plans: [],
  polls: [SITE_POLL],
};
const CANCELLED = (item) => ({ ...item, status: "cancelled", cancelled: true, cancel_reason: "zu wenig Schnee", current: false });
const AFTER = {
  ...BEFORE, start_date: "2026-12-31T18:00:00+00:00", door_time: "2026-12-31T17:30:00+00:00", location: "Silvesterparty", address: "Dorfstraße 1",
  locations: [{ ...RODELN, status: "cancelled", cancelled: true, cancel_reason: "Alle Pläne abgesagt: zu wenig Schnee", plans: PLANS.map(CANCELLED), current_plan: null, poll_id: "p-rodeln" }, PARTY],
  polls: [{ ...SITE_POLL, status: "closed", can_vote: false }],
};
const USER = { id: "u1", username: "testperson", display_name: "Testperson", role: "player", roles: ["player"], areas: [] };
const ADMIN = { id: "admin-1", email: "admin@example.test", display_name: "Leitung", username: "leitung", role: "tournament_admin",
  is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true };

async function consent(page) {
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
}

async function mockPublic(page, event, registrations = []) {
  await consent(page);
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/events/silvester") return route.fulfill(json(event));
    if (path === "/api/events/e-silvester/registrations" && request.method() === "POST") {
      registrations.push(request.postDataJSON());
      return route.fulfill(json({ id: "r1", status: "registered", seat_count: 1, companion_count: 0, skipped_locations: ["rodeln"], can_cancel: true, can_edit: true }));
    }
    if (path === "/api/events/silvester/friends") return route.fulfill(json({ sharing: true, hint: false, friends: [] }));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/auth/me") return route.fulfill(json(USER));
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

for (const [label, width, height] of [["handy", 390, 844], ["pc", 1440, 900]]) {
  test.describe(`${label} (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(Boolean(isMobile) && width > 768, "das Handy-Projekt prüft die Handy-Breite");
      await page.setViewportSize({ width, height });
    });

    test("Event-Seite vorher: Ablauf mit offenem Plan und Abstimmung, Anmeldung nur zur Party", async ({ page }) => {
      const registrations = [];
      await mockPublic(page, BEFORE, registrations);
      await page.goto("/events/silvester");
      const sites = page.getByTestId("event-sites");
      const rodeln = sites.getByTestId("event-site-rodeln");
      await expect(rodeln.getByTestId("event-site-rodeln-state")).toContainText("Plan A · noch offen");
      await expect(rodeln.getByTestId("event-site-rodeln-time")).toContainText("14:00 – 17:00");
      await expect(rodeln.getByTestId("event-site-rodeln-plan-plan-a")).toHaveAttribute("data-current", "1");
      await expect(rodeln.getByTestId("event-poll-p-rodeln")).toBeVisible();
      await expect(sites.getByTestId("event-site-party")).toContainText("Silvesterparty");
      // Die Abstimmung über die Rodel-Pläne steht beim Standort, nicht noch einmal unter „Abstimmungen“.
      await expect(page.getByTestId("event-polls")).toHaveCount(0);
      await expect(page.getByTestId("event-facts-when")).toContainText("14:00");
      await noSideScroll(page);
      await shot(sites, `ablauf-vorher-${width}`);

      const form = page.getByTestId("event-register-form");
      const choice = form.getByTestId("event-register-sites");
      await expect(choice).toContainText("Wo bist du dabei?");
      await choice.getByTestId("event-register-sites-rodeln").uncheck();
      await expect(choice.getByTestId("event-register-sites-party")).toBeDisabled();
      await noSideScroll(page);
      await shot(form, `anmeldung-nur-party-${width}`);
      await form.getByTestId("event-register-submit").click();
      await expect.poll(() => registrations.length).toBe(1);
      expect(registrations[0]).toMatchObject({ skipped_locations: ["rodeln"] });
    });

    test("Event-Seite nachher: Rodeln fällt aus, die Zeit beginnt mit der Party", async ({ page }) => {
      await mockPublic(page, { ...AFTER, own_registration: { id: "r1", status: "registered", seat_count: 1, companion_count: 0, skipped_locations: [], can_cancel: true } });
      await page.goto("/events/silvester");
      const rodeln = page.getByTestId("event-site-rodeln");
      await expect(rodeln).toHaveAttribute("data-cancelled", "1");
      await expect(rodeln.getByTestId("event-site-rodeln-state")).toContainText("Fällt aus");
      await expect(rodeln.getByTestId("event-site-rodeln-reason")).toHaveText("Fällt aus: zu wenig Schnee");
      await expect(rodeln.getByTestId("event-poll-p-rodeln")).toHaveCount(0);
      await expect(page.getByTestId("event-facts-when")).toContainText("19:00");
      await expect(page.getByTestId("event-facts-where")).toContainText("Silvesterparty");
      await expect(page.getByTestId("event-location-count")).toHaveCount(0);
      await noSideScroll(page);
      await shot(page.getByTestId("event-sites"), `ablauf-nachher-${width}`);
    });

    test("Verwaltung: Standorte mit Plänen, Plan absagen mit Vorschau und eigenem Text", async ({ page }) => {
      const actions = [];
      let state = "before";
      await consent(page);
      const raw = (item) => ({ ...item, plans: item.plans.map(({ key, name, address, postal_code, city, country, note, start_date, end_date, door_time, status, cancel_reason }) => ({
        key, name, address, postal_code, city, country, note, start_date, end_date, door_time, status, cancel_reason })) });
      // Zwei Pläne sind schon abgesagt; jetzt fällt der letzte - und mit ihm das Rodeln.
      const two = (item) => (item.key === "plan-c" ? { ...item, current: true } : CANCELLED(item));
      const prepared = { ...BEFORE, locations: [{ ...RODELN, plans: PLANS.map(two), current_plan: "plan-c" }, PARTY] };
      const adminEvent = () => {
        const source = state === "before" ? prepared : AFTER;
        return { ...source, active_registration_count: 12, site_round: state === "before" ? 3 : 4, locations: source.locations.map(raw),
          // Nachher ist die Zeit abgeleitet (Review #2636): die Maske zeigt die geplante mit Hinweis.
          ...(state === "after" ? { planned_times: { start_date: BEFORE.start_date, end_date: BEFORE.end_date, door_time: BEFORE.door_time } } : {}),
          sites: source.locations.map((item) => ({ ...item, attendance: item.key === "rodeln" ? { registrations: 9, people: 10, waitlist: 0 } : { registrations: 12, people: 14, waitlist: 0 } })) };
      };
      await page.route("**/api/**", async (route) => {
        const request = route.request();
        const path = new URL(request.url()).pathname;
        if (path === "/api/auth/me") return route.fulfill(json(ADMIN));
        if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
        if (path === "/api/events/meta") return route.fulfill(json({ types: [{ k: "general", l: "Allgemein" }], statuses: [{ k: "registration_open", l: "Anmeldung offen" }],
          visibilities: [{ k: "public", l: "Öffentlich", short: "Alle" }] }));
        if (path === "/api/admin/events/e-silvester") return route.fulfill(json(adminEvent()));
        if (path === "/api/admin/events/e-silvester/polls") return route.fulfill(json([{ ...SITE_POLL, voters_count: 5, eligible_count: 9, site_poll: true, place_plan_poll: false }]));
        if (path === "/api/admin/events/e-silvester/sites/action") {
          const body = request.postDataJSON();
          actions.push(body);
          if (body.dry_run) {
            return route.fulfill(json({ preview: true, must_notify: true, can_notify: true, recipients: 12, voters: 0, dropped: true, reopened: false, site: "Rodeln", round: 3,
              only_here: 2, hint: "", minimum_problem: "",
              message: "Rodeln fällt aus: zu wenig Schnee. Wir starten am Do 31. Dezember · 19:00 – Silvesterparty, Dorfstraße 1, 6410 Telfs, Österreich.",
              changes: { time_changed: true, place_changed: true, start_before: BEFORE.start_date, start_after: AFTER.start_date, where_after: "Silvesterparty, Dorfstraße 1, 6410 Telfs, Österreich" } }));
          }
          state = "after";
          return route.fulfill(json({ changed: true, dropped: true, notice: { notified: 12 }, revote: null, votes_removed: 0, sites: AFTER.locations, site_round: 4 }));
        }
        if (path === "/api/events/e-silvester/program") return route.fulfill(json({ event: { id: "e-silvester" }, tournaments: [], fastlaps: [], candidates: { tournaments: [], fastlaps: [] }, defaults: {}, sponsors: { items: [], own_choice: false } }));
        if (path.startsWith("/api/feedback/")) return route.fulfill(json({ count: 0, items: [] }));
        if (path.startsWith("/api/access-links")) return route.fulfill(json([]));
        if (path.startsWith("/api/admin/events/e-silvester/tally")) return route.fulfill(json({ enabled: false, drinks: [], terminals: [], people: [] }));
        if (path === "/api/partners") return route.fulfill(json([]));
        return route.abort();
      });
      await page.goto("/admin/events/e-silvester");
      const list = page.getByTestId("event-locations");
      await expect(list.getByTestId("event-location-0-attendance")).toContainText("10 Personen");
      await expect(list.getByTestId("event-location-1-attendance")).toContainText("14 Personen");
      await expect(list.getByTestId("event-location-0-plan-0-state")).toContainText("Abgesagt");
      await expect(list.getByTestId("event-location-0-plan-2-state")).toContainText("Gilt, noch offen");
      await expect(page.getByTestId("event-poll-admin-p-rodeln-site")).toContainText("Pläne von Rodeln");
      await noSideScroll(page);
      await shot(list, `verwaltung-standorte-${width}`);

      await list.getByTestId("event-location-0-plan-2-cancel").click();
      const sheet = page.getByTestId("event-site-action-sheet");
      await sheet.getByTestId("event-site-action-reason").fill("zu wenig Schnee");
      await sheet.getByTestId("event-site-action-confirm").click();
      await expect(sheet.getByTestId("event-site-action-changes")).toContainText("Rodeln fällt weg.");
      await expect(sheet.getByTestId("event-site-action-must")).toContainText("die 12 Angemeldeten");
      await expect(sheet.getByTestId("event-site-action-only-here")).toContainText("2 Personen kommen nur zu diesem Standort");
      const message = sheet.getByTestId("event-site-action-message");
      await expect(message).toHaveValue(/Rodeln fällt aus: zu wenig Schnee\./);
      await message.fill("Rodeln fällt aus, wir starten um 19 Uhr im Vereinsheim.");
      await noSideScroll(page);
      await shot(sheet, `absagen-dialog-${width}`);
      await sheet.getByTestId("event-site-action-confirm").click();
      await expect.poll(() => actions.length).toBe(2);
      expect(actions[0]).toMatchObject({ action: "cancel_plan", location_key: "rodeln", plan_key: "plan-c", reason: "zu wenig Schnee", dry_run: true });
      expect(actions[1]).toEqual({ action: "cancel_plan", location_key: "rodeln", plan_key: "plan-c", reason: "zu wenig Schnee",
        message: "Rodeln fällt aus, wir starten um 19 Uhr im Vereinsheim.", notify: true, expected_round: 3 });
      await expect(page.getByTestId("event-location-0-cancelled")).toContainText("Fällt aus");
      await expect(page.getByTestId("event-location-0-reopen")).toBeVisible();
      // Die Maske nach dem Nachrücken: Hinweis, und die Felder sind die geplante Zeit.
      const note = page.getByTestId("event-times-derived");
      await expect(note).toContainText("Rodeln abgesagt");
      await expect(page.getByTestId("event-start")).toHaveValue("2026-12-31T14:00");
      await page.mouse.move(0, 0);
      await noSideScroll(page);
      await shot(note.locator(".."), `maske-abgeleitete-zeit-${width}`);
    });

    test("Event-Seite: die Abstimmung hat Plan C entschieden – eigene Uhrzeit, Zeit rückt nach", async ({ page }) => {
      const decided = {
        ...BEFORE, start_date: "2026-12-31T14:00:00+00:00", location: "Rodelbahn Kühtai",
        locations: [{ ...RODELN, decided: true, chosen_by: "poll", current_plan: "plan-c", place_name: "Rodelbahn Kühtai", address_line: "6183 Kühtai, Österreich",
          start_date: "2026-12-31T14:00:00+00:00", end_date: "2026-12-31T17:00:00+00:00",
          plans: PLANS.map((item) => ({ ...item, current: item.key === "plan-c", chosen: item.key === "plan-c" })) }, PARTY],
        polls: [{ ...SITE_POLL, status: "closed", can_vote: false, rights: [{ ...OWN_RIGHT, state: "used", choices: ["plan-c"] }],
          result: { ...SITE_POLL.result, winner: "plan-c", winner_label: "Plan C: Rodelbahn Kühtai",
            counts: [{ code: "plan-a", label: "Plan A: Rodelbahn Hochegg", count: 1 }, { code: "plan-b", label: "Plan B: Rodelbahn Gaisalm", count: 1 },
              { code: "plan-c", label: "Plan C: Rodelbahn Kühtai", count: 3 }] } }],
      };
      await mockPublic(page, { ...decided, own_registration: { id: "r1", status: "registered", seat_count: 1, companion_count: 0, skipped_locations: [], can_cancel: true } });
      await page.goto("/events/silvester");
      const rodeln = page.getByTestId("event-site-rodeln");
      await expect(rodeln.getByTestId("event-site-rodeln-state")).toContainText("Plan C gilt (abgestimmt)");
      await expect(rodeln.getByTestId("event-site-rodeln-time")).toContainText("15:00 – 18:00");
      await expect(page.getByTestId("event-facts-when")).toContainText("15:00");
      await noSideScroll(page);
      await shot(rodeln, `abstimmung-entschieden-${width}`);
    });
  });
}

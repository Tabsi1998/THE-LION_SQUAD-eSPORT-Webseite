const { test, expect } = require("@playwright/test");

// Dienstplan, Stufe 4, Teil 3 (#2635): Die Ansprechperson der Bar hält unter /events/<slug>/dienst/geleistet fest, wer da war - einzeln
// und mit geänderter Zeit. Der Server ist nachgestellt; Namen sind erfunden. Feste Uhr nach dem Event. Mit SHOTS_DIR Bildschirmfotos.

const NOW = new Date("2026-12-13T10:00:00Z");
const DATE = "2026-12-12";
const DAY = { date: DATE, start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00+00:00", end_at: "2026-12-12T21:00:00+00:00", door_at: null, title: "", kind: "event" };
const CLEO = { id: "cleo-1", username: "cleo", display_name: "Cleo Rot", role: "player", areas: [] };
const WIDTHS = [[390, 844], [1440, 900]];
const at = (clock) => new Date(`${DATE}T${clock}:00+01:00`).toISOString().replace(".000Z", "+00:00");
const PEOPLE = [
  { id: "s-anna", name: "Anna Helferin mit einem sehr langen Doppelnamen", start: "10:00", end: "18:00", planned: 450 },
  { id: "s-ben", name: "Ben Theke", start: "12:00", end: "16:00", planned: 240 },
];

function view(state) {
  const shifts = PEOPLE.map((row) => {
    const mark = state[row.id] || {};
    return { id: row.id, area_id: "a-bar", kind: "duty", event_day: DATE, start_at: at(row.start), end_at: at(row.end), name: row.name,
      minutes: Math.round((Date.parse(at(row.end)) - Date.parse(at(row.start))) / 60000), planned_minutes: row.planned, can_mark: true, gone: false,
      done_state: mark.state || null, done_minutes: mark.state ? mark.minutes : null };
  });
  const people = shifts.filter((row) => row.done_state).map((row) => ({ user_id: row.id, name: row.name, done: row.done_state === "done" ? 1 : 0,
    no_show: row.done_state === "no_show" ? 1 : 0, minutes: row.done_minutes || 0 }));
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", days: [DAY] },
    roster: { published_version: 4, areas: [{ id: "a-bar", name: "Bar", color: "#B794F4" }] },
    shifts,
    done: { open: shifts.filter((row) => !row.done_state).length, minutes: people.reduce((sum, row) => sum + row.minutes, 0),
      done: people.reduce((sum, row) => sum + row.done, 0), no_show: people.reduce((sum, row) => sum + row.no_show, 0), people },
  };
}

async function noSideScroll(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
}

async function shot(page, name) {
  if (!process.env.SHOTS_DIR) return;
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png`, fullPage: true });
}

async function mockServer(page, state) {
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  const json = (body, status = 200) => (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  await page.route("**/api/**", json({}));
  for (const path of ["sponsors**", "notifications/me", "games"]) await page.route(`**/api/${path}`, json([]));
  await page.route("**/api/friends", json({ incoming: [], friends: [], outgoing: [] }));
  await page.route("**/api/auth/me", json(CLEO));
  await page.route("**/api/events/winterfest/dienst/geleistet", async (route) => {
    if (route.request().method() === "POST") {
      for (const row of route.request().postDataJSON().rows) {
        const planned = PEOPLE.find((person) => person.id === row.shift_id).planned;
        state[row.shift_id] = row.state ? { state: row.state, minutes: row.state === "no_show" ? 0 : row.minutes ?? planned } : {};
      }
    }
    await json(view(state))(route);
  });
}

for (const [width, height] of WIDTHS) {
  test(`Ansprechperson erfasst in ihrem Bereich (${width} px)`, async ({ page }) => {
    const state = {};
    await page.setViewportSize({ width, height });
    await mockServer(page, state);
    await page.goto("/events/winterfest/dienst/geleistet");
    await expect(page.getByTestId("duty-contact-title")).toHaveText("Geleistet in Bar");
    await noSideScroll(page);
    await shot(page, `ansprechperson-offen-${width}`);
    await page.getByTestId("duty-done-mark-s-anna").click();
    await expect(page.getByTestId("duty-done-state-s-anna")).toHaveText("Geleistet · 7 Std. 30 Min.");
    await page.getByTestId("duty-done-noshow-s-ben").click();
    await expect(page.getByTestId("duty-done-state-s-ben")).toHaveText("Nicht erschienen");
    await page.getByTestId("duty-done-minutes-s-anna").click();
    await page.getByTestId("duty-done-minutes-input").fill("400");
    await page.getByTestId("duty-done-minutes-submit").click();
    await expect(page.getByTestId("duty-done-state-s-anna")).toHaveText("Geleistet · 6 Std. 40 Min.");
    await noSideScroll(page);
    await shot(page, `ansprechperson-erfasst-${width}`);
  });
}

// QA TAB-314: Ohne eigenen Dienst führt „Mein Dienst“ in der Verwaltung zur Seite, und dort fehlt der Link auf „Mein Dienst“.
for (const [width, height] of WIDTHS) {
  test(`Ansprechperson ohne eigenen Dienst findet „Geleistet“ (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockServer(page, {});
    await page.route("**/api/auth/me", (route) => route.fulfill({ status: 200, contentType: "application/json",
      body: JSON.stringify({ ...CLEO, has_duty_roster: true }) }));
    await page.route("**/api/users/me/duty*", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
      assignments: [], moderation: null, lead_today: [], series: [], leagues: [], rosters: [], shift_wishes: [],
      contact_rosters: [{ kind: "contact", id: "e-1", title: "Winterfest mit einem recht langen Namen für das Wochenende", slug: "winterfest",
        url: "/events/winterfest/dienst/geleistet", areas: ["Bar", "Kassa"], starts_at: at("10:00"), open: 2, cancelled: false }],
    }) }));
    await page.goto("/admin/dienst");
    await expect(page.getByTestId("duty-contact-e-1")).toContainText("Ansprechperson für Bar, Kassa · 2 offen");
    await noSideScroll(page);
    await shot(page, `ansprechperson-mein-dienst-${width}`);
    await page.getByTestId("duty-contact-open-e-1").click();
    await expect(page.getByTestId("duty-contact-title")).toHaveText("Geleistet in Bar");
    await expect(page.getByTestId("duty-contact-my-duty")).toHaveCount(0);
  });
}

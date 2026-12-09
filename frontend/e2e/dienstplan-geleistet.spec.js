const { test, expect } = require("@playwright/test");

// Dienstplan für Helfer, Stufe 4, Teil 1 (#2635): Nach dem Event hält die Leitung im Reiter „Geleistet“ fest, wer da war und wie
// lange - einzeln, alle offenen auf einmal, Zeit ändern. Der Server ist nachgestellt (ein kleiner Stand im Test); Namen sind erfunden.
// Feste Uhr nach dem Event, damit die Texte nicht von selbst kippen. Mit SHOTS_DIR legt der Test Bildschirmfotos ab.

const NOW = new Date("2026-12-13T10:00:00Z");
const DATE = "2026-12-12";
const DAY = { date: DATE, start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00+00:00", end_at: "2026-12-12T21:00:00+00:00", door_at: null, title: "", kind: "event" };
const LEAD = { id: "lead-1", username: "lena", display_name: "Lena Leitung", role: "player", areas: ["club"], mfa_enabled: true, auth_mfa_verified: true };
const WIDTHS = [[390, 844], [1440, 900]];
const at = (clock) => new Date(`${DATE}T${clock}:00+01:00`).toISOString().replace(".000Z", "+00:00");
const PEOPLE = [
  { id: "s-anna", user: "anna-1", name: "Anna Helferin mit einem sehr langen Doppelnamen", start: "10:00", end: "18:00", planned: 450 },
  { id: "s-ben", user: "ben-1", name: "Ben Theke", start: "12:00", end: "16:00", planned: 240 },
  { id: "s-cleo", user: "cleo-1", name: "Cleo Kasse", start: "16:00", end: "22:00", planned: 360 },
];

function newState() {
  return { marks: {} };
}

function adminView(state) {
  const shifts = PEOPLE.map((row) => {
    const mark = state.marks[row.id] || {};
    return { id: row.id, user_id: row.user, area_id: "a-bar", kind: "duty", event_day: DATE, start_at: at(row.start), end_at: at(row.end), start: row.start,
      end: row.end, minutes: Math.round((Date.parse(at(row.end)) - Date.parse(at(row.start))) / 60000), name: row.name, state: "published", hints: [],
      seen_at: null, can_mark: true, planned_minutes: row.planned, done_state: mark.state || null, done_minutes: mark.state ? mark.minutes : null };
  });
  const people = shifts.filter((row) => row.done_state).map((row) => ({ user_id: row.user_id, name: row.name, done: row.done_state === "done" ? 1 : 0,
    no_show: row.done_state === "no_show" ? 1 : 0, minutes: row.done_minutes || 0 }));
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "completed", visibility: "public", days: [DAY], locations: [], parent_event: null },
    roster: { id: "r-1", status: "published", version: 9, published_version: 8, published_at: "2026-12-01T18:00:00+00:00",
      rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15, setup_days: 0, teardown_days: 0 },
      schedule_changed_at: null, areas: [{ id: "a-bar", name: "Bar", color: "#B794F4", description: "", tasks: [], location_key: null, place: "", contact_user_id: null,
        contact_name: null, contact_phone: null, staffing: [] }] },
    shifts, removed: [], people: [], coverage: {}, hints: [], requests: [], requests_open: 0, break_suggestions: [],
    pending: { first_publish: false, has_changes: false, count: 0, people: [] },
    done: { open: shifts.filter((row) => !row.done_state).length, minutes: people.reduce((sum, row) => sum + row.minutes, 0),
      done: people.reduce((sum, row) => sum + row.done, 0), no_show: people.reduce((sum, row) => sum + row.no_show, 0), people },
  };
}

async function shot(page, name) {
  if (!process.env.SHOTS_DIR) return;
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png`, fullPage: true });
}

async function noSideScroll(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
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
  await page.route("**/api/auth/me", json(LEAD));
  await page.route("**/api/admin/duty-templates", json({ templates: [] }));
  await page.route("**/api/admin/events/e-1/duty", (route) => json(adminView(state))(route));
  await page.route("**/api/admin/events/e-1/duty/done", async (route) => {
    const body = route.request().postDataJSON();
    for (const row of body.rows) {
      const planned = PEOPLE.find((person) => person.id === row.shift_id).planned;
      state.marks[row.shift_id] = row.state ? { state: row.state, minutes: row.state === "no_show" ? 0 : row.minutes ?? planned } : {};
    }
    await json({ ...adminView(state), marked: body.rows.length })(route);
  });
}

for (const [width, height] of WIDTHS) {
  test(`Geleistet erfassen, alle offenen, Zeit ändern (${width} px)`, async ({ page }) => {
    const state = newState();
    await page.setViewportSize({ width, height });
    await mockServer(page, state);
    await page.goto("/admin/events/e-1/dienstplan?tab=geleistet");
    await expect(page.getByTestId("duty-tab-geleistet")).toHaveText("Geleistet (3)");
    await expect(page.getByTestId("duty-done-row-s-anna")).toContainText("geplant 7 Std. 30 Min.");
    await noSideScroll(page);
    await shot(page, `geleistet-offen-${width}`);

    await page.getByTestId("duty-done-noshow-s-cleo").click();
    await expect(page.getByTestId("duty-done-state-s-cleo")).toHaveText("Nicht erschienen");
    await page.getByTestId("duty-done-all").click();
    await page.getByRole("button", { name: "Erfassen" }).click();
    await expect(page.getByTestId("duty-done-state-s-anna")).toHaveText("Geleistet · 7 Std. 30 Min.");
    await expect(page.getByTestId("duty-tab-geleistet")).toHaveText("Geleistet");
    expect(state.marks["s-cleo"]).toEqual({ state: "no_show", minutes: 0 });

    await page.getByTestId("duty-done-minutes-s-ben").click();
    await page.getByTestId("duty-done-minutes-input").fill("195");
    await page.getByTestId("duty-done-minutes-submit").click();
    await expect(page.getByTestId("duty-done-state-s-ben")).toHaveText("Geleistet · 3 Std. 15 Min.");
    await expect(page.getByTestId("duty-done-summary")).toContainText("2 Dienste geleistet · 10 Std. 45 Min. · 1 nicht erschienen");
    await noSideScroll(page);
    await shot(page, `geleistet-erfasst-${width}`);
  });
}

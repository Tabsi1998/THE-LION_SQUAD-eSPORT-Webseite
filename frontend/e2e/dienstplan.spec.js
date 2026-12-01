const { test, expect } = require("@playwright/test");

// Dienstplan für Helfer (#2635): Die Leitung teilt am Event ein (PC im Raster, Handy in der Tagesliste), sieht vor dem
// Veröffentlichen die Hinweise und wer was bekommt, veröffentlicht - und die Helferin sieht unter „Mein Dienst“ ihren Dienst mit
// Ort, Aufgaben, Pause und Telefon der Ansprechperson und den ganzen Plan. Der Server ist nachgestellt (ein kleiner Stand im Test);
// Namen sind erfunden. Feste Uhr, damit die Datums-Texte nicht von selbst kippen. Mit SHOTS_DIR legt der Test Bildschirmfotos ab.

const NOW = new Date("2026-11-28T10:00:00Z");
const DATE = "2026-12-12";
const DAY = { date: DATE, start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00+00:00", end_at: "2026-12-12T21:00:00+00:00", door_at: "2026-12-12T08:30:00+00:00", title: "", kind: "event" };
const LEAD = { id: "lead-1", username: "lena", display_name: "Lena Leitung", role: "player", areas: ["tournaments"], mfa_enabled: true, auth_mfa_verified: true };
const HELPER = { id: "anna-1", username: "anna", display_name: "Anna Helferin", role: "player", areas: [], has_duty_roster: true };
const PEOPLE = { "anna-1": "Anna Helferin", "max-1": "Max Kasse", "ben-1": "Ben Theke", "lead-1": "Lena Leitung", "pia-1": "Pia Probe" };
const WIDTHS = [[390, 844], [1440, 900]];

// Wiener Winterzeit (UTC+1) - genug für den festen Dezember-Tag.
const at = (clock) => new Date(`${DATE}T${clock}:00+01:00`).toISOString().replace(".000Z", "+00:00");
const minutes = (start, end) => Math.round((Date.parse(end) - Date.parse(start)) / 60000);

function areas() {
  return [
    { id: "a-einlass", name: "Einlass", color: "#4FD1C5", description: "Bänder ausgeben und Taschen ansehen.", tasks: ["Bänder ausgeben", "Taschen ansehen", "Garderobe zeigen"],
      location_key: null, place: "Haupteingang", contact_user_id: "lead-1", contact_name: "Lena Leitung", contact_phone: "+43 660 1234567",
      staffing: [{ id: "w-1", event_day: DATE, start: "12:00", end: "16:00", start_at: at("12:00"), end_at: at("16:00"), min: 2, want: 2 }] },
    { id: "a-bar", name: "Bar", color: "#B794F4", description: "", tasks: ["Getränke ausschenken"], location_key: null, place: "Saal", contact_user_id: null, contact_name: null, contact_phone: null,
      staffing: [{ id: "w-2", event_day: DATE, start: "11:00", end: "17:00", start_at: at("11:00"), end_at: at("17:00"), min: 1, want: 2 }] },
    { id: "a-kassa", name: "Kassa", color: "#F687B3", description: "", tasks: [], location_key: null, place: "Foyer", contact_user_id: null, contact_name: null, contact_phone: null, staffing: [] },
  ];
}

function newState() {
  return {
    version: 6, published: false, next: 3,
    shifts: [
      { id: "s-ben", user_id: "ben-1", area_id: "a-bar", kind: "duty", start: "11:00", end: "18:30" },
      { id: "s-max", user_id: "max-1", area_id: "a-kassa", kind: "duty", start: "10:00", end: "14:00" },
      { id: "p-max", user_id: "max-1", area_id: "a-kassa", kind: "break", start: "12:00", end: "12:30" },
    ],
  };
}

function shiftRow(state, shift) {
  const start_at = at(shift.start);
  const end_at = at(shift.end);
  return { id: shift.id, user_id: shift.user_id, area_id: shift.area_id, kind: shift.kind, event_day: DATE, start_at, end_at, start: shift.start, end: shift.end,
    minutes: minutes(start_at, end_at), name: PEOPLE[shift.user_id], state: state.published ? "published" : "new",
    hints: shift.id === "s-ben" ? ["no_break"] : [], seen_at: null };
}

function adminView(state) {
  const anna = state.shifts.some((shift) => shift.user_id === "anna-1");
  // Genau die Hinweise, die der Server für diesen Stand liefert, in seiner Reihenfolge (backend/tests/test_duty_checks_unit.py wacht).
  const hints = [
    { code: "no_break", level: "warn", text: "Ben Theke: 7 Std. 30 Min. am Stück ohne Pause (Sa 12. Dezember · 11:00–18:30) – vorgesehen sind höchstens 6 Std.", user_id: "ben-1", event_day: DATE, shift_ids: ["s-ben"] },
    { code: "understaffed", level: "warn", text: `Einlass: Sa 12. Dezember · 12:00–16:00 ${anna ? "nur 1 von 2 besetzt" : "nicht besetzt – gebraucht 2"}.`, area_id: "a-einlass", event_day: DATE },
  ];
  const people = [...new Set(state.shifts.map((shift) => shift.user_id))];
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", visibility: "public", days: [DAY], locations: [], parent_event: null },
    roster: { id: "r-1", status: state.published ? "published" : "draft", version: state.version, published_version: state.published ? state.version : null,
      published_at: state.published ? "2026-11-28T09:55:00+00:00" : null, rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15 },
      schedule_changed_at: null, areas: areas() },
    shifts: state.shifts.map((shift) => shiftRow(state, shift)),
    removed: [],
    people: people.map((id) => ({ id, name: PEOPLE[id] })),
    coverage: {
      "a-einlass": { [DATE]: anna
        ? [{ start_at: at("12:00"), end_at: at("16:00"), count: 1, min: 2, want: 2, state: "short", staffed: true }]
        : [{ start_at: at("12:00"), end_at: at("16:00"), count: 0, min: 2, want: 2, state: "short", staffed: true }] },
      "a-bar": { [DATE]: [{ start_at: at("11:00"), end_at: at("17:00"), count: 1, min: 1, want: 2, state: "partial", staffed: true },
        { start_at: at("17:00"), end_at: at("18:30"), count: 1, min: 0, want: 0, state: "free", staffed: false }] },
      "a-kassa": { [DATE]: [{ start_at: at("10:00"), end_at: at("12:00"), count: 1, min: 0, want: 0, state: "free", staffed: false },
        { start_at: at("12:30"), end_at: at("14:00"), count: 1, min: 0, want: 0, state: "free", staffed: false }] },
    },
    hints,
    pending: state.published
      ? { first_publish: false, has_changes: false, count: 0, people: [] }
      : { first_publish: true, has_changes: false, count: people.length, people: people.map((id) => ({ user_id: id, name: PEOPLE[id], kind: "new",
        lines: state.shifts.filter((shift) => shift.user_id === id).map((shift) => `Sa 12. Dezember · ${shift.start}–${shift.end} · ${shift.kind === "break" ? "Pause" : areas().find((area) => area.id === shift.area_id).name}`) })) },
  };
}

function helperView() {
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", cancelled: false, url: "/events/winterfest", days: [DAY] },
    published_at: "2026-11-28T09:55:00+00:00",
    first_seen: true,
    mine: [
      { id: "s-anna", kind: "duty", area_id: "a-einlass", event_day: DATE, start_at: at("12:00"), end_at: at("16:00"), start: "12:00", end: "16:00", minutes: 240 },
      { id: "p-anna", kind: "break", area_id: "a-einlass", event_day: DATE, start_at: at("14:00"), end_at: at("14:30"), start: "14:00", end: "14:30", minutes: 30 },
    ],
    areas: areas().map((area) => ({ id: area.id, name: area.name, color: area.color, description: area.description, tasks: area.tasks, place: area.place, location: null,
      contact_name: area.contact_name, contact_phone: area.id === "a-einlass" ? area.contact_phone : null, mine: area.id === "a-einlass" })),
    plan: [{ date: DATE, areas: [
      { area_id: "a-einlass", blocks: [
        { id: "s-anna", kind: "duty", start_at: at("12:00"), end_at: at("16:00"), name: "Anna Helferin", me: true },
        { id: "p-anna", kind: "break", start_at: at("14:00"), end_at: at("14:30"), name: "Anna Helferin", me: true },
      ] },
      { area_id: "a-bar", blocks: [{ id: "s-ben", kind: "duty", start_at: at("11:00"), end_at: at("18:30"), name: "Ben Theke", me: false }] },
      { area_id: "a-kassa", blocks: [
        { id: "s-max", kind: "duty", start_at: at("10:00"), end_at: at("14:00"), name: "Max Kasse", me: false },
        { id: "p-max", kind: "break", start_at: at("12:00"), end_at: at("12:30"), name: "Max Kasse", me: false },
      ] },
    ] }],
  };
}

async function shot(page, name) {
  if (!process.env.SHOTS_DIR) return;
  // Erst wenn Aufsteigen und Aufleuchten vorbei sind - das Foto zeigt den Endstand.
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png`, fullPage: true });
}

async function mockServer(page, user, state) {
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
  await page.route("**/api/auth/me", json(user));
  await page.route("**/api/admin/people/search**", json([{ id: "anna-1", name: "Anna Helferin", context: "Community" }]));
  await page.route("**/api/admin/events/e-1/duty", json(adminView(state)));
  await page.route("**/api/admin/events/e-1/duty/shifts", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.version).toBe(state.version);
    state.shifts.push({ id: `s-neu-${state.next}`, user_id: body.user_id, area_id: body.area_id, kind: body.kind, start: body.start, end: body.end });
    state.next += 1;
    state.version += 1;
    await json(adminView(state))(route);
  });
  await page.route("**/api/admin/events/e-1/duty/publish", async (route) => {
    expect(route.request().postDataJSON()).toEqual({ version: state.version });
    state.version += 1;
    state.published = true;
    await json({ ...adminView(state), sent: { first: true, recipients: 3, notified: 3, mails: 3 } })(route);
  });
  await page.route("**/api/events/winterfest/dienst", json(helperView()));
  await page.route("**/api/users/me/duty*", json({ assignments: [], moderation: null, lead_today: [], series: [], leagues: [],
    rosters: [{ kind: "roster", id: "e-1", title: "Winterfest", slug: "winterfest", url: "/events/winterfest/dienst", starts_at: at("12:00"), blocks: 1, unseen: true, cancelled: false, parent: null }] }));
}

for (const [width, height] of WIDTHS) {
  test(`Leitung teilt ein und veröffentlicht (${width} px)`, async ({ page }) => {
    const state = newState();
    await page.setViewportSize({ width, height });
    await mockServer(page, LEAD, state);
    await page.goto("/admin/events/e-1/dienstplan");
    await expect(page.getByTestId("duty-roster-title")).toHaveText("Dienstplan · Winterfest");
    await expect(page.getByTestId("duty-roster-state")).toContainText("Entwurf");
    const mobile = width < 768;
    if (mobile) {
      await expect(page.getByTestId("duty-day-list")).toBeVisible();
      await expect(page.getByTestId("duty-grid")).toBeHidden();
      await expect(page.getByTestId("duty-list-area-a-einlass")).toContainText("0 von 2");
      await shot(page, "verwaltung-tagesliste-390");
      await page.getByTestId("duty-list-add-a-einlass").click();
    } else {
      await expect(page.getByTestId("duty-grid")).toBeVisible();
      await expect(page.getByTestId("duty-day-list")).toBeHidden();
      await page.getByTestId("duty-grid-add-a-einlass").click();
    }
    const sheet = page.getByTestId("duty-shift-sheet");
    await sheet.getByTestId("duty-shift-person-search").fill("Anna");
    await sheet.getByTestId("duty-shift-person-option-anna-1").click();
    await sheet.getByTestId("duty-shift-start").fill("12:00");
    await sheet.getByTestId("duty-shift-end").fill("16:00");
    await expect(sheet.getByTestId("duty-shift-preview")).toHaveText("Sa 12. Dezember · 12:00–16:00 · 4 Std.");
    await sheet.getByTestId("duty-shift-save").click();
    await expect(sheet).toBeHidden();
    if (mobile) {
      await expect(page.getByTestId("duty-row-s-neu-3")).toContainText("Anna Helferin");
    } else {
      await expect(page.getByTestId("duty-block-s-neu-3")).toBeVisible();
      await expect(page.getByTestId("duty-grid-area-a-einlass").getByTestId("duty-coverage-short")).toContainText("1 von 2");
      await shot(page, "verwaltung-raster-1440");
    }
    // Kein seitliches Scrollen der Seite - das Raster wischt nur in seinem Rahmen.
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);

    await page.getByTestId("duty-publish").click();
    const publish = page.getByTestId("duty-publish-sheet");
    await expect(publish.getByTestId("duty-publish-hints-list")).toContainText("nur 1 von 2 besetzt");
    await expect(publish.getByTestId("duty-publish-people")).toContainText("Anna Helferin");
    await shot(page, `veroeffentlichen-hinweise-${width}`);
    await publish.getByTestId("duty-publish-confirm").click();
    await expect(publish).toBeHidden();
    await expect(page.getByTestId("duty-roster-state")).toContainText("Veröffentlicht");
    await expect(page.getByTestId("duty-publish")).toBeDisabled();
  });

  test(`Helferin sieht „Mein Dienst“ mit ganzem Plan (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockServer(page, HELPER, newState());
    await page.goto("/events/winterfest/dienst");
    await expect(page.getByTestId("event-duty-title")).toHaveText("Mein Dienst");
    const card = page.getByTestId("event-duty-block-s-anna");
    await expect(card).toContainText("12:00–16:00");
    await expect(card).toContainText("Einlass");
    await expect(card).toContainText("Haupteingang");
    await expect(card).toContainText("Pause 14:00–14:30");
    await expect(card.getByTestId("event-duty-phone")).toHaveAttribute("href", "tel:+436601234567");
    const plan = page.getByTestId("event-duty-plan");
    await expect(plan).toContainText("Anna Helferin (du)");
    await expect(plan).toContainText("Ben Theke");
    await expect(plan).not.toContainText("+43");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
    await shot(page, `mein-dienst-${width}`);
  });
}

// Schlimmster Fall: sehr lange Namen von Event, Bereich und Person brechen um - nichts wird mit „…“ gekürzt, die Seite scrollt am
// Handy nicht seitlich.
test("lange Namen brechen um, am Handy ohne seitliches Scrollen", async ({ page }) => {
  const long = "Donaudampfschifffahrtsgesellschaftskapitänsstellvertreterin";
  const state = newState();
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, LEAD, state);
  const view = adminView(state);
  view.event.name = `Wintermesse mit ${long} und Freunden`;
  view.roster.areas[0].name = `Einlass und ${long}`;
  view.shifts[0].name = long;
  await page.route("**/api/admin/events/e-1/duty", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(view) }));
  await page.goto("/admin/events/e-1/dienstplan");
  await expect(page.getByTestId("duty-roster-title")).toContainText(long);
  await expect(page.getByTestId("duty-list-area-a-einlass")).toContainText(`Einlass und ${long}`);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
  await shot(page, "worst-case-390");
});

test("Community-Helferin findet „Mein Dienst“ über die Verwaltung", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockServer(page, HELPER, newState());
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin\/dienst$/);
  await expect(page.getByTestId("duty-roster-e-1")).toContainText("Neu für dich");
  await page.getByTestId("duty-roster-open-e-1").click();
  await expect(page).toHaveURL(/\/events\/winterfest\/dienst$/);
  await expect(page.getByTestId("event-duty-title")).toHaveText("Mein Dienst");
});

// Review #2635, Punkte 5 und 6: ein Plan mit vielen Bereichen und kurzen Blöcken.
async function manyAreas(page) {
  const state = newState();
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockServer(page, LEAD, state);
  const view = adminView(state);
  const extra = Array.from({ length: 12 }, (_, index) => ({
    id: `a-x${index}`, name: `Station ${index + 1}`, color: "#63B3ED", description: "", tasks: [], location_key: null, place: "",
    contact_user_id: null, contact_name: null, contact_phone: null, staffing: [] }));
  view.roster.areas = [...view.roster.areas, ...extra];
  const short = [["s-kurz-60", "11:00", "12:00", "duty"], ["s-kurz-30", "13:00", "13:30", "duty"], ["s-kurz-10", "15:00", "15:10", "duty"], ["p-kurz", "16:00", "16:20", "break"]];
  // Die kurzen Blöcke gehören Pia, die um 13:15 im Turnier spielt - der Server hängt den Hinweis an den 30-Minuten-Block.
  view.shifts = [...view.shifts, ...short.map(([id, start, end, kind]) => ({ ...shiftRow(state, { id, user_id: "pia-1", area_id: "a-x0", kind, start, end }), hints: id === "s-kurz-30" ? ["tournament_match"] : [] }))];
  view.people = [...view.people, { id: "pia-1", name: "Pia Probe" }];
  view.hints = [...view.hints, { code: "tournament_match", level: "warn", text: "Pia Probe spielt um 13:15 im Turnier „Winter-Cup“ – Dienst Sa 12. Dezember · 13:00–13:30 (Station 1).", user_id: "pia-1", event_day: DATE, shift_ids: ["s-kurz-30"] }];
  await page.route("**/api/admin/events/e-1/duty", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(view) }));
  await page.goto("/admin/events/e-1/dienstplan");
  const grid = page.getByTestId("duty-grid");
  await expect(grid).toBeVisible();
  return grid;
}

// Punkt 5: Bei vielen Bereichen scrollt das Raster in seinem Rahmen - die Stundenzeile bleibt oben stehen.
test("viele Bereiche: die Stundenzeile bleibt beim Scrollen im Raster stehen", async ({ page }) => {
  const grid = await manyAreas(page);
  const header = grid.getByText("Bereich", { exact: true });
  const before = await header.boundingBox();
  await grid.evaluate((node) => { node.scrollTop = 700; });
  await expect.poll(() => grid.evaluate((node) => node.scrollTop)).toBeGreaterThan(300);
  const after = await header.boundingBox();
  expect(Math.abs(after.y - before.y)).toBeLessThanOrEqual(1);
  await expect(header).toBeInViewport();
  await shot(page, "raster-viele-bereiche-gescrollt-1440");
});

// Punkt 6: Kurze Blöcke zeigen nur, was ganz passt (Beginn, Symbol oder nichts) - der volle Text steht im aria-label und im Tooltip.
test("kurze Blöcke: nie angeschnittener Text, Hinweis als Punkt", async ({ page }) => {
  await manyAreas(page);
  await expect(page.getByTestId("duty-block-s-kurz-60")).toHaveText("11:00");
  await expect(page.getByTestId("duty-block-s-kurz-30")).toHaveAttribute("data-label", "icon");
  await expect(page.getByTestId("duty-block-s-kurz-10")).toHaveAttribute("data-label", "none");
  await expect(page.getByTestId("duty-block-s-kurz-10")).toHaveAttribute("aria-label", /15:00–15:10, 10 Min\./);
  await expect(page.getByTestId("duty-block-hint-s-kurz-30")).toBeVisible();
  await shot(page, "kurze-bloecke-1440");
});

// Review #2635, Punkt 7: Glocke und Push nennen /dienst/<event> - die Website führt auf „Mein Dienst“.
test("Link aus der Glocke führt auf „Mein Dienst“", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, HELPER, newState());
  await page.goto("/dienst/winterfest");
  await expect(page).toHaveURL(/\/events\/winterfest\/dienst$/);
  await expect(page.getByTestId("event-duty-title")).toHaveText("Mein Dienst");
});

// Review #2635, Punkt 8: ein Aufbau-Tag vor dem Event - ein eigener Tag „Aufbau“ ohne Event-Zeiten (dort gibt es kein „außerhalb“).
test("Aufbau-Tag: eigener Tag im Plan, ohne Event-Zeiten", async ({ page }) => {
  const state = newState();
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockServer(page, LEAD, state);
  const view = adminView(state);
  const SETUP_DATE = "2026-12-11";
  view.event.days = [{ date: SETUP_DATE, start: null, end: null, start_at: null, end_at: null, door_at: null, title: "Aufbau", kind: "setup" }, DAY];
  view.roster.rules = { ...view.roster.rules, setup_days: 1, teardown_days: 0 };
  view.shifts = [...view.shifts, { ...shiftRow(state, { id: "s-aufbau", user_id: "ben-1", area_id: "a-bar", kind: "duty", start: "09:00", end: "15:00" }),
    event_day: SETUP_DATE, start_at: "2026-12-11T08:00:00+00:00", end_at: "2026-12-11T14:00:00+00:00" }];
  view.coverage["a-bar"][SETUP_DATE] = [{ start_at: "2026-12-11T08:00:00+00:00", end_at: "2026-12-11T14:00:00+00:00", count: 1, min: 0, want: 0, state: "free", staffed: false }];
  await page.route("**/api/admin/events/e-1/duty", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(view) }));
  await page.goto("/admin/events/e-1/dienstplan");
  const setupDay = page.getByTestId(`duty-day-${SETUP_DATE}`);
  await expect(setupDay).toContainText("Aufbau");
  await setupDay.click();
  await expect(setupDay).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("duty-day-summary")).toContainText("Aufbau-Tag, ohne Event-Zeiten");
  await expect(page.getByTestId("duty-block-s-aufbau")).toBeVisible();
  await shot(page, "aufbau-tag-1440");
});

// Review #2635, Punkt 1: Nach der Absage sagt „Mein Dienst“ deutlich, dass die Dienste entfallen.
test("Absage: „Mein Dienst“ zeigt, dass die Dienste entfallen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, HELPER, newState());
  const view = helperView();
  view.event = { ...view.event, status: "cancelled", cancelled: true };
  view.first_seen = false;
  await page.route("**/api/events/winterfest/dienst", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(view) }));
  await page.goto("/events/winterfest/dienst");
  await expect(page.getByTestId("event-duty-cancelled")).toContainText("Das Event ist abgesagt – deine Dienste entfallen.");
  const card = page.getByTestId("event-duty-block-s-anna");
  await expect(card).toHaveAttribute("data-cancelled", "true");
  await expect(card).toContainText("Entfällt");
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
  await shot(page, "absage-mein-dienst-390");
});

// Review #2635, dritte Runde: Das Mausrad bleibt nicht im Raster hängen - am Ende des Rasters scrollt die Seite weiter.
test("Mausrad: am Ende des Rasters scrollt die Seite weiter", async ({ page }) => {
  const grid = await manyAreas(page);
  await page.setViewportSize({ width: 1440, height: 700 });
  await grid.evaluate((node) => { node.scrollTop = node.scrollHeight; });
  await expect.poll(() => grid.evaluate((node) => node.scrollHeight - node.clientHeight - node.scrollTop)).toBeLessThanOrEqual(1);
  const box = await grid.boundingBox();
  await page.mouse.move(box.x + box.width / 2, Math.max(box.y + 60, 120));
  const before = await page.evaluate(() => window.scrollY);
  expect(await page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight)).toBeGreaterThan(before + 50);
  await page.mouse.wheel(0, 300);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(before);
});

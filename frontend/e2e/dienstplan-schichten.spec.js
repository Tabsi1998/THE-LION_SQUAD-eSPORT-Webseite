const { test, expect } = require("@playwright/test");

// Dienstplan: Schichten (#2718). Die Leitung teilt im Schicht-Raster mehrere Personen in einem Schritt ein - mit den Schicht-Wünschen
// der Helfer beim Einteilen; sie legt Schichten an und fragt Wünsche ab. Die Helferin gibt ihre Wünsche ab und sieht in „Mein Dienst“
// den Schicht-Namen und „halber Tag frei“. Dazu der Druck mit Schicht-Spalten. Der Server ist nachgestellt (ein kleiner Stand im Test);
// Namen sind erfunden. Feste Uhr, damit die Datums-Texte nicht von selbst kippen. Mit SHOTS_DIR legt der Test Bildschirmfotos ab.

const NOW = new Date("2026-11-28T10:00:00Z");
const DATE = "2026-12-12";
const DAY = { date: DATE, start: "08:00", end: "22:00", start_at: "2026-12-12T07:00:00+00:00", end_at: "2026-12-12T21:00:00+00:00", door_at: null, title: "", kind: "event" };
const LEAD = { id: "lead-1", username: "lena", display_name: "Lena Leitung", role: "player", areas: ["club"], mfa_enabled: true, auth_mfa_verified: true };
const HELPER = { id: "anna-1", username: "anna", display_name: "Anna Helferin", role: "player", areas: [], has_duty_roster: true };
const WIDTHS = [[390, 844], [1440, 900]];
const LONG = "Maximiliane Theresia von Hohenzollern-Sigmaringen-Wolkenstein";

const at = (clock) => new Date(`${DATE}T${clock}:00+01:00`).toISOString().replace(".000Z", "+00:00");
const DEFS = [{ id: "sd-frueh", name: "Früh", start: "08:00", end: "13:00", days: null }, { id: "sd-spaet", name: "Spät", start: "13:00", end: "18:00", days: null },
  { id: "sd-nacht", name: "Nacht", start: "22:00", end: "06:00", days: null }];
const AREAS = [
  { id: "a-einlass", name: "Einlass", color: "#4FD1C5", description: "", tasks: [], location_key: null, place: "Haupteingang", contact_user_id: null, contact_name: null,
    contact_phone: null, staffing: [], shift_overrides: [] },
  { id: "a-bar", name: "Bar", color: "#B794F4", description: "", tasks: [], location_key: null, place: "Saal", contact_user_id: null, contact_name: null, contact_phone: null,
    staffing: [], shift_overrides: [{ shift_id: "sd-spaet", start: "13:00", end: "20:00" }, { shift_id: "sd-nacht", off: true }] },
];
const PEOPLE = { "anna-1": "Anna Helferin", "ben-1": "Ben Früh", "carla-1": "Carla Spät", "dora-1": "Dora Offen", "zoe-1": "Zoe Neu", "lang-1": LONG };

function newState() {
  return { version: 12, blocks: [["s-anna", "anna-1", "a-einlass", "sd-frueh"], ["s-lang", "lang-1", "a-bar", "sd-spaet"]], wish: { choice: null, note: "" } };
}

function cellTimes(area, def) {
  const own = area.shift_overrides.find((row) => row.shift_id === def.id);
  if (own?.off) return null;
  return own ? [own.start, own.end] : [def.start, def.end];
}

function endAt(start, end) {
  return end <= start ? new Date(Date.parse(at(end)) + 86400000).toISOString().replace(".000Z", "+00:00") : at(end);
}

function adminView(state) {
  const shifts = state.blocks.map(([id, user, area, defId]) => {
    const def = DEFS.find((row) => row.id === defId);
    const [start, end] = cellTimes(AREAS.find((row) => row.id === area), def);
    return { id, user_id: user, area_id: area, kind: "duty", event_day: DATE, start_at: at(start), end_at: endAt(start, end), start, end,
      minutes: Math.round((Date.parse(endAt(start, end)) - Date.parse(at(start))) / 60000), name: PEOPLE[user], state: id.startsWith("s-new") ? "new" : "published",
      hints: user === "carla-1" ? ["wish_cannot"] : [], seen_at: null, shift_id: defId, shift_name: def.name, shift_moved: false };
  });
  const cells = [];
  for (const def of DEFS) {
    for (const area of AREAS) {
      const times = cellTimes(area, def);
      if (!times) continue;
      const here = shifts.filter((row) => row.area_id === area.id && row.shift_id === def.id);
      const need = area.id === "a-einlass" && def.id !== "sd-nacht" ? 2 : 0;
      const want = need ? 3 : 0;
      const count = here.length;
      cells.push({ event_day: DATE, shift_id: def.id, area_id: area.id, start: times[0], end: times[1], start_at: at(times[0]), end_at: endAt(times[0], times[1]),
        minutes: 300, overridden: times[0] !== def.start || times[1] !== def.end, block_ids: here.map((row) => row.id), user_ids: here.map((row) => row.user_id), count,
        min: need, want, state: !need ? "free" : count < need ? "short" : count > want ? "over" : count < want ? "partial" : "ok", gaps: [] });
    }
  }
  const dayFree = [...new Set(shifts.map((row) => row.user_id))].map((user) => {
    const own = shifts.filter((row) => row.user_id === user);
    if (own.some((row) => row.shift_id === "sd-frueh")) return { user_id: user, event_day: DATE, name: PEOPLE[user], text: "ab 13:00 frei", free_shifts: ["Spät", "Nacht"] };
    return { user_id: user, event_day: DATE, name: PEOPLE[user], text: "bis 13:00 frei und ab 20:00 frei", free_shifts: ["Früh", "Nacht"] };
  });
  const wishRows = [
    { user_id: "anna-1", name: "Anna Helferin", event_day: DATE, choice: state.wish.choice, choice_label: state.wish.choice ? DEFS.find((row) => row.id === state.wish.choice)?.name || "Ganzer Tag" : null, note: state.wish.note, answered_at: state.wish.choice ? "x" : null },
    { user_id: "ben-1", name: "Ben Früh", event_day: DATE, choice: "sd-frueh", choice_label: "Früh", note: "Erst ab 8:15 da – Zug.", answered_at: "x" },
    { user_id: "carla-1", name: "Carla Spät", event_day: DATE, choice: "cannot", choice_label: "Kann nicht", note: "", answered_at: "x" },
    { user_id: "dora-1", name: "Dora Offen", event_day: DATE, choice: null, choice_label: null, note: "", answered_at: null },
  ];
  return {
    event: { id: "e-1", name: "Frühjahrsmesse", slug: "messe", status: "scheduled", visibility: "public", days: [DAY], locations: [], parent_event: null },
    roster: { id: "r-1", status: "published", version: state.version, published_version: 11, published_at: "2026-11-27T18:00:00+00:00",
      rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15, setup_days: 0, teardown_days: 0 },
      schedule_changed_at: null, areas: AREAS, shift_defs: DEFS },
    shifts, shift_cells: cells, day_free: dayFree,
    shift_wishes: { round: { id: "w-1", deadline_at: "2026-12-09T23:00:00+00:00", open: true, mail: false, created_at: "2026-11-27T18:00:00+00:00", closed_at: null },
      days: [DATE], invited: 4, answered: wishRows.filter((row) => row.choice).length, rows: wishRows },
    removed: [], people: Object.entries(PEOPLE).map(([id, name]) => ({ id, name })), coverage: {},
    hints: state.blocks.some(([, user]) => user === "carla-1")
      ? [{ code: "wish_cannot", level: "warn", text: "Carla Spät hat bei den Schicht-Wünschen für diesen Tag „kann nicht“ angegeben – eingeteilt: Sa 12. Dezember · Früh 08:00–13:00 · Einlass.", user_id: "carla-1", event_day: DATE, shift_ids: ["s-new-carla-1"] }]
      : [],
    pending: { first_publish: false, has_changes: state.blocks.length > 2, count: Math.max(0, state.blocks.length - 2), people: [] },
    requests: [], requests_open: 0, break_suggestions: [],
  };
}

function helperView(state) {
  return {
    event: { id: "e-1", name: "Frühjahrsmesse", slug: "messe", status: "scheduled", cancelled: false, url: "/events/messe", days: [DAY] },
    published_at: "2026-11-27T18:00:00+00:00", first_seen: false,
    mine: [{ id: "s-anna", kind: "duty", area_id: "a-einlass", event_day: DATE, start_at: at("08:00"), end_at: at("13:00"), start: "08:00", end: "13:00", minutes: 300,
      shift_id: "sd-frueh", shift_name: "Frühschicht" }],
    areas: AREAS.map((area) => ({ id: area.id, name: area.name, color: area.color, description: "", tasks: [], place: area.place, location: null, contact_name: null,
      contact_phone: null, mine: area.id === "a-einlass", wishable: true })),
    plan: [{ date: DATE, areas: [{ area_id: "a-einlass", blocks: [{ id: "s-anna", kind: "duty", start_at: at("08:00"), end_at: at("13:00"), name: "Anna Helferin", me: true,
      shift_name: "Frühschicht" }] }] }],
    requests: [], incoming: [],
    day_free: { [DATE]: { text: "ab 13:00 frei", free_shifts: ["Spät", "Nacht"] } },
    shift_wishes: { deadline_at: "2026-12-09T23:00:00+00:00", answered: Boolean(state.wish.choice), url: "/events/messe/dienst/wuensche" },
  };
}

function wishView(state) {
  return {
    event: { id: "e-1", name: "Frühjahrsmesse", slug: "messe", cancelled: false }, deadline_at: "2026-12-09T23:00:00+00:00", closed_at: null, open: true, varies: true,
    note_max: 200, assigned: true,
    days: [{ date: DATE, title: "", kind: "event", choice: state.wish.choice, note: state.wish.note, answered_at: state.wish.choice ? "x" : null, options: [
      { key: "sd-frueh", label: "Früh", time: "08:00–13:00" }, { key: "sd-spaet", label: "Spät", time: "13:00–18:00" }, { key: "sd-nacht", label: "Nacht", time: "22:00–06:00" },
      { key: "all", label: "Ganzer Tag", time: null }, { key: "cannot", label: "Kann nicht", time: null }] },
    { date: "2026-12-13", title: "Abbau", kind: "teardown", choice: null, note: "", answered_at: null, options: [
      { key: "sd-frueh", label: "Früh", time: "08:00–13:00" }, { key: "all", label: "Ganzer Tag", time: null }, { key: "cannot", label: "Kann nicht", time: null }] }],
  };
}

function printView(state) {
  const view = adminView(state);
  return {
    event: { id: "e-1", name: "Frühjahrsmesse", slug: "messe", status: "scheduled", days: [DAY], start_date: DAY.start_at, end_date: DAY.end_at },
    draft: false, pending: false, published_at: "2026-11-27T18:00:00+00:00", phone: false,
    areas: AREAS.map((area) => ({ id: area.id, name: area.name, color: area.color, place: area.place, location: null, contact_name: null, contact_phone: null })),
    blocks: [...view.shifts.map((row) => ({ id: row.id, area_id: row.area_id, user_id: row.user_id, kind: "duty", name: row.name, event_day: DATE, start_at: row.start_at,
      end_at: row.end_at, shift_id: row.shift_id })),
    { id: "s-frei", area_id: "a-bar", user_id: "zoe-1", kind: "duty", name: "Zoe Neu", event_day: DATE, start_at: at("18:00"), end_at: at("23:30"), shift_id: null }],
    shift_defs: DEFS.map(({ id, name, start, end }) => ({ id, name, start, end })),
    shift_cells: view.shift_cells,
  };
}

// `full: false` für Blätter und Seiten mit stehender Leiste - ein Bild über die ganze Seite zöge sie in die Mitte.
async function shot(page, name, { full = true } = {}) {
  if (!process.env.SHOTS_DIR) return;
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png`, fullPage: full });
}

async function noSideScroll(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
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
  await page.route("**/api/admin/duty-templates", json({ templates: [] }));
  await page.route("**/api/admin/duty-shift-sets", json({ sets: [{ id: "set-1", name: "Früh/Spät/Nacht", shifts: DEFS.map(({ name, start, end }) => ({ name, start, end })) }] }));
  await page.route("**/api/admin/events/e-1/duty/wish-sources", json({ sources: [{ event_id: "e-0", name: "Herbstfest 2026", start_date: "2026-10-03T08:00:00+00:00", people: 14 }] }));
  await page.route("**/api/admin/people/search**", json([{ id: "zoe-1", name: "Zoe Neu", context: "Community" }, { id: "anna-1", name: "Anna Helferin", context: "Mitglied" }]));
  await page.route("**/api/admin/events/e-1/duty", (route) => json(adminView(state))(route));
  await page.route("**/api/admin/events/e-1/duty/shifts/bulk", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.version).toBe(state.version);
    const created = body.blocks.map((row) => `s-new-${row.user_id}`);
    body.blocks.forEach((row, index) => state.blocks.push([created[index], row.user_id, row.area_id, row.shift_id]));
    state.version += 1;
    await json({ ...adminView(state), created })(route);
  });
  await page.route("**/api/events/messe", json({ id: "e-1", slug: "messe", name: "Frühjahrsmesse", status: "scheduled", start_date: DAY.start_at, end_date: DAY.end_at, tournaments: [], f1_challenges: [] }));
  await page.route("**/api/events/messe/dienst", (route) => json(helperView(state))(route));
  await page.route("**/api/events/messe/dienst/schicht-wuensche", async (route) => {
    if (route.request().method() === "PUT") {
      const body = route.request().postDataJSON();
      expect(body).toEqual({ answers: [{ event_day: DATE, choice: "sd-frueh", note: "Nachmittags Training." }] });
      state.wish = { choice: body.answers[0].choice, note: body.answers[0].note };
    }
    await json(wishView(state))(route);
  });
  await page.route("**/api/admin/events/messe/duty/print**", (route) => json(printView(state))(route));
}

for (const [width, height] of WIDTHS) {
  test(`Schicht-Raster: mehrere Personen in einem Schritt, Wünsche beim Einteilen (${width} px)`, async ({ page }) => {
    const state = newState();
    await page.setViewportSize({ width, height });
    await mockServer(page, LEAD, state);
    await page.goto("/admin/events/e-1/dienstplan");
    await expect(page.getByTestId("duty-mode-schichten")).toHaveAttribute("aria-pressed", "true");
    const prefix = width < 768 ? "duty-shift-m-" : "duty-shift-";
    const cell = page.getByTestId(`${prefix}cell-a-einlass-sd-frueh`);
    await expect(cell).toBeVisible();
    await expect(cell.getByTestId(`${prefix}staffing-a-einlass-sd-frueh`)).toContainText("1 von 2");
    await expect(page.getByTestId(`${prefix}cell-a-bar-sd-nacht`)).toContainText("Gilt hier nicht");
    await expect(page.getByTestId(`${prefix}cell-a-bar-sd-spaet`)).toContainText("eigene Zeit 13:00–20:00");
    await expect(page.getByTestId(`${prefix}name-s-lang`)).toContainText(LONG);
    await noSideScroll(page);
    await shot(page, `schicht-raster-${width}`);

    await page.getByTestId(`${prefix}add-a-einlass-sd-frueh`).click();
    const sheet = page.getByTestId("duty-cell-sheet");
    await expect(sheet.getByTestId("duty-cell-wish-ben-1")).toContainText("wünscht Früh");
    await expect(sheet.getByTestId("duty-cell-wish-carla-1")).toContainText("kann nicht");
    await sheet.getByTestId("duty-cell-wish-ben-1").click();
    await sheet.getByTestId("duty-cell-wish-carla-1").click();
    await sheet.getByTestId("duty-cell-person-search").fill("Zoe");
    await sheet.getByTestId("duty-cell-person-option-zoe-1").click();
    await expect(sheet.getByTestId("duty-cell-chosen-carla-1")).toContainText("Hat „kann nicht“ angegeben – geht trotzdem.");
    await expect(sheet.getByTestId("duty-cell-save")).toHaveText("3 Personen einteilen");
    await shot(page, `schicht-zelle-${width}`, { full: false });
    await sheet.getByTestId("duty-cell-save").click();
    await expect(sheet).toBeHidden();
    await expect(page.getByTestId(`${prefix}staffing-a-einlass-sd-frueh`)).toContainText("4 von 3");
    await expect(page.getByTestId(`${prefix}name-s-new-carla-1`)).toContainText("kann nicht");
    await expect(page.getByTestId("duty-publish")).toContainText("Änderungen veröffentlichen (3)");
    await noSideScroll(page);
    await shot(page, `schicht-raster-eingeteilt-${width}`);

    // Umschalten aufs Uhrzeit-Raster - die Dienste stehen dort mit ihren Zeiten.
    await page.getByTestId("duty-mode-uhrzeit").click();
    await expect(page).toHaveURL(/ansicht=uhrzeit/);
    await expect(page.getByTestId(width < 768 ? "duty-day-list" : "duty-grid")).toBeVisible();
  });

  test(`Schichten anlegen und Schicht-Wünsche abfragen (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockServer(page, LEAD, newState());
    await page.goto("/admin/events/e-1/dienstplan?tab=schichten");
    await expect(page.getByTestId("duty-defs")).toContainText("Nacht22:00–06:00Alle Tage");
    await expect(page.getByTestId("duty-wishes-state")).toContainText("Läuft bis Mi 9. Dezember · 2 von 4 haben geantwortet");
    await expect(page.getByTestId("duty-wish-row-ben-1-2026-12-12")).toContainText("Erst ab 8:15 da – Zug.");
    await noSideScroll(page);
    await shot(page, `schichten-reiter-${width}`);
    await page.getByTestId("duty-defs-edit").click();
    const defs = page.getByTestId("duty-defs-sheet");
    await expect(defs.getByTestId("duty-def-name-2")).toHaveValue("Nacht");
    await shot(page, `schichten-bearbeiten-${width}`, { full: false });
    await defs.getByRole("button", { name: "Abbrechen" }).click();
    await page.getByTestId("duty-wishes-ask").click();
    const ask = page.getByTestId("duty-ask-sheet");
    await expect(ask.getByTestId("duty-ask-assigned")).toBeChecked();
    await ask.getByTestId("duty-ask-source").selectOption("e-0");
    await expect(ask.getByTestId("duty-ask-total")).toContainText("Bis zu 16 Personen");
    await shot(page, `schicht-wuensche-abfragen-${width}`, { full: false });
  });

  test(`Helferin: Schicht-Wünsche abgeben, Mein Dienst mit Schicht und halbem Tag frei (${width} px)`, async ({ page }) => {
    const state = newState();
    await page.setViewportSize({ width, height });
    await mockServer(page, HELPER, state);
    await page.goto("/dienst/messe/wuensche");
    await expect(page).toHaveURL(/\/events\/messe\/dienst\/wuensche$/);
    await expect(page.getByTestId("duty-wishes-deadline")).toContainText("Bis Mi 9. Dezember");
    await page.getByTestId(`duty-wishes-option-${DATE}-sd-frueh`).click();
    await page.getByTestId(`duty-wishes-note-${DATE}`).fill("Nachmittags Training.");
    await expect(page.getByTestId("duty-wishes-dirty")).toHaveText("1 Tag geändert");
    await noSideScroll(page);
    await shot(page, `wuensche-abgeben-${width}`, { full: false });
    await page.getByTestId("duty-wishes-save").click();
    await expect(page.getByTestId("duty-wishes-dirty")).toHaveText("Alles gespeichert");

    await page.goto("/events/messe/dienst");
    await expect(page.getByTestId("event-duty-time-s-anna")).toHaveText("Frühschicht · 08:00–13:00");
    await expect(page.getByTestId(`event-duty-free-${DATE}`)).toContainText("Halber Tag frei · ab 13:00 frei");
    await expect(page.getByTestId("event-duty-wishes")).toContainText("Deine Schicht-Wünsche sind abgegeben");
    await noSideScroll(page);
    await shot(page, `mein-dienst-schicht-${width}`);
  });

  test(`Druck mit Schicht-Spalten (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockServer(page, LEAD, newState());
    await page.goto("/admin/events/e-1/dienstplan");
    await page.getByTestId("duty-print").click();
    await expect(page).toHaveURL(/\/print\/events\/messe\?teile=dienstplan&dienst=schicht$/);
    const sheets = page.getByTestId("print-sheet-dienstplan");
    await expect(sheets).toHaveCount(1);
    await expect(sheets.first()).toContainText("Früh");
    await expect(sheets.first()).toContainText("Anna Helferin");
    await expect(sheets.first()).toContainText("18:00–23:30 Zoe Neu");
    await expect(sheets.first()).toContainText(LONG);
    await shot(page, `druck-schichten-${width}`);
  });
}

const { test, expect } = require("@playwright/test");

// Dienstplan für Helfer, Stufe 2 (#2635): Die Helferin wünscht sich in „Mein Dienst“ eine andere Zeit, die Leitung bestätigt im
// Reiter „Wünsche“ und trägt gleich ein, die Helferin sieht die Antwort. Dazu Pausen-Vorschläge unter „Hinweise“, eine Vorlage beim
// Anlegen eines Bereichs und der Druck je Bereich bzw. Tag. Der Server ist nachgestellt (ein kleiner Stand im Test); Namen sind
// erfunden. Feste Uhr, damit die Datums-Texte nicht von selbst kippen. Mit SHOTS_DIR legt der Test Bildschirmfotos ab.

const NOW = new Date("2026-11-28T10:00:00Z");
const DATE = "2026-12-12";
const DAY = { date: DATE, start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00+00:00", end_at: "2026-12-12T21:00:00+00:00", door_at: null, title: "", kind: "event" };
const LEAD = { id: "lead-1", username: "lena", display_name: "Lena Leitung", role: "player", areas: ["club"], mfa_enabled: true, auth_mfa_verified: true };
const HELPER = { id: "anna-1", username: "anna", display_name: "Anna Helferin", role: "player", areas: [], has_duty_roster: true };
const WIDTHS = [[390, 844], [1440, 900]];

const at = (clock) => new Date(`${DATE}T${clock}:00+01:00`).toISOString().replace(".000Z", "+00:00");
const AREAS = [
  { id: "a-einlass", name: "Einlass", color: "#4FD1C5", description: "Bänder ausgeben.", tasks: ["Bänder ausgeben"], location_key: null, place: "Haupteingang",
    contact_user_id: "lead-1", contact_name: "Lena Leitung", contact_phone: "+43 660 1234567", staffing: [{ id: "w-1", event_day: DATE, start: "10:00", end: "18:00", start_at: at("10:00"), end_at: at("18:00"), min: 2, want: 3 }] },
  { id: "a-bar", name: "Bar", color: "#B794F4", description: "", tasks: [], location_key: null, place: "Saal", contact_user_id: null, contact_name: null, contact_phone: null, staffing: [] },
];

function newState() {
  return { version: 9, request: null, applied: false };
}

function requestRow(state) {
  const request = state.request;
  if (!request) return [];
  return [{ id: "q-1", kind: "time", kind_label: "Andere Zeit", status: request.status, status_label: { open: "Bei der Leitung", approved: "Bestätigt" }[request.status],
    user_id: "anna-1", name: "Anna Helferin", shift_id: "s-anna", block_line: "Sa 12. Dezember · 12:00–16:00 · Einlass",
    wish_text: `Wunschzeit: Sa 12. Dezember · ${request.start}–${request.end}`, reason: request.reason, answer: request.answer || "", partner_name: null,
    created_at: "2026-11-28T09:30:00+00:00", decided_at: request.status === "approved" ? "2026-11-28T09:55:00+00:00" : null, decided_by_name: request.status === "approved" ? "Lena Leitung" : null,
    applied: state.applied, can_apply: request.status === "open", preset: { event_day: DATE, start: request.start, end: request.end } }];
}

function shiftRow(id, user, name, area, start, end, kind = "duty", hints = []) {
  return { id, user_id: user, area_id: area, kind, event_day: DATE, start_at: at(start), end_at: at(end), start, end,
    minutes: Math.round((Date.parse(at(end)) - Date.parse(at(start))) / 60000), name, state: "published", hints, seen_at: null };
}

function adminView(state) {
  const anna = state.applied ? ["13:00", "17:00"] : ["12:00", "16:00"];
  const requests = requestRow(state);
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", visibility: "public", days: [DAY], locations: [], parent_event: null },
    roster: { id: "r-1", status: "published", version: state.version, published_version: 8, published_at: "2026-11-27T18:00:00+00:00",
      rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15, setup_days: 0, teardown_days: 0 },
      schedule_changed_at: null, areas: AREAS },
    shifts: [
      { ...shiftRow("s-anna", "anna-1", "Anna Helferin", "a-einlass", anna[0], anna[1]), state: state.applied ? "changed" : "published" },
      shiftRow("s-ben", "ben-1", "Ben Theke", "a-einlass", "10:00", "18:00", "duty", ["no_break"]),
      shiftRow("s-max", "max-1", "Max Kasse", "a-einlass", "10:00", "18:00", "duty", ["no_break"]),
    ],
    removed: [],
    people: [{ id: "anna-1", name: "Anna Helferin" }, { id: "ben-1", name: "Ben Theke" }, { id: "max-1", name: "Max Kasse" }],
    coverage: {},
    hints: [
      { code: "no_break", level: "warn", text: "Ben Theke: 8 Std. am Stück ohne Pause (Sa 12. Dezember · 10:00–18:00) – vorgesehen sind höchstens 6 Std.", user_id: "ben-1", event_day: DATE, shift_ids: ["s-ben"] },
      { code: "no_break", level: "warn", text: "Max Kasse: 8 Std. am Stück ohne Pause (Sa 12. Dezember · 10:00–18:00) – vorgesehen sind höchstens 6 Std.", user_id: "max-1", event_day: DATE, shift_ids: ["s-max"] },
    ],
    pending: state.applied
      ? { first_publish: false, has_changes: true, count: 1, people: [{ user_id: "anna-1", name: "Anna Helferin", kind: "changed", lines: ["Geändert: Sa 12. Dezember · 13:00–17:00 · Einlass (vorher Sa 12. Dezember · 12:00–16:00 · Einlass)"] }] }
      : { first_publish: false, has_changes: false, count: 0, people: [] },
    requests,
    requests_open: requests.filter((row) => row.status === "open").length,
    break_suggestions: [
      { id: "pause:ben-1:x", user_id: "ben-1", name: "Ben Theke", area_id: "a-einlass", area_name: "Einlass", event_day: DATE, start_at: at("13:45"), end_at: at("14:15"),
        start: "13:45", end: "14:15", minutes: 30, why: "no_break", shift_id: "s-ben", staffing_ok: true, reason: "sonst 8 Std. am Stück ohne Pause", warning: "" },
      { id: "pause:max-1:x", user_id: "max-1", name: "Max Kasse", area_id: "a-einlass", area_name: "Einlass", event_day: DATE, start_at: at("14:15"), end_at: at("14:45"),
        start: "14:15", end: "14:45", minutes: 30, why: "no_break", shift_id: "s-max", staffing_ok: false, reason: "sonst 8 Std. am Stück ohne Pause",
        warning: "Achtung: Einlass ist dann unter der Mindestbesetzung." },
    ],
  };
}

function helperView(state) {
  const request = state.request;
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", cancelled: false, url: "/events/winterfest", days: [DAY] },
    published_at: "2026-11-27T18:00:00+00:00",
    first_seen: false,
    mine: [
      { id: "s-anna", kind: "duty", area_id: "a-einlass", event_day: DATE, start_at: at("12:00"), end_at: at("16:00"), start: "12:00", end: "16:00", minutes: 240 },
      { id: "p-anna", kind: "break", area_id: "a-einlass", event_day: DATE, start_at: at("14:00"), end_at: at("14:30"), start: "14:00", end: "14:30", minutes: 30 },
    ],
    areas: AREAS.map((area) => ({ id: area.id, name: area.name, color: area.color, description: area.description, tasks: area.tasks, place: area.place, location: null,
      contact_name: area.contact_name, contact_phone: area.id === "a-einlass" ? area.contact_phone : null, mine: area.id === "a-einlass", wishable: true })),
    plan: [{ date: DATE, areas: [
      { area_id: "a-einlass", blocks: [
        { id: "s-ben", kind: "duty", start_at: at("10:00"), end_at: at("18:00"), name: "Ben Theke", me: false },
        { id: "s-anna", kind: "duty", start_at: at("12:00"), end_at: at("16:00"), name: "Anna Helferin", me: true },
      ] },
    ] }],
    requests: request ? [{ id: "q-1", shift_id: "s-anna", kind: "time", kind_label: "Andere Zeit", status: request.status,
      status_label: { open: "Bei der Leitung", approved: "Bestätigt" }[request.status], open: request.status === "open",
      wish_text: `Wunschzeit: Sa 12. Dezember · ${request.start}–${request.end}`, reason: request.reason, answer: request.answer || "", partner_name: null,
      applied: state.applied, in_plan: false }] : [],
    incoming: [],
  };
}

function printView({ phone }) {
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", days: [DAY], start_date: DAY.start_at, end_date: DAY.end_at },
    draft: false, pending: false, published_at: "2026-11-27T18:00:00+00:00", phone,
    areas: AREAS.map((area) => ({ id: area.id, name: area.name, color: area.color, place: area.place, location: null, contact_name: area.contact_name,
      contact_phone: phone ? area.contact_phone : null })),
    blocks: [
      { id: "s-ben", area_id: "a-einlass", user_id: "ben-1", kind: "duty", name: "Ben Theke", event_day: DATE, start_at: at("10:00"), end_at: at("18:00") },
      { id: "p-ben", area_id: "a-einlass", user_id: "ben-1", kind: "break", name: "Ben Theke", event_day: DATE, start_at: at("13:45"), end_at: at("14:15") },
      { id: "s-anna", area_id: "a-einlass", user_id: "anna-1", kind: "duty", name: "Anna Helferin", event_day: DATE, start_at: at("12:00"), end_at: at("16:00") },
      { id: "s-lang", area_id: "a-bar", user_id: "lang-1", kind: "duty", name: "Maximiliane Theresia von Hohenzollern-Sigmaringen-Wolkenstein", event_day: DATE, start_at: at("21:00"), end_at: at("23:30") },
    ],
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
  await page.route("**/api/admin/duty-templates", json({ templates: [{ id: "t-kassa", name: "Kassa", description: "Wechselgeld zählen, Bänder ausgeben.", tasks: ["Kassa öffnen", "Wechselgeld zählen"], color: "#F687B3", min: 1, want: 2 }] }));
  await page.route("**/api/admin/events/e-1/duty", (route) => json(adminView(state))(route));
  await page.route("**/api/admin/events/e-1/duty/requests/q-1/approve", async (route) => {
    const body = route.request().postDataJSON();
    expect(body).toEqual({ answer: "Passt – ab 13 Uhr am Einlass.", apply: true, version: state.version });
    state.request = { ...state.request, status: "approved", answer: body.answer };
    state.applied = true;
    state.version += 1;
    await json({ ...adminView(state), decided: { applied: true } })(route);
  });
  await page.route("**/api/events/winterfest", json({ id: "e-1", slug: "winterfest", name: "Winterfest", status: "scheduled", start_date: DAY.start_at, end_date: DAY.end_at, tournaments: [], f1_challenges: [] }));
  await page.route("**/api/events/winterfest/dienst", (route) => json(helperView(state))(route));
  await page.route("**/api/events/winterfest/dienst/wuensche", async (route) => {
    const body = route.request().postDataJSON();
    expect(body).toEqual({ shift_id: "s-anna", kind: "time", reason: "Ich komme direkt von der Arbeit.", event_day: DATE, start: "13:00", end: "17:00" });
    state.request = { status: "open", start: body.start, end: body.end, reason: body.reason };
    await json(helperView(state))(route);
  });
  await page.route("**/api/admin/events/winterfest/duty/print**", (route) => json(printView({ phone: new URL(route.request().url()).searchParams.get("phone") === "true" }))(route));
}

for (const [width, height] of WIDTHS) {
  test(`Wunsch der Helferin, Bestätigung der Leitung (${width} px)`, async ({ page }) => {
    const state = newState();
    await page.setViewportSize({ width, height });
    await mockServer(page, HELPER, state);
    await page.goto("/events/winterfest/dienst");
    const card = page.getByTestId("event-duty-block-s-anna");
    await expect(card).toContainText("12:00–16:00");
    await expect(card.getByTestId("event-duty-calendar-s-anna")).toBeVisible();
    await card.getByTestId("event-duty-ask-s-anna").click();
    const sheet = page.getByTestId("duty-request-sheet");
    await expect(sheet.getByTestId("duty-request-block")).toHaveText("Sa 12. Dezember · 12:00–16:00 · Einlass");
    await sheet.getByTestId("duty-request-start").fill("13:00");
    await sheet.getByTestId("duty-request-end").fill("17:00");
    await expect(sheet.getByTestId("duty-request-preview")).toContainText("13:00–17:00 · 4 Std.");
    await sheet.getByTestId("duty-request-reason").fill("Ich komme direkt von der Arbeit.");
    await shot(page, `wunsch-blatt-${width}`);
    await sheet.getByTestId("duty-request-submit").click();
    await expect(sheet).toBeHidden();
    const state1 = page.getByTestId("event-duty-request-q-1");
    await expect(state1).toContainText("Wunsch: Bei der Leitung");
    await expect(state1).toContainText("Wunschzeit: Sa 12. Dezember · 13:00–17:00");
    await expect(card.getByTestId("event-duty-ask-s-anna")).toHaveCount(0);
    await noSideScroll(page);
    await shot(page, `wunsch-offen-${width}`);

    // Die Leitung (Vereinsverwaltung) sieht den Wunsch im Reiter „Wünsche“ und trägt ihn gleich ein.
    await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(LEAD) }));
    await page.goto("/admin/events/e-1/dienstplan?tab=wuensche");
    await expect(page.getByTestId("duty-tab-wuensche")).toHaveText("Wünsche (1)");
    const request = page.getByTestId("duty-request-q-1");
    await expect(request).toContainText("Anna Helferin · Andere Zeit");
    await expect(request).toContainText("Ich komme direkt von der Arbeit.");
    await noSideScroll(page);
    await shot(page, `wuensche-reiter-${width}`);
    await request.getByTestId("duty-request-apply-q-1").click();
    const decision = page.getByTestId("duty-decision-sheet");
    await decision.getByTestId("duty-decision-answer").fill("Passt – ab 13 Uhr am Einlass.");
    await shot(page, `wunsch-bestaetigen-${width}`);
    await decision.getByTestId("duty-decision-submit").click();
    await expect(decision).toBeHidden();
    await expect(page.getByTestId("duty-tab-wuensche")).toHaveText("Wünsche");
    await expect(page.getByTestId("duty-requests-done")).toContainText("Bestätigt");
    await expect(page.getByTestId("duty-publish")).toContainText("Änderungen veröffentlichen (1)");

    // Zurück als Helferin: bestätigt, mit Antwort - eingetragen, sichtbar mit dem nächsten Veröffentlichen.
    await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(HELPER) }));
    await page.goto("/events/winterfest/dienst");
    const done = page.getByTestId("event-duty-request-q-1");
    await expect(done).toContainText("Wunsch: Bestätigt");
    await expect(done).toContainText("Antwort der Leitung: Passt – ab 13 Uhr am Einlass.");
    await expect(done).toContainText("sobald die Leitung die Änderungen veröffentlicht");
    await shot(page, `wunsch-bestaetigt-${width}`);
  });

  test(`Druck je Bereich und je Tag, Telefon per Häkchen (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockServer(page, LEAD, newState());
    await page.goto("/admin/events/e-1/dienstplan");
    await page.getByTestId("duty-print").click();
    await expect(page).toHaveURL(/\/print\/events\/winterfest\?teile=dienstplan$/);
    const sheets = page.getByTestId("print-sheet-dienstplan");
    await expect(sheets).toHaveCount(2);
    await expect(sheets.first()).toContainText("Dienstplan · Einlass");
    await expect(sheets.first()).toContainText("Pause 13:45–14:15");
    await expect(sheets.first()).not.toContainText("+43");
    await expect(sheets.nth(1)).toContainText("Maximiliane Theresia von Hohenzollern-Sigmaringen-Wolkenstein");
    await noSideScroll(page);
    await shot(page, `druck-bereich-${width}`);
    // Die Auswahl steht in der Adresse - das Häkchen sitzt, sobald sie umgeschrieben ist.
    await page.getByTestId("print-duty-phone").click();
    await expect(page.getByTestId("print-duty-phone")).toBeChecked();
    await expect(sheets.first()).toContainText("Lena Leitung, +43 660 1234567");
    await page.getByLabel("Je Tag").click();
    await expect(sheets).toHaveCount(1);
    await expect(sheets.first()).toContainText("Dienstplan · Sa 12. Dezember");
    await shot(page, `druck-tag-${width}`);
  });
}

test("Pausen-Vorschläge unter „Hinweise“ und eine Vorlage beim Anlegen (1440 px)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockServer(page, LEAD, newState());
  await page.goto("/admin/events/e-1/dienstplan?tab=hinweise");
  const box = page.getByTestId("duty-break-suggestions");
  await expect(box).toContainText("Pausen-Vorschläge (2)");
  await expect(box.locator("[data-staffing-ok='false']")).toContainText("unter der Mindestbesetzung");
  await shot(page, "pausen-vorschlaege-1440");
  await page.getByTestId("duty-tab-bereiche").click();
  await page.getByTestId("duty-area-add").click();
  const sheet = page.getByTestId("duty-area-sheet");
  await sheet.getByTestId("duty-area-template").selectOption("t-kassa");
  await expect(sheet.getByTestId("duty-area-name")).toHaveValue("Kassa");
  await expect(sheet.getByTestId("duty-staffing-min-0")).toHaveValue("1");
  await shot(page, "vorlage-anlegen-1440");
});

// Schlimmster Fall: sehr langer Name, Grund ohne Leerzeichen und lange Antwort - alles bricht um, nichts endet mit „…“, kein
// seitliches Scrollen am Handy, weder im Reiter „Wünsche“ noch in „Mein Dienst“.
test("Wünsche mit langen Namen und Gründen brechen um (390 px)", async ({ page }) => {
  const long = "Donaudampfschifffahrtsgesellschaftskapitänsstellvertreterin";
  const state = newState();
  state.request = { status: "open", start: "13:00", end: "17:00", reason: `${long}${long}${long} ${"Sehr langer Grund ".repeat(20)}`.slice(0, 500) };
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, LEAD, state);
  const view = adminView(state);
  view.requests[0].name = `${long} von und zu Helferhausen`;
  await page.route("**/api/admin/events/e-1/duty", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(view) }));
  await page.goto("/admin/events/e-1/dienstplan?tab=wuensche");
  await expect(page.getByTestId("duty-request-q-1")).toContainText(long);
  await noSideScroll(page);
  await shot(page, "wuensche-worst-case-390");
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(HELPER) }));
  state.request = { ...state.request, status: "approved", answer: `${long} ${long} – leider nur so.` };
  await page.goto("/events/winterfest/dienst");
  await expect(page.getByTestId("event-duty-request-answer-q-1")).toContainText(long);
  await noSideScroll(page);
  await shot(page, "mein-dienst-worst-case-390");
});

// Review #2635: Der „Nach oben“-Knopf der Seite blendet sich aus, solange ein Blatt offen ist - sonst lag er über dem Absenden.
test("„Nach oben“ verdeckt das Wunsch-Blatt nicht (390 px)", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, HELPER, newState());
  await page.goto("/events/winterfest/dienst");
  await expect(page.getByTestId("event-duty-block-s-anna")).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect(page.getByTestId("scroll-top-btn")).toBeVisible();
  // Ohne Scrollen öffnen - die Seite bleibt weit unten, wo der Knopf sonst stünde.
  await page.getByTestId("event-duty-ask-s-anna").dispatchEvent("click");
  await expect(page.getByTestId("duty-request-sheet")).toBeVisible();
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(520);
  await expect(page.getByTestId("scroll-top-btn")).toBeHidden();
  await page.getByTestId("duty-request-sheet-close").click();
  await expect(page.getByTestId("scroll-top-btn")).toBeVisible();
});

test("Pausen-Vorschläge am Handy ohne seitliches Scrollen (390 px)", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockServer(page, LEAD, newState());
  await page.goto("/admin/events/e-1/dienstplan?tab=hinweise");
  await expect(page.getByTestId("duty-break-suggestions")).toBeVisible();
  await noSideScroll(page);
  await shot(page, "pausen-vorschlaege-390");
});

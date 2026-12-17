const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) der Turnierleitung (docs/handbuch/turniere.md, helfer-eventtag.md): Cockpit am Handy und am Tablet
// quer, Check-in vor Ort und die Spielzeit-Uhr im Reiter Ergebnisse. Feste Uhr, die API ist nachgestellt - der Stand
// ist der nach Aufrufen, Starten, Freigeben und „Defekt“ wie in tournament-cockpit.spec.js. Nur erfundene Namen.

const SLUG = "lions-herbst-cup";
const NOW = Date.parse("2026-11-14T15:30:00Z");
const MINUTE = 60 * 1000;
const at = (minutes) => new Date(NOW + minutes * MINUTE).toISOString();
const STAFF = { id: "s1", username: "leitung", display_name: "Turnierleitung", role: "tournament_admin", is_tournament_staff: true };

const entry = (id, label, names, extra = {}) => ({
  match_id: id, match_key: id.toUpperCase(), label, stage_name: "Turnierbaum", names, open_slots: 0, ready: true, heat: false,
  state: "queued", position: 1, forecast: false, delay_minutes: 0, duration_minutes: 20, forecast_at: at(5), planned_at: at(5),
  called_at: null, report_by: null, no_show_due_at: null, no_show_names: [], started_at: null, paused_at: null, paused_seconds: 0, busy_at: null, ...extra,
});

// Stand nach den Tipps: PC 1 freigegeben, PC 2 und PC 3 gerade gestartet, PC 4 defekt mit wartendem Spiel.
const STATIONS = [
  { id: "pc1", name: "PC 1", station_text: "PC 1 · PC", status: "free", running: null, next: null, after: null },
  { id: "pc2", name: "PC 2", station_text: "PC 2 · PC", status: "busy", running: entry("qf2", "Viertelfinale", ["TurboTina", "Frostbiss"], { state: "running", position: 0, started_at: at(0) }),
    next: entry("sf1", "Halbfinale", ["Sieger VF 1", "Sieger VF 2"], { forecast_at: at(25), planned_at: at(25) }), after: null },
  { id: "pc3", name: "PC 3", station_text: "PC 3 · PC", status: "busy", running: entry("qf3", "Viertelfinale", ["Aurora Blitz", "Zackenbarsch"], { state: "running", position: 0, started_at: at(0) }), next: null, after: null },
  { id: "pc4", name: "PC 4", station_text: "PC 4 · PC", status: "broken", running: null, next: entry("qf4", "Viertelfinale", ["Kometa", "Silberdachs"], { forecast_at: at(4), planned_at: at(4) }), after: null },
];
const ATTENTION = [
  { id: "ds-g1", kind: "dispute", title: "Streitfall gemeldet", action: "view", match_id: "g1", station_text: "PC 5 · PC", label: "Gruppe A · Spiel 3", names: "Graufalke gegen Mondkatze", detail: "Graufalke: „Falsches Ergebnis“", since: at(-6) },
  { id: "rm-g2", kind: "result_missing", title: "Ergebnis fehlt", action: "enter", match_id: "g2", station_text: "PC 6 · PC", label: "Gruppe B · Spiel 2", names: "Nebelwolf gegen Kupferkrähe", detail: "9 Min. über der Zeit", overdue_minutes: 9, since: at(-9) },
  { id: "ns-g3", kind: "no_show", title: "Nicht erschienen?", action: "no_show", match_id: "g3", station_text: "PC 7 · PC", label: "Gruppe B · Spiel 3", names: "Sturmling gegen Eisvogel", detail: "10 Min. ab Aufruf um – kampflos werten oder verlängern.", since: at(-1),
    participants: [{ registration_id: "r-st", name: "Sturmling" }, { registration_id: "r-ei", name: "Eisvogel" }] },
  { id: "st-pc4", kind: "station_broken", title: "Station defekt", action: "move", station_id: "pc4", station_text: "PC 4 · PC", label: "Viertelfinale", names: "Kometa gegen Silberdachs", detail: "1 Spiel wartet darauf", match_ids: ["qf4"], since: at(0) },
];
const QUEUE = {
  applies: true, reason: null, now: at(0), unplaced: [], operate: { all: true, station_ids: [] },
  matches: { sf1: STATIONS[1].next, qf4: STATIONS[3].next },
  stations: STATIONS.map((station) => ({ ...station, waiting: [station.next, station.after].filter(Boolean).length })),
  summary: { delay_minutes: 12, last: { label: "Finale", forecast_at: at(95) } },
};

async function leitung(page, lead, extra = {}) {
  await page.clock.setFixedTime(new Date(NOW));
  await page.emulateMedia({ reducedMotion: "reduce" });
  const json = await grundServer(page, STAFF);
  await page.route("**/api/seasonal/active", json({ seasons: [], now: at(0) }));
  await page.route(`**/api/tournaments/${SLUG}/lead`, json(lead));
  await page.route(`**/api/tournaments/${SLUG}/live-queue`, json(extra.queue || { applies: false }));
  if (extra.checkin) await page.route(`**/api/tournaments/${SLUG}/lead/checkin`, json(extra.checkin));
}

const TOURNAMENT = { id: "t1", slug: SLUG, title: "Lions Herbst-Cup", status: "live", event_mode: "local", can_check_in: false, can_notice: false };
const COCKPIT_LEAD = { tournament: TOURNAMENT, now: at(0), matches: [], recent: [], stations: [], draws: [], counts: { open: 0 }, attention: ATTENTION };

test.describe("Doku-Bilder Turniere: Turnierleitung", () => {
  test.beforeEach(async ({ page: _page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  });

  for (const [name, width, height] of [["handy", 390, 844], ["tablet", 1024, 768]]) {
    test(`Cockpit (${name}): Probleme nach Dringlichkeit, Stationen mit Uhr und Knöpfen`, async ({ page }) => {
      await leitung(page, COCKPIT_LEAD, { queue: QUEUE });
      await page.setViewportSize({ width, height });
      await page.goto(`/tournaments/${SLUG}/leitung`);
      await expect(page.getByTestId("lead-tab-cockpit")).toHaveAttribute("aria-selected", "true");
      await expect(page.getByTestId("cockpit-problems-count")).toHaveText("4 Probleme");
      await expect(page.getByTestId("live-chip-pc1")).toHaveAttribute("data-tone", "free");
      await expect(page.getByTestId("live-chip-pc2")).toHaveAttribute("data-tone", "running");
      await expect(page.getByTestId("live-chip-pc4")).toHaveAttribute("data-tone", "broken");
      await expect(page.getByTestId("live-clock-qf3-time")).toHaveText("00:00");
      // Ganze Seite bis unter die Stationen: Leiste unten und Fußbereich gehören nicht ins Bild.
      await page.addStyleTag({ content: "[data-testid='bottom-nav'], footer { display: none !important; } footer + * { display: none !important; }" });
      await page.waitForTimeout(500);
      await dokuBild(page, `docs/assets/turniere/cockpit-leitung-${name}.png`, { ganzeSeite: true });
    });
  }

  test("Check-in am Handy: 4 von 6 da, Filter Alle, Rückgängig, Da und Startgeld offen", async ({ page }) => {
    const solo = (id, name, extra = {}) => ({ id, name, ingame_name: "", team_tag: "", member_count: 0, seed: null, status: "approved", checked_in: false, kind: "solo", fee: null, onsite: false, ...extra });
    const board = {
      applies: true, team_mode: false,
      tournament: { id: "t2", slug: SLUG, title: "LAN-Cup", event_mode: "local", team_mode: "solo", self_checkin: false },
      rows: [
        solo("r1", "Anton Aigner", { status: "checked_in", checked_in: true, checked_in_at: "2026-11-14T17:02:00+00:00" }),
        solo("r2", "Berta Brunner", { ingame_name: "B3rta", fee: "open" }),
        solo("r3", "Clara Czerny", { status: "checked_in", checked_in: true, checked_in_at: "2026-11-14T17:04:00+00:00", fee: "open" }),
        solo("r4", "Dora Dimitrova", { status: "checked_in", checked_in: true, checked_in_at: "2026-11-14T17:06:00+00:00" }),
        solo("r5", "Emil Ebner", { status: "checked_in", checked_in: true, checked_in_at: "2026-11-14T17:08:00+00:00" }),
        solo("r6", "Franz Fuchs", { status: "no_show" }),
      ],
    };
    const lead = { tournament: { ...board.tournament, status: "check_in", can_check_in: true }, matches: [], recent: [], attention: [], stations: [], counts: {} };
    await leitung(page, lead, { checkin: board });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/tournaments/${SLUG}/leitung`);
    await expect(page.getByTestId("lead-tab-checkin")).toHaveAttribute("aria-selected", "true");
    await page.getByTestId("lead-checkin-filter-all").click();
    await expect(page.getByTestId("lead-checkin-filter-all")).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("lead-checkin-counter")).toContainText("4 von 6 da");
    await expect(page.getByTestId("lead-checkin-fee-r2")).toHaveText("Startgeld offen");
    await page.evaluate(() => document.activeElement?.blur());
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/turniere/checkin-leitung-handy.png");
  });

  test("Spielzeit-Uhr im Reiter Ergebnisse (Filter Läuft): über der Zeit und knapp", async ({ page }) => {
    const ago = (minutes) => new Date(NOW - minutes * MINUTE).toISOString();
    const row = (id, label, a, b, station, started, timing) => ({
      id, label, kind: "duel", status: "in_progress", participants: [{ registration_id: `${id}-a`, name: a }, { registration_id: `${id}-b`, name: b }],
      station_text: station, can_enter: true, has_result: false, result: [], advance: {}, best_of: 1, ranking_mode: "higher_score", allows_draw: false,
      started_at: ago(started), timing: { duration_minutes: 20, overdue_minutes: null, missing: false, running_minutes: Math.floor(started), ...timing },
    });
    const lead = {
      tournament: { ...TOURNAMENT, title: "Herbst-LAN Cup" }, now: at(0), attention: [], recent: [], stations: [], draws: [], counts: { open: 4, running: 4, missing: 1 },
      matches: [
        row("m-late", "Viertelfinale 1", "NeonFalke", "PixelPanther", "PC 1", 33.05, { overdue_minutes: 13, missing: true }),
        row("m-warn", "Viertelfinale 2", "TurboTina", "Frostbiss", "PC 2", 16.55, {}),
        row("m-run", "Viertelfinale 3", "Kranich", "Zander", "PC 3", 10, {}),
        row("m-four", "Viertelfinale 4", "Mondkatze", "Eisvogel", "PC 4", 6, {}),
      ],
    };
    await leitung(page, lead, { queue: { applies: false } });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/tournaments/${SLUG}/leitung`);
    await page.getByTestId("lead-tab-results").click();
    await page.getByTestId("lead-filter-running").click();
    await expect(page.getByTestId("lead-clock-m-late")).toHaveAttribute("data-tone", "over");
    await expect(page.getByTestId("lead-clock-m-warn")).toHaveAttribute("data-tone", "warn");
    await expect(page.getByTestId("lead-line-m-late")).toContainText("Ergebnis fehlt");
    // Ausschnitt wie in der Doku: von den Reitern bis zur dritten Karte, ohne Kopf und Leiste unten.
    await page.evaluate(() => {
      for (const element of document.querySelectorAll("body *")) {
        const style = getComputedStyle(element);
        if (style.position === "fixed" || style.position === "sticky") element.style.visibility = "hidden";
      }
    });
    await page.setViewportSize({ width: 390, height: 446 });
    await page.getByTestId("lead-tabs").evaluate((node) => window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 8));
    await page.waitForTimeout(400);
    await dokuBild(page, "docs/assets/turniere/spielzeit-uhr-leitung-handy.png");
  });
});

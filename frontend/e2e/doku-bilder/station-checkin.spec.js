const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#1654) zum Selbst-Check-in an der Station per QR (docs/handbuch/turniere.md), am Handy hochkant: die
// Seite hinter dem QR-Code nach dem eigenen Scan (einer fehlt noch), nach dem Auto-Start und die Kachel der Leitung mit
// „Angetreten: …“. Feste Uhr, die API ist nachgestellt. Nur erfundene Namen.

const SLUG = "lions-winter-cup";
const NOW = Date.parse("2026-12-19T15:30:00Z");
const at = (minutes) => new Date(NOW + minutes * 60 * 1000).toISOString();
const PLAYER = { id: "u1", username: "turbotina", display_name: "TurboTina", role: "user" };
const STAFF = { id: "s1", username: "leitung", display_name: "Turnierleitung", role: "tournament_admin", is_tournament_staff: true };
const TOURNAMENT = { id: "t1", slug: SLUG, title: "Lions Winter-Cup" };
const HANDY = { width: 390, height: 844 };
// Leiste unten und Fußbereich gehören nicht ins Bild (wie bei den Bildern der Turnierleitung).
const OHNE_LEISTE = "[data-testid='bottom-nav'], footer { display: none !important; } footer + * { display: none !important; }";

const view = (state, appeared) => ({
  ok: true, started: state === "running", idempotent_replay: false, tournament: TOURNAMENT, station_text: "PC 2 · PC", state,
  match_id: "qf2", match_key: "QF2", mine: true,
  lineup: [
    { registration_id: "r1", name: "TurboTina", appeared: true, own: true },
    { registration_id: "r2", name: "Frostbiss", appeared, own: false },
  ],
});

async function antreten(page, body) {
  await page.clock.setFixedTime(new Date(NOW));
  await page.emulateMedia({ reducedMotion: "reduce" });
  const json = await grundServer(page, PLAYER);
  await page.route(`**/api/tournaments/${SLUG}/station-checkin/pc2**`, json(body));
  await page.setViewportSize(HANDY);
  await page.goto(`/tournaments/${SLUG}/antreten/pc2?code=probe`);
}

test.describe("Doku-Bilder Turniere: Selbst-Check-in an der Station", () => {
  test.beforeEach(async ({ page: _page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  });

  test("Handy: angetreten, einer fehlt noch", async ({ page }) => {
    await antreten(page, view("called", false));
    await expect(page.getByTestId("station-checkin-headline")).toHaveText("Du bist angetreten. Es fehlt noch 1.");
    await expect(page.getByTestId("station-checkin-row-r1")).toHaveAttribute("data-appeared", "true");
    await page.addStyleTag({ content: OHNE_LEISTE });
    await dokuBild(page, "docs/assets/turniere/selbst-checkin-angetreten-handy.png");
  });

  test("Handy: alle da, das Spiel läuft von selbst", async ({ page }) => {
    await antreten(page, view("running", true));
    await expect(page.getByTestId("station-checkin-headline")).toHaveText("Das Spiel läuft – viel Erfolg!");
    await expect(page.getByTestId("station-checkin")).toHaveAttribute("data-started", "true");
    await page.addStyleTag({ content: OHNE_LEISTE });
    await dokuBild(page, "docs/assets/turniere/selbst-checkin-laeuft-handy.png");
  });

  test("Handy: die Leitung sieht in der Kachel, wer schon angetreten ist", async ({ page }) => {
    await page.clock.setFixedTime(new Date(NOW));
    await page.emulateMedia({ reducedMotion: "reduce" });
    const json = await grundServer(page, STAFF);
    const next = {
      match_id: "qf2", match_key: "QF2", label: "Viertelfinale", stage_name: "Turnierbaum", names: ["TurboTina", "Frostbiss"], open_slots: 0,
      ready: true, heat: false, state: "called", position: 1, forecast: false, delay_minutes: 0, duration_minutes: 20, forecast_at: at(0),
      planned_at: at(0), called_at: at(-2), report_by: at(8), no_show_due_at: at(13), no_show_names: [], appeared_names: ["TurboTina"],
      started_at: null, paused_at: null, paused_seconds: 0, busy_at: null,
    };
    const queue = {
      applies: true, self_checkin: true, now: at(0), unplaced: [], operate: { all: true, station_ids: [] }, matches: { qf2: next },
      stations: [{ id: "pc2", name: "PC 2", station_text: "PC 2 · PC", status: "busy", running: null, next, after: null, waiting: 1 }],
      summary: null,
    };
    await page.route("**/api/seasonal/active", json({ seasons: [], now: at(0) }));
    await page.route(`**/api/tournaments/${SLUG}/lead`, json({ tournament: { ...TOURNAMENT, status: "live", event_mode: "local", can_check_in: false, can_notice: false }, now: at(0), matches: [], recent: [], stations: [], draws: [], counts: { open: 0 }, attention: [] }));
    await page.route(`**/api/tournaments/${SLUG}/live-queue`, json(queue));
    await page.setViewportSize(HANDY);
    await page.goto(`/tournaments/${SLUG}/leitung`);
    const tile = page.getByTestId("live-station-pc2");
    await expect(page.getByTestId("live-appeared-pc2")).toHaveText("Angetreten: TurboTina · es fehlen noch 1");
    await page.addStyleTag({ content: OHNE_LEISTE });
    await dokuBild(tile, "docs/assets/turniere/selbst-checkin-leitung-handy.png");
  });
});

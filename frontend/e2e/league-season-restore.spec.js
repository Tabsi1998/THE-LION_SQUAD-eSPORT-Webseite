const path = require("node:path");
const { test, expect } = require("@playwright/test");

// Absage zurücknehmen (#2745, Entscheidung Nr. 310) im echten Browser, Server nachgestellt: der Knopf an der abgesagten Season, das
// Blatt mit Vorschau (Season, Staffeln mit Stand, Anmeldungen, Empfänger, Termine, Hinweise) und Pflichtgrund, danach die Season wieder
// im Entwurf mit dem Hinweis „Jetzt neue Termine setzen“ und dem Weg zu den Terminen - für eine Team- und eine Solo-Season, bei 390 und
// 1440 px ohne seitliches Scrollen. Feste Uhr. Mit E2E_SCREENS_DIR legt der Test die Bilder ab (absage-zuruecknehmen-…). Nur erfundene Namen.

const NOW = new Date("2026-12-01T12:00:00+01:00");
const CANCEL_REASON = "Zu wenige Anmeldungen für einen Spielplan";
const RESTORE_REASON = "Neuer Anlauf mit späterem Start";
const CANCELLED_AT = "2026-11-28T10:30:00+00:00";
const TAKEN_HINT = "Season 1 hat inzwischen eine andere Folge-Season (Season 3). Diese Season bekommt den Vorgänger darum nicht zurück.";

const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
const consent = () => {
  window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
};

const ADMIN = { id: "admin-1", username: "leitung", display_name: "Leitung", role: "superadmin", areas: ["tournaments", "leagues"], mfa_enabled: true, auth_mfa_verified: true };
const day = (offset) => new Date(Date.UTC(2026, 11, 8 + offset)).toISOString().slice(0, 10);
const CALENDAR = { weeks: Array.from({ length: 8 }, (_, index) => ({ number: index + 1, start_day: day(index * 7), end_day: day(index * 7 + 6), blocked: false })),
  blocked_weeks: [], active_weeks: 8, max_teams_per_staffel: 9, rounds_needed: 3, end_date: "2027-02-01T22:59:59+00:00" };
const SCORING = { match_points: { win: 3, draw: 0, loss: 0 }, table_tiebreakers: ["head_to_head", "score_diff", "lead_decision"], head_to_head_criteria: ["points", "score_diff", "score_for"],
  allow_draws: false, forfeit_score: "best_of", exit_rule: "all_for_opponents" };

function world(kind) {
  const solo = kind === "solo";
  const league = { id: "l1", name: solo ? "Duell-Liga" : "Probe-Liga", slug: solo ? "duell-liga" : "probe-liga", ...(solo ? { participant_kind: "solo" } : {}) };
  const draft = { id: "s2", league_id: "l1", number: 2, name: "Season 2", slug: "season-2", start_date: "2026-11-30T23:00:00+00:00", weeks_total: 8, matchday_days: 7,
    default_match_weekday: 6, default_match_time: "20:00", round_robin_legs: 1, max_staffel_size: 8, best_of: 3, team_size: solo ? 1 : 4, min_squad_size: solo ? 1 : 4,
    game_mode_order: [], scoring_rules: SCORING, result_confirm_hours: 48, lineup_amend_hours: 48, rules_text: "", visibility: "public", status: "draft", blocked_periods: [],
    application_opens_at: "2026-11-01T00:00:00+00:00", application_closes_at: "2026-11-27T23:00:00+00:00",
    ...(solo ? {} : { predecessor: { id: "s1", name: "Season 1", number: 1, slug: "season-1" } }) };
  const cancelled = { ...draft, status: "cancelled", cancel_reason: CANCEL_REASON, cancelled_at: CANCELLED_AT, cancelled_by: "admin-1", status_before_cancel: "draft",
    ...(solo ? {} : { cancelled_predecessor_id: "s1" }) };
  const restored = { ...draft, cancel_history: [{ cancel_reason: CANCEL_REASON, cancelled_at: CANCELLED_AT, restored_at: "2026-12-01T11:00:00+00:00", restore_reason: RESTORE_REASON }] };
  const division = (status) => ({ id: "d1", level: 1, overrides: {}, label: "Liga 1", calendar: CALENDAR, status: "active",
    settings: { best_of: 3, team_size: draft.team_size, min_squad_size: draft.min_squad_size, max_staffel_size: 8, scoring_rules: SCORING },
    zones: { promote: 0, relegate: 0, playoff_promote: 0, playoff_relegate: 0 }, zones_effective: { promote: 0, relegate: 0, playoff_promote: 0, playoff_relegate: 0, top: true, bottom: true },
    staffeln: [{ tournament_id: "t1", staffel: "A", status, participant_count: 1, max_participants: 8 }] });
  const page = (season, staffel) => ({
    capabilities: ["manage", "season", "applications", "roster", "matches", "results", "disputes", "sanctions", "rules"],
    league, season, game: { id: "g1", name: "Probe Shooter", slug: "probe-shooter", modes: [] }, calendar: CALENDAR, library: [], map_pool: null, divisions: [division(staffel)],
  });
  const plan = {
    season_id: "s2", cancelled: true, restored: false, can_restore: true, problems: [], kind: solo ? "solo" : "team", status: "draft",
    cancel_reason: CANCEL_REASON, cancelled_at: CANCELLED_AT, staffeln: [{ id: "t1", name: "Staffel A", status: "registration_open", guessed: false }],
    applications: solo ? 2 : 3, applications_by_status: solo ? { submitted: 1, in_review: 0, waitlist: 0, accepted: 1 } : { submitted: 1, in_review: 1, waitlist: 0, accepted: 1 },
    kept_rejected: 1, registrations: 1, people: solo ? 2 : 6, teams: solo ? 2 : 3,
    predecessor: solo ? null : { id: "s1", name: "Season 1", restored: false, taken_by: { id: "s3", name: "Season 3" } },
    dates: "Neue Termine folgen.", dates_set: false, hints: solo ? [] : [TAKEN_HINT],
  };
  return { league, cancelledPage: page(cancelled, "cancelled"), restoredPage: page(restored, "registration_open"), plan, restored };
}

async function mockServer(page) {
  await page.clock.setFixedTime(NOW);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.addInitScript(consent);
  await page.route("**/api/**", json({}));
  for (const item of ["sponsors**", "notifications/me", "games", "teams/invites/my", "teams/dissolved/mine", "teams?**", "teams/levels"]) await page.route(`**/api/${item}`, json([]));
  await page.route("**/api/friends", json({ incoming: [], friends: [], outgoing: [] }));
  await page.route("**/api/auth/me", json(ADMIN));
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

async function shot(target, name) {
  const dir = process.env.E2E_SCREENS_DIR;
  if (!dir) return;
  await target.screenshot({ path: path.join(dir, `${name}.png`), animations: "disabled", style: ".tls-bottom-nav { display: none !important; }" });
}

for (const kind of ["team", "solo"]) {
  test.describe(`Liga: Absage zurücknehmen (${kind === "solo" ? "Solo" : "Team"})`, () => {
    for (const [width, height] of [[390, 844], [1440, 900]]) {
      test(`Knopf, Vorschau mit Pflichtgrund und danach „Jetzt neue Termine setzen“ bei ${width} px`, async ({ page }) => {
        const w = world(kind);
        await page.setViewportSize({ width, height });
        await mockServer(page);
        let state = w.cancelledPage;
        let sent = null;
        await page.route("**/api/admin/leagues/seasons/s2", (route) => json(state)(route));
        await page.route("**/api/admin/leagues/seasons/s2/restore-plan", json(w.plan));
        await page.route("**/api/admin/leagues/seasons/s2/restore", (route) => {
          sent = route.request().postDataJSON();
          state = w.restoredPage;
          // Solo: Die Leitung hat die neuen Termine vorher gesetzt (`dates_set`) - der Hinweis sagt dann nur „prüf sie kurz“.
          return json({ ok: true, already: false, season: w.restored, applications: w.plan.applications, staffeln: 1, notified: w.plan.people, hints: w.plan.hints,
            dates: kind === "solo" ? "Start: Sa 9. Jänner." : "Neue Termine folgen.", dates_set: kind === "solo" })(route);
        });

        await page.goto("/admin/leagues/seasons/s2");
        await expect(page.getByTestId("season-admin-cancelled")).toBeVisible();
        await page.getByTestId("season-restore").click();
        const sheet = page.getByTestId("season-restore-sheet");
        await expect(sheet.getByTestId("season-restore-season")).toHaveText("Die Season steht wieder auf „Entwurf“ – Grund und Datum der Absage verschwinden von der Ligaseite.");
        await expect(sheet.getByTestId("season-restore-staffeln")).toHaveText("1 Staffel bekommt ihren Stand von vor der Absage zurück.");
        await expect(sheet.getByTestId("season-restore-staffel-t1")).toContainText("Staffel A");
        await expect(sheet.getByTestId("season-restore-staffel-t1")).toContainText("Anmeldung offen");
        await expect(sheet.getByTestId("season-restore-kept")).toHaveText("1 von Hand abgelehnte Anmeldung bleibt abgelehnt.");
        await expect(sheet.getByTestId("season-restore-dates")).toContainText("„Neue Termine folgen.“");
        if (kind === "solo") {
          await expect(sheet.getByTestId("season-restore-people")).toHaveText("2 Personen bekommen genau eine Nachricht mit Mail „Season findet doch statt“ – 2 Spieler.");
          await expect(sheet.getByTestId("season-restore-hints")).toHaveCount(0);
        } else {
          await expect(sheet.getByTestId("season-restore-applications")).toContainText("3 Anmeldungen kommen mit ihrem Stand von vorher zurück in den Eingang");
          await expect(sheet.getByTestId("season-restore-people")).toHaveText("6 Personen bekommen genau eine Nachricht mit Mail „Season findet doch statt“ – Captain und Vertreter von 3 Co-Teams.");
          await expect(sheet.getByTestId("season-restore-hints")).toContainText("Season 3");
        }
        // Pflichtgrund: unter fünf Zeichen bleibt der Knopf gesperrt.
        const confirm = sheet.getByTestId("season-restore-confirm");
        await sheet.getByTestId("season-restore-reason").fill("ja");
        await expect(confirm).toBeDisabled();
        await sheet.getByTestId("season-restore-reason").fill(RESTORE_REASON);
        await expect(confirm).toBeEnabled();
        await noSideScroll(page);
        await shot(page, `absage-zuruecknehmen-blatt-${kind}-${width}`);
        await confirm.click();
        await expect.poll(() => sent && sent.reason).toBe(RESTORE_REASON);

        const notice = page.getByTestId("season-restored");
        await expect(notice.getByTestId("season-restored-text")).toHaveText(kind === "solo" ? "Absage zurückgenommen. Termine stehen – prüf sie kurz."
          : "Absage zurückgenommen. Jetzt neue Termine setzen – Start, Anmeldefenster und Spielwochen.");
        if (kind === "team") await expect(notice.getByTestId("season-restored-hints")).toContainText("Season 3");
        await expect(page.getByTestId("season-admin-cancelled")).toHaveCount(0);
        await expect(page.getByTestId("season-restore")).toHaveCount(0);
        await expect(page.getByTestId("season-cancel")).toBeVisible();
        await noSideScroll(page);
        await shot(page, `absage-zuruecknehmen-verwaltung-${kind}-${width}`);

        await notice.getByTestId("season-restored-dates").click();
        await expect(page).toHaveURL(/#termine$/);
        await expect(page.getByTestId("season-panel-termine")).toBeVisible();
      });
    }
  });
}

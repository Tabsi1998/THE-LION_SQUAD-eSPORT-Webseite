const { test, expect } = require("@playwright/test");

// Gruppenphase → K.-o.-Phase (#1778, Teil 2): In der Verwaltung legt die Turnierleitung den Baum aus den Gruppen an,
// stellt das Best of je Phase und Runde ein (Gruppe Bo1, K.-o. Bo3, Finale Bo5), sieht, wer einzieht, und entscheidet
// einen Gleichstand. Der Server ist über page.route nachgestellt; geprüft wird, was die Seite schickt und zeigt.

const TOURNAMENT = {
  id: "t-g",
  slug: "gruppen-cup",
  title: "Gruppen Cup",
  status: "live",
  format: "groups",
  team_mode: "solo",
  best_of: 1,
  bronze_match: false,
  max_participants: 16,
  can_manage_structure: true,
  can_manage_results: true,
  can_manage_all_results: true,
  can_plan_matches: true,
  staff_scopes: [],
  can_check_in: true,
  can_manage_participants: true,
  can_assign_stations: true,
  can_use_staff_tools: true,
};

const KEYS = ["A", "B", "C", "D"];
const REGISTRATIONS = KEYS.flatMap((key) => [1, 2, 3, 4].map((n) => ({
  id: `r-${key}${n}`, display_name: `Spieler ${key}${n}`, status: "approved", seed: n,
})));
const GROUPS = KEYS.map((key) => ({
  id: `g-${key}`, group_key: key, name: `Gruppe ${key}`, participant_ids: [1, 2, 3, 4].map((n) => `r-${key}${n}`),
}));

const KNOCKOUT_SUMMARY = {
  best_of: 3, best_of_rounds: [{ round: 3, best_of: 5 }], bronze_best_of: null, per_group: 2, has_bronze: true,
  rounds: [{ round: 1, best_of: 3 }, { round: 2, best_of: 3 }, { round: 3, best_of: 5 }], bronze: 5,
};

async function mockSession(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/auth/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({
      id: "admin-1", email: "admin@example.test", display_name: "Admin", username: "admin", role: "superadmin",
      is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true,
    }),
  }));
  await page.route("**/api/settings/public", (route) => route.fulfill({
    contentType: "application/json", body: JSON.stringify({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }),
  }));
}

/** Stellt den Server nach. `state.knockout` wechselt, sobald die Seite die K.-o.-Phase anlegt. */
async function mockTournament(page, state) {
  const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
  const empty = json([]);
  await page.route("**/api/tournaments/t-g/registrations**", json(REGISTRATIONS));
  await page.route("**/api/tournaments/t-g/bracket**", json({ rounds: [], registrations: REGISTRATIONS }));
  await page.route("**/api/tournaments/t-g/stages**", empty);
  await page.route("**/api/tournaments/t-g/matches-v2**", empty);
  await page.route("**/api/tournaments/t-g/staff**", empty);
  for (const path of ["stations", "users", "teams", "games", "events", "access-links"]) {
    await page.route(`**/api/${path}**`, empty);
  }
  await page.route("**/api/tournaments/t-g/groups**", json(GROUPS));
  await page.route("**/api/tournaments/t-g/groups/best-of", async (route) => {
    if (route.request().method() === "PUT") {
      state.requests.push({ method: "PUT", body: route.request().postDataJSON() });
      return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, changed: 6, kept: 1, group_best_of: 1, knockout: KNOCKOUT_SUMMARY, tournament_best_of: 1 }) });
    }
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      tournament_best_of: 1, group_best_of: state.knockout ? 1 : null, knockout: state.knockout ? KNOCKOUT_SUMMARY : null,
    }) });
  });
  await page.route("**/api/tournaments/t-g/groups/advancement", (route) => json({
    groups: state.knockout ? state.advancement : [], seeding: state.seeding || "cross", drawn: false,
  })(route));
  await page.route("**/api/tournaments/t-g/groups/knockout**", async (route) => {
    const body = route.request().postDataJSON();
    state.requests.push({ method: "POST", body });
    state.knockout = true;
    state.seeding = body.seeding;
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, stage_id: "s-ko", match_count: 8, filled_match_ids: [] }) });
  });
  await page.route("**/api/tournaments/t-g/groups/g-B/tie-decision", async (route) => {
    state.requests.push({ method: "TIE", body: route.request().postDataJSON() });
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, filled_match_ids: [] }) });
  });
  await page.route("**/api/tournaments/t-g?**", json(TOURNAMENT));
}

const ADVANCEMENT = [
  { group_key: "A", complete: true, places: { 1: "r-A1", 2: "r-A2" }, byes: [], ties: [] },
  { group_key: "B", complete: true, places: {}, byes: [], ties: [{ places: [1, 2, 3], registration_ids: ["r-B1", "r-B2", "r-B3"] }] },
  { group_key: "C", complete: false, places: {}, byes: [], ties: [] },
  { group_key: "D", complete: true, places: { 1: "r-D1" }, byes: [2], ties: [] },
];

test.describe("Verwaltung: K.-o.-Phase aus den Gruppen (#1778)", () => {
  test.beforeEach(async ({ page }) => { await mockSession(page); });

  test("legt den Baum mit Best of je Runde an – Gruppe Bo1, K.-o. Bo3, Finale Bo5", async ({ page }) => {
    const state = { knockout: false, advancement: ADVANCEMENT, requests: [] };
    await mockTournament(page, state);
    await page.goto("/admin/tournaments/t-g?tab=groups");
    const panel = page.getByTestId("gko-panel");
    await expect(panel).toBeVisible();

    // 4 Gruppen × 2 = 8 im Baum: Viertelfinale, Halbfinale, Finale.
    await expect(panel.getByLabel("Viertelfinale")).toBeVisible();
    await expect(panel.getByLabel("Finale", { exact: true })).toBeVisible();
    await page.getByTestId("gko-bo-group").fill("1");
    await page.getByTestId("gko-bo-knockout").fill("3");
    await page.getByTestId("gko-bo-round-3").fill("5");
    await page.getByTestId("gko-bronze").click();
    await expect(page.getByTestId("gko-path")).toHaveText(
      "Gruppen Bo1 → Viertelfinale Bo3 → Halbfinale Bo3 → Finale Bo5 → Platz 3 Bo5");

    await page.getByTestId("gko-create").click();
    await expect(page.getByText("K.-o.-Phase mit 8 Spielen angelegt.")).toBeVisible();
    expect(state.requests[0]).toEqual({ method: "POST", body: {
      per_group: 2, bronze_match: true, seeding: "cross",
      best_of: { group_best_of: 1, knockout_best_of: 3, best_of_rounds: [{ round: 3, best_of: 5 }], bronze_best_of: null },
    } });

    // Danach: Best of ändern statt anlegen, und die Übersicht „wer zieht ein“.
    await expect(page.getByTestId("gko-save-best-of")).toBeVisible();
    await expect(page.getByTestId("gko-bo-round-3")).toHaveValue("5");
    await expect(page.getByTestId("gko-group-A").getByTestId("gko-place")).toHaveText(["1.Spieler A1", "2.Spieler A2"]);
    await expect(page.getByTestId("gko-group-C").getByTestId("gko-group-state")).toHaveText("Läuft noch");
    await expect(page.getByTestId("gko-group-D").getByTestId("gko-byes")).toContainText("Freilos auf Platz 2");

    await page.getByTestId("gko-bo-round-2").fill("5");
    await page.getByTestId("gko-save-best-of").click();
    await expect(page.getByText(/1 Spiel behält seinen Wert/)).toBeVisible();
    expect(state.requests[1].method).toBe("PUT");
    expect(state.requests[1].body.best_of_rounds).toEqual([{ round: 2, best_of: 5 }, { round: 3, best_of: 5 }]);
  });

  test("Setzmuster Auslosung: geht mit an den Server, danach sagt der Kasten, wann gelost wird", async ({ page }) => {
    const state = { knockout: false, advancement: ADVANCEMENT, requests: [] };
    await mockTournament(page, state);
    await page.goto("/admin/tournaments/t-g?tab=groups");
    await page.getByTestId("gko-seeding").selectOption("draw");
    await page.getByTestId("gko-create").click();
    await expect(page.getByText("K.-o.-Phase mit 8 Spielen angelegt.")).toBeVisible();
    expect(state.requests[0].body.seeding).toBe("draw");
    await expect(page.getByTestId("gko-panel")).toContainText("Sind alle Gruppen fertig und alle Gleichstände entschieden, lost der Server");
  });

  test("Gleichstand: Reihenfolge festlegen nur mit Begründung", async ({ page }) => {
    const state = { knockout: true, advancement: ADVANCEMENT, requests: [] };
    await mockTournament(page, state);
    await page.goto("/admin/tournaments/t-g?tab=groups");
    const tie = page.getByTestId("gko-tie-B");
    await expect(tie).toBeVisible();
    await expect(tie.getByTestId("gko-tie-row")).toHaveText(["1.Spieler B1", "2.Spieler B2", "3.Spieler B3"]);

    const submit = page.getByTestId("gko-tie-submit-B");
    await expect(submit).toBeDisabled();
    // Spieler B3 ganz nach oben.
    await tie.getByRole("button", { name: "Spieler B3 nach oben" }).click();
    await tie.getByRole("button", { name: "Spieler B3 nach oben" }).click();
    await expect(tie.getByTestId("gko-tie-row")).toHaveText(["1.Spieler B3", "2.Spieler B1", "3.Spieler B2"]);
    await page.getByTestId("gko-tie-reason-B").fill("Losentscheid vor Ort");
    await expect(submit).toBeEnabled();
    await submit.click();
    await expect(page.getByText("Reihenfolge in Gruppe B festgelegt.")).toBeVisible();
    expect(state.requests).toEqual([{ method: "TIE", body: { order: ["r-B3", "r-B1", "r-B2"], reason: "Losentscheid vor Ort" } }]);
  });
});

const { test, expect } = require("@playwright/test");

// Das Dashboard als persönliche Startseite (#256): kommende Termine mit
// Anmeldestatus, offene Aktionen, die Jahreswertung, keine Link-Kacheln für
// Dinge, die schon im Menü stehen. Der Server ist nachgestellt.

const me = { id: "user-1", username: "Testplayer", display_name: "Test Player", role: "player" };

function inDays(days, hour = 18) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  date.setHours(hour, 0, 0, 0);
  return date.toISOString();
}

const dashboard = {
  me: {
    tournaments: [
      { id: "t-next", slug: "autumn-cup", title: "Autumn Cup", status: "registration_open", start_date: inDays(20), public_phase: { state: "registration", label: "Anmeldung offen" }, my_registration: { status: "approved" }, game: { display_name: "Rocket League" } },
      { id: "t-past", slug: "summer-cup", title: "Summer Cup", status: "results_published", start_date: inDays(-30), public_phase: { state: "finished", label: "Beendet" }, my_registration: { status: "approved" } },
    ],
    events: [
      { id: "e-past", slug: "opening", name: "Summer Opening", status: "completed", start_date: inDays(-60) },
    ],
    matches: [],
    staff_matches: [],
    actions: [
      { id: "tournament-checkin-t-next", type: "tournament_checkin", label: "Turnier Check-in offen", detail: "Autumn Cup", target_type: "tournament", target_id: "autumn-cup", priority: 10 },
    ],
  },
  season: { id: "s-1", slug: "2026", name: "Saison 2026", my_rank: 3, my_points: 42, participant_count: 20, leader: { display_name: "Anna", points: 99 } },
  stats: {},
};

test("das Dashboard zeigt einen kommenden Termin, keinen vergangenen, Aktionen und die Jahreswertung", async ({ page }) => {
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "{}" }));
  await page.route("**/api/sponsors**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(me) }));
  await page.route("**/api/notifications/me", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/prizes/me/open-count", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ count: 1 }) }));
  await page.route("**/api/mobile/dashboard", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(dashboard) }));
  await page.goto("/dashboard");
  const consent = page.getByRole("button", { name: /alle erlauben/i });
  if (await consent.count()) await consent.click();

  const dates = page.getByTestId("dashboard-timeline");
  await expect(dates.getByText("Autumn Cup", { exact: true })).toBeVisible();
  // Der eigene Stand als Zustands-Schild (#1306): „Du bist dabei“.
  await expect(dates.getByText("Du bist dabei", { exact: true })).toBeVisible();
  await expect(dates.getByText("Summer Cup", { exact: true })).toHaveCount(0);
  await expect(dates.getByText("Summer Opening", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("dashboard-timeline-t-next")).toHaveAttribute("href", "/tournaments/autumn-cup");

  const actions = page.getByTestId("dashboard-actions");
  await expect(actions.getByText("Turnier Check-in offen", { exact: true })).toBeVisible();
  await expect(actions.getByText("Gewinn abholen", { exact: true })).toBeVisible();
  await expect(page.getByTestId("dashboard-action-tournament-checkin-t-next")).toHaveAttribute("href", "/tournaments/autumn-cup");

  await expect(page.getByTestId("dashboard-season")).toContainText("Du: Platz 3 von 20 · 42 Punkte");
  await expect(page.getByTestId("dashboard-season")).toHaveAttribute("href", "/seasons/2026");

  // Keine Kacheln für Dinge aus dem Menü; was bleibt: Strafen und Daten.
  await expect(page.getByTestId("dashboard-profile-link")).toHaveCount(0);
  await expect(page.getByTestId("dashboard-teams-link")).toHaveCount(0);
  await expect(page.getByTestId("dashboard-achievements-link")).toHaveCount(0);
  await expect(page.getByTestId("dashboard-penalties-link")).toBeVisible();
  // Start, Profil, Einstellungen (#2753): keine zweite Liste der Gruppen, dafür zwei Knöpfe.
  await expect(page.getByTestId("dashboard-bereich")).toHaveCount(0);
  await expect(page.getByTestId("dashboard-einstellungen")).toHaveAttribute("href", "/einstellungen");
  await expect(page.getByTestId("dashboard-profile-view")).toHaveAttribute("href", "/u/me");
});

// #2753: oben der Löwen-Rahmen mit Level und Fortschritt; „Zu tun“ aus den Einstellungen steht im Start - der Gewinn nur einmal.
test("der Start zeigt Löwen-Rahmen, Level und Zu tun aus den Einstellungen", async ({ page }) => {
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "{}" }));
  await page.route("**/api/sponsors**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(me) }));
  await page.route("**/api/notifications/me", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/prizes/me/open-count", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ count: 1 }) }));
  await page.route("**/api/account/invoices", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ items: [], currency: "EUR", summary: { open_count: 1, overdue_count: 1, open_total: 25 } }) }));
  await page.route("**/api/achievements/me/summary", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ count: 4, points: 120, level: { level: 12, title: "Kämpfer", progress: 40, xp: 400, next_level_xp: 1000 } }) }));
  await page.route("**/api/mobile/dashboard", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(dashboard) }));
  await page.goto("/dashboard");
  const consent = page.getByRole("button", { name: /alle erlauben/i });
  if (await consent.count()) await consent.click();

  await expect(page.getByTestId("dashboard-avatar-frame")).toHaveAttribute("data-level", "12");
  await expect(page.getByTestId("dashboard-level")).toContainText("Level 12");
  await expect(page.getByTestId("dashboard-level-xp")).toHaveText("400 / 1.000 XP");

  const actions = page.getByTestId("dashboard-actions");
  await expect(actions.getByRole("heading", { name: "Zu tun" })).toBeVisible();
  await expect(page.getByTestId("dashboard-todo-rechnung")).toHaveAttribute("href", "/einstellungen/rechnungen");
  await expect(actions.getByText("Gewinn abholen", { exact: true })).toHaveCount(1);
  await expect(page.getByTestId("dashboard-todo-gewinn")).toHaveCount(0);
});

// „Discord verknüpfen“ (#2240): im Start über „Zu tun“, nur solange der Server es meldet; der Knopf führt zu Profil →
// Socials mit Discord, Wegklicken merkt der Server (30 Tage) - ohne seitliches Scrollen.
test("Discord verknüpfen steht über Zu tun, Wegklicken merkt der Server", async ({ page }) => {
  let closed = 0;
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "{}" }));
  await page.route("**/api/sponsors**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(me) }));
  await page.route("**/api/notifications/me", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/mobile/dashboard", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(dashboard) }));
  await page.route("**/api/me/discord-link-hint", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ show: true }) }));
  await page.route("**/api/me/discord-link-hint/close", (route) => { closed += 1; return route.fulfill({ contentType: "application/json", body: JSON.stringify({ show: false }) }); });
  await page.goto("/dashboard");
  const consent = page.getByRole("button", { name: /alle erlauben/i });
  if (await consent.count()) await consent.click();

  const hint = page.getByTestId("discord-link-hint");
  await expect(hint).toBeVisible();
  await expect(hint).toContainText("Rang-Rolle");
  await expect(page.getByTestId("discord-link-hint-link")).toHaveAttribute("href", "/einstellungen/profil?link=discord&tab=socials");
  const hintBox = await hint.boundingBox();
  const todoBox = await page.getByTestId("dashboard-actions").boundingBox();
  expect(hintBox.y).toBeLessThan(todoBox.y);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await page.getByTestId("discord-link-hint-close").click();
  await expect(hint).toHaveCount(0);
  await expect.poll(() => closed).toBe(1);
});

test("ohne Termine steht der Hinweis mit dem Weg zu den Events", async ({ page }) => {
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "{}" }));
  await page.route("**/api/sponsors**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(me) }));
  await page.route("**/api/notifications/me", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/mobile/dashboard", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ me: { tournaments: [], events: [], matches: [], staff_matches: [], actions: [] }, season: null, stats: {} }) }));
  await page.goto("/dashboard");
  const consent = page.getByRole("button", { name: /alle erlauben/i });
  if (await consent.count()) await consent.click();

  const dates = page.getByTestId("dashboard-timeline");
  await expect(dates.getByText(/Keine Termine/)).toBeVisible();
  await expect(dates.getByRole("link", { name: /zu den Events/i })).toHaveAttribute("href", "/events");
  await expect(page.getByTestId("dashboard-actions")).toHaveCount(0);
  await expect(page.getByTestId("dashboard-season")).toHaveCount(0);
});

// Rückmeldung (#1196): „Wie war …?“ steht als Zeile unter den offenen Aktionen und öffnet den Dialog mit Sternen.
test("die Frage nach dem Turnier öffnet den Dialog; abgeschickt wird mit Sternen", async ({ page }) => {
  const withFeedback = {
    ...dashboard,
    me: { ...dashboard.me, actions: [{ id: "feedback-tournament-t-past", type: "feedback", label: "Wie war der Summer Cup?", detail: "Kurz bewerten – das sieht nur der Verein", target_type: "feedback", target_id: "tournament:t-past", priority: 4 }] },
  };
  let sent = null;
  await page.route("**/api/**", (route) => route.fulfill({ contentType: "application/json", body: "{}" }));
  await page.route("**/api/sponsors**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(me) }));
  await page.route("**/api/notifications/me", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/mobile/dashboard", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(withFeedback) }));
  await page.route("**/api/feedback/open", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    items: [{ kind: "tournament", target_id: "t-past", title: "Summer Cup", question: "Wie war der Summer Cup?", day: "2026-09-01" }],
    tags: ["Ablauf", "Zeitplan", "Stimmung", "Technik", "Essen"], text_max: 280,
  }) }));
  await page.route("**/api/feedback/tournament/t-past", (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) });
  });
  await page.goto("/dashboard");
  const consent = page.getByRole("button", { name: /alle akzeptieren/i });
  if (await consent.count()) await consent.click();

  await page.getByTestId("dashboard-action-feedback-tournament-t-past").click();
  const dialog = page.getByTestId("feedback-dialog");
  await expect(dialog.getByText("Wie war der Summer Cup?")).toBeVisible();
  await expect(page.getByTestId("feedback-submit")).toBeDisabled();
  await page.getByTestId("feedback-star-5").click();
  await page.getByTestId("feedback-tag-Stimmung").click();
  await page.getByTestId("feedback-submit").click();
  await expect.poll(() => sent).toEqual({ stars: 5, tags: ["Stimmung"], text: "" });
  await expect(dialog).toHaveCount(0);
});

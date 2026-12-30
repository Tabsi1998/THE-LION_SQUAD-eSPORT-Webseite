const { test, expect } = require("@playwright/test");

// Übungsmodus für Helfer (#1685): die Tour durch das Übungsturnier am Handy (390 px) und Tablet (768 px) - Aufrufen,
// Starten, Ergebnis, Fast-Lap-Zeit, Auslosung und „Auf Anfang“. Der Hinweis bleibt beim Scrollen im Bild, das gemeinte
// Element ist hervorgehoben. Der Server ist nachgestellt: ein kleiner Stand im Speicher, wie routes/practice_routes.py.

const HELPER = { id: "helfer-1", username: "helfer", display_name: "Helfer", role: "player", has_staff_assignment: true, is_tournament_staff: true };
const WIDTHS = [[390, 844], [768, 1024]];

function initialState() {
  const match = (id, round, a, b, station, status, winner = null) => ({ id, round, players: [a, b], station_id: station, status, winner_id: winner });
  return {
    version: 0,
    players: ["Adler", "Biber", "Dachs", "Elch", "Fuchs", "Igel", "Luchs", "Otter"].map((name, i) => ({ id: `p${i + 1}`, name: `Testspieler ${name}` })),
    stations: [{ id: "s1", name: "Station 1" }, { id: "s2", name: "Station 2" }],
    drivers: [{ id: "d1", name: "Testfahrerin Mira" }, { id: "d2", name: "Testfahrer Nico" }, { id: "d3", name: "Testfahrerin Pia" }],
    matches: [
      match("m1", 1, "p1", "p2", "s1", "done", "p1"),
      match("m2", 1, "p3", "p4", "s2", "done", "p4"),
      match("m3", 1, "p5", "p6", "s1", "next"),
      match("m4", 1, "p7", "p8", "s2", "next"),
    ],
    drawn: false,
    laps: [],
  };
}

function view(state) {
  const first = state.matches.filter((m) => m.round === 1);
  const drawReady = !state.drawn && first.every((m) => m.status === "done");
  const best = {};
  for (const lap of state.laps) {
    const row = best[lap.driver_id] || (best[lap.driver_id] = { driver_id: lap.driver_id, best_ms: lap.time_ms, attempts: 0 });
    row.attempts += 1;
    row.best_ms = Math.min(row.best_ms, lap.time_ms);
  }
  return {
    ...state,
    practice: true,
    draw_ready: drawReady,
    pot: drawReady ? first.map((m) => m.winner_id) : [],
    finished: state.drawn && state.matches.every((m) => m.status === "done"),
    fastlap_board: Object.values(best).sort((a, b) => a.best_ms - b.best_ms),
  };
}

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  const json = (body) => (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
  await page.route("**/api/**", json({}));
  for (const path of ["sponsors**", "notifications/me", "games"]) await page.route(`**/api/${path}`, json([]));
  await page.route("**/api/friends", json({ incoming: [], friends: [], outgoing: [] }));
  await page.route("**/api/auth/me", json(HELPER));

  let state = initialState();
  await page.route("**/api/practice**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api\/practice/, "");
    if (request.method() === "GET") return json(view(state))(route);
    if (path === "/reset") {
      state = { ...initialState(), version: state.version + 1 };
      return json(view(state))(route);
    }
    const body = request.postDataJSON() || {};
    if (body.version !== state.version) return route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ detail: "veraltet" }) });
    const step = path.match(/^\/matches\/([a-z0-9-]+)\/(call|start|result)$/);
    if (step) {
      const match = state.matches.find((m) => m.id === step[1]);
      match.status = { call: "called", start: "running", result: "done" }[step[2]];
      if (step[2] === "result") match.winner_id = body.winner_id;
    } else if (path === "/draw") {
      const pot = state.matches.filter((m) => m.round === 1).map((m) => m.winner_id);
      state.matches.push({ id: "r2-1", round: 2, players: [pot[0], pot[1]], station_id: "s1", status: "next", winner_id: null });
      state.matches.push({ id: "r2-2", round: 2, players: [pot[2], pot[3]], station_id: "s2", status: "next", winner_id: null });
      state.drawn = true;
    } else if (path === "/fastlap") {
      state.laps.push({ driver_id: body.driver_id, time_ms: 84587, attempt: 1 });
    }
    state = { ...state, version: state.version + 1 };
    return json(view(state))(route);
  });
}

async function expectHintInView(page) {
  const hint = page.getByTestId("practice-tour");
  await expect(hint).toBeVisible();
  await expect(hint).toHaveCSS("opacity", "1");
  const box = await hint.boundingBox();
  const { height } = page.viewportSize();
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.y + box.height).toBeLessThanOrEqual(height + 1);
}

async function nextStep(page, key) {
  await page.getByTestId("practice-tour-next").click();
  await expect(page.getByTestId("practice-tour")).toHaveAttribute("data-step", key);
  await expectHintInView(page);
}

for (const [width, height] of WIDTHS) {
  test(`Übungsturnier (${width} px): Tour von Aufrufen bis Auslosung, dann auf Anfang`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockServer(page);
    await page.goto("/turniertag/uebung");

    await expect(page.getByTestId("practice-tour")).toHaveAttribute("data-step", "intro");
    await expectHintInView(page);

    await nextStep(page, "call");
    await expect(page.getByTestId("practice-call-m3")).toHaveClass(/ring-2/);
    await page.getByTestId("practice-call-m3").click();
    await expect(page.getByTestId("practice-tour-next")).toHaveText("Weiter");

    await nextStep(page, "start");
    await expect(page.getByTestId("practice-start-m3")).toHaveClass(/ring-2/);
    await page.getByTestId("practice-start-m3").click();

    await nextStep(page, "result");
    await page.getByTestId("practice-winner-m3-p5").click();
    await expect(page.getByTestId("practice-station-s1")).toContainText("Frei");

    await nextStep(page, "fastlap");
    await expect(page.getByTestId("practice-fastlap")).toHaveClass(/ring-2/);
    await page.getByTestId("practice-lap-time").fill("1:24,587");
    await page.getByTestId("practice-lap-submit").click();
    await expect(page.getByTestId("practice-lap-board")).toContainText("1:24,587");
    await expect(page.getByTestId("practice-driver")).toHaveValue("d2");

    await nextStep(page, "draw");
    await expect(page.getByTestId("practice-tour-next")).toHaveText("Überspringen");
    await page.getByTestId("practice-call-m4").click();
    await page.getByTestId("practice-start-m4").click();
    await page.getByTestId("practice-winner-m4-p8").click();
    await expect(page.getByTestId("practice-draw")).toContainText("Auslosung bereit · 4 Namen");
    await page.getByTestId("practice-draw-now").click();
    await expect(page.getByTestId("practice-match-r2-1")).toBeVisible();
    await expect(page.getByTestId("practice-tour-next")).toHaveText("Weiter");

    await nextStep(page, "end");
    await expect(page.getByTestId("practice-reset")).toHaveClass(/ring-2/);
    await page.getByTestId("practice-reset").click();
    await expect(page.getByTestId("practice-tour")).toHaveAttribute("data-step", "intro");
    await expect(page.getByTestId("practice-match-m3")).toContainText("Als Nächstes");
    await expect(page.getByTestId("practice-match-r2-1")).toHaveCount(0);
    await expect(page.getByTestId("practice-lap-board")).toHaveCount(0);
  });
}

// Der Hinweis blendet nur über Deckkraft und Weg ein; mit „Bewegung reduzieren“ hat er keinen Weg, schon im ersten Bild.
for (const reducedMotion of ["no-preference", "reduce"]) {
  test(`Übungsturnier: Hinweis blendet nur über opacity/transform ein (${reducedMotion})`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion });
    await page.setViewportSize({ width: 390, height: 844 });
    await mockServer(page);
    await page.goto("/turniertag/uebung");
    const hint = page.getByTestId("practice-tour");
    await expect(hint).toHaveCSS("opacity", "1");
    expect(await hint.evaluate((el) => getComputedStyle(el).transitionProperty)).toBe("opacity, transform");
    // Den Startzustand (vor dem Einblenden) nachstellen: ohne „shown“ steht der Hinweis tiefer - außer bei reduzierter Bewegung.
    const startY = await hint.evaluate((el) => {
      el.style.transition = "none";
      el.classList.replace("translate-y-0", "translate-y-1");
      return new window.DOMMatrixReadOnly(getComputedStyle(el).transform).m42;
    });
    expect(startY).toBe(reducedMotion === "reduce" ? 0 : 4);
  });
}

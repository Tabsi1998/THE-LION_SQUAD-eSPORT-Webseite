const { test, expect } = require("@playwright/test");

// Teilnehmer als Gesichter auf der Event-Seite (#2676): dasselbe Raster wie bei Turnieren (#1330) - Kopfzeile mit Balken
// als einzige Stelle für die Zahlen („6 Anmeldungen · 8 Plätze belegt · 22 frei“, beim Einlass „6 von 8 Personen da ·
// 2 fehlen noch“), Bild und Name, „+2 Begleitung“ unter dem Namen.
// Bei 390 und 1440 px: keine Seite breiter als das Fenster, kein Name und keine Zeile aus ihrer Kachel, nie „…“, Spalten
// 2 bzw. 4. Dazu der schlimmste Fall (lange Namen, ein Wort ohne Leerzeichen, gelöschtes Konto, ohne Bild, viele
// Begleitungen), 0 und 200 Teilnehmer. Server nachgestellt, nur erfundene Namen, Bilder sind erzeugte Farbflächen. Mit
// SHOT_DIR legt der Test Bilder für die Abnahme ab (kein Bildvergleich mit Goldwerten).

const NOW = new Date("2026-11-30T10:00:00+01:00");
const COLUMNS = { 390: 2, 1440: 4 };
const SHOT_STYLE = "header, nav, .fixed { visibility: hidden !important; }";
const USER = { id: "u-ich", username: "probe-ich", display_name: "Probe Ich", role: "player", roles: ["player"], areas: [] };
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const face = (index) => `/uploads/probe-face-${index}.svg`;
const person = (id, name, extra = {}) => ({ id, user_id: `u-${id}`, display_name: name, status: "registered", seat_count: 1, companion_count: 0, avatar_url: null, ...extra });

// Der Normalfall: drei mit Bild, zwei ohne (Profil verborgen bzw. kein Bild), eine mit Begleitung, du dabei.
const NORMAL = [
  person("a", "NeonFalke", { avatar_url: face(1) }),
  person("b", "KurvenKönigin", { avatar_url: face(2), seat_count: 3, companion_count: 2 }),
  person("c", "Pixelpilot"),
  person("ich", "Probe Ich", { user_id: USER.id, avatar_url: face(4) }),
  person("e", "Bananenblitz", { avatar_url: face(5) }),
  person("f", "Rundenrakete"),
];

// Der schlimmste Fall (break-ui): lange Namen mit Bindestrich (Konto: höchstens 50 Zeichen), ein langes Wort ohne
// Leerzeichen, ein ganz kurzer Name, Emoji am Anfang, Sonderzeichen, ein gelöschtes Konto, kein Name, sehr viele
// Begleitungen, dazu ein Eintrag an der Tür mit 80 Zeichen und 20 Begleitpersonen (die Grenzen des Servers) - je Kachel
// ein anderer Bruch.
const WORST = [
  person("w1", "Maximiliane-Theresia von Hohenwart-Schönbrunner", { avatar_url: face(7), seat_count: 10, companion_count: 9 }),
  person("w2", "Donaudampfschifffahrtskapitänin", { seat_count: 2, companion_count: 1 }),
  person("w3", "Jo"),
  person("w4", "🦁 Löwenherz", { avatar_url: face(9) }),
  person("w5", "Gelöschter User", { deleted: true }),
  person("w6", "Ŝtefanija Ołowiańska-Žukauskaitė", { avatar_url: face(11), seat_count: 4, companion_count: 3 }),
  person("w7", "", { display_name: null }),
  person("w8", "x"),
  person("w9", "Familie Wiśniewska-Kowalczyk samt Freundinnen aus der Volksschule Telfs-Markt", { seat_count: 21, companion_count: 20 }),
];

const MANY = Array.from({ length: 200 }, (_, index) => person(`m${index + 1}`, `Probe ${index + 1}`, { avatar_url: index % 3 ? face(index) : null }));

function seatsOf(rows) {
  return rows.reduce((sum, row) => sum + row.seat_count, 0);
}

function event({ rows, waitlist = [], phase = "registration_open", status = "registration_open", max = 30, checkedIn = 0, mine = false }) {
  const reserved = seatsOf(rows);
  return {
    id: "e-faces", slug: "gesichter-lan", name: "Gesichter-LAN", status, visibility: "public", event_type: "lan_party", show_participants: true,
    start_date: "2026-12-05T10:00:00+01:00", end_date: "2026-12-05T22:00:00+01:00", location: "Vereinsheim", has_registration: true,
    max_participants: max, allow_companions: true, max_companions_per_registration: 9,
    public_phase: { state: phase, label: phase === "live" ? "Läuft" : "Anmeldung offen" },
    registration_summary: {
      registered_count: rows.length, reserved_seats: reserved, companion_count: reserved - rows.length, waitlist_count: waitlist.length,
      checked_in_count: rows.filter((row) => row.status === "checked_in").length, checked_in_seats: checkedIn, spots_left: Math.max(0, max - reserved),
      // Wie der Server (#2676): Einlass nur nach Beginn bzw. im Check-in und mit jemandem drinnen.
      admission_active: checkedIn > 0 && ["check_in", "live", "day_break", "paused"].includes(phase),
    },
    registrations: rows, waitlist_registrations: waitlist, participant_view: "public",
    own_registration: mine ? { id: "ich", status: "registered", seat_count: 1, companion_count: 0, can_cancel: true } : null,
    sponsors: [], albums: [], news: [], f1_challenges: [], partners: [], tournaments: [],
  };
}

const EINLASS_ROWS = NORMAL.map((row) => (["c", "f"].includes(row.id) ? row : { ...row, status: "checked_in" }));
const STATES = {
  vor: {
    event: event({ rows: NORMAL, mine: true, waitlist: [person("w", "Ella Wartend", { status: "waitlist", avatar_url: face(12) })] }),
    summary: "6 Anmeldungen · 8 Plätze belegt · 22 frei · 1 auf der Warteliste", user: USER,
  },
  einlass: {
    event: event({ rows: EINLASS_ROWS, phase: "live", status: "live", checkedIn: seatsOf(EINLASS_ROWS.filter((row) => row.status === "checked_in")) }),
    summary: "6 von 8 Personen da · 2 fehlen noch",
  },
  schlimm: { event: event({ rows: WORST, max: 60 }), summary: "9 Anmeldungen · 42 Plätze belegt · 18 frei" },
};

/** Eine Farbfläche statt eines Fotos - kein echtes Bild. */
function faceSvg(url) {
  const index = Number((url.match(/-(\d+)\.svg/) || [])[1] || 0);
  const hue = (index * 47) % 360;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" fill="hsl(${hue} 55% 38%)"/><circle cx="32" cy="26" r="11" fill="hsl(${hue} 40% 70%)"/><rect x="14" y="42" width="36" height="22" rx="11" fill="hsl(${hue} 40% 70%)"/></svg>`;
}

async function mock(page, state) {
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route(/\/uploads\/probe-/, (route) => route.fulfill({ status: 200, contentType: "image/svg+xml", body: faceSvg(route.request().url()) }));
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path.includes("/uploads/probe-")) return route.fulfill({ status: 200, contentType: "image/svg+xml", body: faceSvg(path) });
    if (path.startsWith("/api/changes")) return route.abort();
    if (path === "/api/auth/me") return state.user ? route.fulfill(json(state.user)) : route.fulfill(json({}, 401));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/events/gesichter-lan") return route.fulfill(json(state.event));
    if (path === "/api/events/gesichter-lan/friends") return route.fulfill(json({ sharing: true, hint: false, friends: [] }));
    if (request.method() === "GET") return route.fulfill(json({}));
    return route.abort();
  });
}

/** Spalten des Rasters, Teile außerhalb ihrer Kachel oder abgeschnitten, Breite der Seite. */
function layout(page, listTestId = "event-participants-list") {
  return page.evaluate((testId) => {
    const cards = [...document.querySelectorAll(`[data-testid='${testId}'] > li`)];
    const firstTop = Math.round(cards[0].getBoundingClientRect().top);
    const columns = cards.filter((card) => Math.round(card.getBoundingClientRect().top) === firstTop).length;
    const outside = cards.flatMap((card) => {
      const box = card.getBoundingClientRect();
      return [card.querySelector(".tls-participant__name"), ...card.querySelectorAll(".tls-participant__meta"), card.querySelector(".tls-status-chip"), card.querySelector(".tls-you-tag")]
        .filter(Boolean)
        .filter((part) => {
          const own = part.getBoundingClientRect();
          const cut = part.scrollWidth > part.clientWidth + 1 || getComputedStyle(part).textOverflow === "ellipsis" || /…$/.test(part.textContent.trim());
          return cut || own.left < box.left - 0.5 || own.right > box.right + 0.5;
        })
        .map((part) => `${card.dataset.testid}: ${part.textContent}`);
    });
    // Das Bild bleibt rund und gleich groß, egal wie lang der Name ist.
    const squashed = cards.map((card) => card.querySelector(".tls-participant__face").getBoundingClientRect())
      .filter((rect) => Math.abs(rect.width - rect.height) > 0.5).length;
    return { columns, outside, squashed, overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
  }, listTestId);
}

test.describe("Teilnehmer als Gesichter am Event", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breite wird hier selbst gesetzt");

  for (const [name, state] of Object.entries(STATES)) {
    for (const width of [390, 1440]) {
      test(`Zustand „${name}“ bei ${width} px: Kopfzeile, Raster, nichts abgeschnitten`, async ({ page }) => {
        await page.setViewportSize({ width, height: width < 768 ? 2400 : 1600 });
        await mock(page, state);
        // Standbilder: Bewegung reduziert - der Balken steht sofort auf seinem Stand.
        await page.emulateMedia({ reducedMotion: "reduce" });
        await page.goto("/events/gesichter-lan");
        const section = page.getByTestId("event-participants");
        await section.scrollIntoViewIfNeeded();
        // Die eine Stelle für die Zahlen (#2676): keine Kacheln „Reserviert/Anmeldungen/Begleitp.“, kein „Freie Plätze“.
        await expect(page.getByTestId("event-participants-summary").locator("p > span[aria-hidden='true']")).toHaveText(state.summary);
        await expect(page.getByTestId("event-registration-stats")).toHaveCount(0);
        await expect(page.getByTestId("event-yours")).not.toContainText("Freie Plätze");
        await expect.poll(() => page.getByTestId("event-participants-bar").evaluate((bar) => bar.getBoundingClientRect().width)).toBeGreaterThan(0);
        await expect(page.locator("[data-testid='event-participants-list'] .tls-participant__face img").first()).toBeVisible();
        const facts = await layout(page);
        expect(facts.columns).toBe(Math.min(COLUMNS[width], state.event.registrations.length));
        expect(facts.outside).toEqual([]);
        expect(facts.squashed).toBe(0);
        expect(facts.overflow).toBeLessThanOrEqual(1);
        if (name === "einlass") {
          await expect(page.getByTestId("event-count-missing")).toHaveText("2 fehlen noch");
          await expect(page.locator("[data-testid='event-participants'] .tls-participant__check")).toHaveCount(4);
          await expect(page.getByTestId("participant-missing-c")).toHaveText("Fehlt noch");
        }
        if (name === "vor") {
          await expect(page.getByTestId("event-participant-ich")).toHaveClass(/tls-you/);
          await expect(page.getByTestId("event-participant-plus-b")).toHaveText("+2 Begleitung");
          await expect(page.locator("[data-testid='event-participants'] .tls-status-chip")).toHaveCount(0);
          const waitlist = await layout(page, "event-waitlist-participants-list");
          expect(waitlist.outside).toEqual([]);
        }
        if (name === "schlimm") {
          await expect(page.getByTestId("event-participant-plus-w1")).toHaveText("+9 Begleitung");
          await expect(page.getByTestId("event-participant-plus-w9")).toHaveText("+20 Begleitung");
          await expect(page.getByTestId("event-participant-w7")).toContainText("Teilnehmer");
          // Gelöschtes Konto: ein neutrales Symbol statt „GU“.
          await expect(page.getByTestId("participant-deleted-w5")).toBeVisible();
          await expect(page.getByTestId("event-participant-w5").locator(".tls-participant__face")).not.toContainText("GU");
        }
        // Der ganze Kasten „Dein Event“: Zahlen darüber und Liste zusammen.
        if (process.env.SHOT_DIR) await page.getByTestId("event-yours").screenshot({ path: `${process.env.SHOT_DIR}/event-${name}-${width}.png`, style: SHOT_STYLE });
      });
    }
  }

  test("0 Teilnehmer: keine Kacheln, die Kopfzeile nennt die freien Plätze", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 1600 });
    await mock(page, { event: event({ rows: [] }) });
    await page.goto("/events/gesichter-lan");
    await expect(page.getByTestId("event-participants-summary").locator("p > span[aria-hidden='true']")).toHaveText("Noch keine Anmeldung · 30 Plätze frei");
    await expect(page.getByTestId("event-participants-list")).toHaveCount(0);
    await expect(page.getByTestId("event-registration-stats")).toHaveCount(0);
  });

  for (const width of [390, 1440]) {
    test(`200 Teilnehmer bei ${width} px: zwölf zu sehen, „+188 weitere“ deckt gestaffelt auf, nichts läuft über`, async ({ page }) => {
      await page.setViewportSize({ width, height: 1000 });
      await mock(page, { event: event({ rows: MANY, max: 250 }) });
      await page.goto("/events/gesichter-lan");
      const list = page.getByTestId("event-participants-list");
      await list.scrollIntoViewIfNeeded();
      await expect(page.getByTestId("event-count-seats")).toHaveText("200 Plätze belegt");
      await expect(page.getByTestId("event-count-free")).toHaveText("50 frei");
      await expect(list.locator("> li")).toHaveCount(12);
      await page.getByTestId("event-participants-more").click();
      await expect(list.locator("> li")).toHaveCount(200);
      // Gestaffelt, aber höchstens acht Stufen: die letzte Kachel wartet nicht 188 × 35 ms.
      const steps = await list.locator("> li.tls-participant--revealed").evaluateAll((cards) => cards.map((card) => Number(card.style.getPropertyValue("--tls-reveal-step"))));
      expect(steps).toHaveLength(188);
      expect(Math.max(...steps)).toBe(8);
      expect(await list.locator("> li").nth(11).evaluate((card) => card.classList.contains("tls-participant--revealed"))).toBe(false);
      // Der Knopf ist weg: Der Fokus steht auf der ersten neu sichtbaren Kachel.
      await expect.poll(() => page.evaluate(() => document.activeElement?.dataset?.participantId)).toBe("m13");
      await expect.poll(() => list.locator("> li").last().evaluate((card) => getComputedStyle(card).opacity)).toBe("1");
      const facts = await layout(page);
      expect(facts.columns).toBe(COLUMNS[width]);
      expect(facts.outside).toEqual([]);
      expect(facts.overflow).toBeLessThanOrEqual(1);
    });
  }

  test("Bewegung reduzieren: aufgedeckte Kacheln stehen sofort, der Balken springt nicht erst", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 1000 });
    await mock(page, { event: event({ rows: MANY.slice(0, 20), max: 30 }) });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/events/gesichter-lan");
    await page.getByTestId("event-participants-more").click();
    const revealed = page.locator("[data-testid='event-participants-list'] > li.tls-participant--revealed");
    await expect(revealed).toHaveCount(8);
    expect(await revealed.evaluateAll((cards) => cards.map((card) => getComputedStyle(card).animationName))).toEqual(Array(8).fill("none"));
    expect(await page.getByTestId("event-participants-bar").evaluate((bar) => getComputedStyle(bar).transitionDuration)).toMatch(/^0s$|^0\.00001s$|^1e-05s$/);
  });
});

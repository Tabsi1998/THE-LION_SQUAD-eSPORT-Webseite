const { test, expect } = require("@playwright/test");

// Teilnehmer als Gesichter (#1330) auf der Turnierseite: Kopfzeile „12 eingecheckt · 1 fehlt noch“ mit Balken, Raster
// mit Bild und Name, Häkchen statt Schild. Bei 360, 390, 768, 1440 und 2560 px: keine Seite breiter als das Fenster,
// kein Name und kein Schild aus seiner Kachel, Spalten 2/2/3/4/5. Server nachgestellt, nur erfundene Namen, Bilder sind
// erzeugte Farbflächen. Mit SHOT_DIR legt der Test Bilder für die Abnahme ab (kein Bildvergleich mit Goldwerten).

const NOW = new Date("2026-11-30T10:00:00+01:00");
const HOUR = 60 * 60 * 1000;
const at = (offsetMs) => new Date(NOW.getTime() + offsetMs).toISOString();
const COLUMNS = { 360: 2, 390: 2, 768: 3, 1440: 4, 2560: 5 };
// Für die Standbilder: Kopf- und Fußleiste (fest am Rand) nicht über die Liste legen.
const SHOT_STYLE = "header, nav, .fixed { visibility: hidden !important; }";
const ME = { id: "probe-user", username: "probespieler", display_name: "Probe Spieler", role: "player" };

const CONSENT = () => window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
  essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
  saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
}));

const NAMES = ["NeonFalke", "Der unglaublich schnelle Kartfahrer", "LuckyLion", "🦁 Löwenherz", "DriftDaniel", "BoostBernd", "TurboTom",
  "SchnellSchnecke", "Probe Zwölf", "KurvenKönigin", "Pixelpilot", "Bananenblitz", "Rundenrakete"];
const avatar = (index) => (index % 3 === 2 ? null : `/uploads/probe-face-${index}.svg`);
const solo = (statusOf) => NAMES.map((name, index) => ({
  id: `r${index + 1}`, display_name: name, status: statusOf(index), seed: index + 1, user_id: index === 3 ? ME.id : `u${index + 1}`,
  user: { id: `u${index + 1}`, display_name: name, avatar_url: avatar(index) },
}));
const TEAMS = ["Probe Rudel", "Neon Kings", "Turbo Truppe", "Die sehr lange benannte Kart-Gemeinschaft", "Pixel Piloten", "Kurven Krew"];

function tournament(extra) {
  return {
    id: "t-faces", slug: "gesichter-cup", title: "Gesichter-Cup", start_date: at(3 * HOUR), max_participants: 16, participant_count: 13,
    format: "single_elimination", game: { display_name: "Mario Kart World" }, team_mode: "solo", ...extra,
  };
}

const CHECK_IN = { status: "check_in", public_phase: { state: "check_in", label: "Check-in offen", target_at: at(2 * HOUR), countdown_kind: "check_in_closes" } };
const STATES = {
  vor: { tournament: tournament({ status: "registration_open", public_phase: { state: "registration_open", label: "Anmeldung offen" } }), registrations: solo((index) => (index === 12 ? "pending" : "approved")), rest: "4 Plätze frei" },
  teils: { tournament: tournament(CHECK_IN), registrations: solo((index) => (index === 4 ? "approved" : index === 12 ? "waitlist" : "checked_in")), rest: "1 fehlt noch", user: ME },
  alle: { tournament: tournament(CHECK_IN), registrations: solo(() => "checked_in"), rest: "alle da" },
  team: {
    tournament: tournament({ ...CHECK_IN, team_mode: "team", team_size: 4, max_participants: 8, participant_count: 6 }),
    registrations: TEAMS.map((name, index) => ({
      id: `r${index + 1}`, display_name: name, status: index === 2 ? "approved" : "checked_in", seed: index + 1, team_id: `tm${index + 1}`,
      team: { id: `tm${index + 1}`, name, tag: name.split(" ").map((word) => word[0]).join("").slice(0, 3).toUpperCase(), member_count: 4, logo_url: index % 2 ? null : `/uploads/probe-logo-${index}.svg` },
      is_mine: index === 1,
    })),
    rest: "1 fehlt noch",
    user: ME,
  },
};

/** Eine Farbfläche statt eines Fotos - kein echtes Bild. */
function faceSvg(url) {
  const index = Number((url.match(/-(\d+)\.svg/) || [])[1] || 0);
  const hue = (index * 47) % 360;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" fill="hsl(${hue} 55% 38%)"/><circle cx="32" cy="26" r="11" fill="hsl(${hue} 40% 70%)"/><rect x="14" y="42" width="36" height="22" rx="11" fill="hsl(${hue} 40% 70%)"/></svg>`;
}

async function mock(page, state) {
  await page.addInitScript(CONSENT);
  await page.clock.install({ time: NOW });
  await page.route(/\/uploads\/probe-/, (route) => route.fulfill({ status: 200, contentType: "image/svg+xml", body: faceSvg(route.request().url()) }));
  await page.route("**/api/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    const json = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname.includes("/uploads/probe-")) return route.fulfill({ status: 200, contentType: "image/svg+xml", body: faceSvg(pathname) });
    if (pathname.startsWith("/changes")) return route.abort();
    if (pathname === "/auth/me") return state.user ? json(state.user) : route.fulfill({ status: 401, contentType: "application/json", body: "{}" });
    if (pathname === "/tournaments/gesichter-cup") return json(state.tournament);
    if (pathname === "/tournaments/t-faces/registrations") return json(state.registrations);
    const objects = ["/settings/public", "/home/about", "/chats/unread", "/seasonal/active", "/friends"];
    return json(objects.includes(pathname) ? {} : []);
  });
}

/** Spalten des Rasters, Kacheln und Teile außerhalb ihrer Kachel, Breite der Seite. */
function layout(page) {
  return page.evaluate(() => {
    const cards = [...document.querySelectorAll("[data-testid='tournament-participants-list'] > li")];
    const firstTop = Math.round(cards[0].getBoundingClientRect().top);
    const columns = cards.filter((card) => Math.round(card.getBoundingClientRect().top) === firstTop).length;
    const outside = cards.flatMap((card) => {
      const box = card.getBoundingClientRect();
      return [card.querySelector(".tls-participant__name"), card.querySelector(".tls-participant__meta"), card.querySelector(".tls-status-chip"), card.querySelector(".tls-you-tag")]
        .filter(Boolean)
        .filter((part) => {
          const own = part.getBoundingClientRect();
          const cut = part.scrollWidth > part.clientWidth + 1 || getComputedStyle(part).textOverflow === "ellipsis";
          return cut || own.left < box.left - 0.5 || own.right > box.right + 0.5;
        })
        .map((part) => `${card.dataset.testid}: ${part.textContent}`);
    });
    return { columns, outside, overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
  });
}

for (const [width, columns] of Object.entries(COLUMNS)) {
  test(`teils eingecheckt bei ${width} px: ${columns} Spalten, nichts abgeschnitten, Kopfzeile zählt`, async ({ page }) => {
    await page.setViewportSize({ width: Number(width), height: 900 });
    await mock(page, STATES.teils);
    await page.goto("/tournaments/gesichter-cup");
    const section = page.getByTestId("tournament-participants");
    await section.scrollIntoViewIfNeeded();
    await expect(page.getByTestId("tournament-participants-count")).toHaveText("11");
    await expect(page.getByTestId("tournament-participants-rest")).toHaveText("1 fehlt noch");
    await expect(page.getByTestId("participant-missing-r5")).toHaveText("Fehlt noch");
    await expect(page.getByTestId("status-waitlist")).toHaveText("Warteliste");
    await expect(page.locator(".tls-participant__check")).toHaveCount(11);
    await expect(page.getByTestId("tournament-participant-r4")).toHaveClass(/tls-you/);
    const facts = await layout(page);
    expect(facts.columns).toBe(columns);
    expect(facts.outside).toEqual([]);
    expect(facts.overflow).toBeLessThanOrEqual(1);
  });
}

for (const [name, state] of Object.entries(STATES)) {
  for (const width of [390, 1440]) {
    test(`Zustand „${name}“ bei ${width} px: Kopfzeile und Raster`, async ({ page }) => {
      // Hoch genug, dass die ganze Liste zwischen Kopf- und Fußleiste steht.
      await page.setViewportSize({ width, height: width < 768 ? 2400 : 1400 });
      await mock(page, state);
      // Standbilder: Bewegung reduziert - der Balken steht sofort auf seinem Stand.
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goto("/tournaments/gesichter-cup");
      const section = page.getByTestId("tournament-participants");
      await section.scrollIntoViewIfNeeded();
      await expect(page.getByTestId("tournament-participants-rest")).toHaveText(state.rest);
      // Der Balken steht auf seinem Stand.
      await expect.poll(() => page.getByTestId("tournament-participants-bar").evaluate((bar) => bar.getBoundingClientRect().width)).toBeGreaterThan(0);
      const facts = await layout(page);
      expect(facts.outside).toEqual([]);
      expect(facts.overflow).toBeLessThanOrEqual(1);
      if (process.env.SHOT_DIR) await section.screenshot({ path: `${process.env.SHOT_DIR}/${name}-${width}.png`, style: SHOT_STYLE });
    });
  }
}

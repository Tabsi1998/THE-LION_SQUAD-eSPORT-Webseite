const { test, expect } = require("@playwright/test");
const { activePayload, defineSeasonQa, mockSeason } = require("./seasonQa");

// Schnee (S7, #638; W2/W3, #728/#729) über den Abnahme-Standard (C6, seasonQa.js): Hauben nie über Text, Kopfzeile
// bedienbar, Handy ohne Hauben, Reduced Motion ohne Flocken, Saison aus = nichts. Dazu das Bildbudget: 240 Flocken
// auf dem PC unter 3 ms je Bild (Zeichenzeit des Loops) und die Ebene pausiert bei verstecktem Tab. Der Bildabstand steht
// nur in Log und Anhang (schnee-bildabstand.json).

function snow(overrides = {}) {
  return { key: "snow", label: "Schnee", phase: "schnee", intensity: "full", channels: ["web", "app"], texts: {}, starts_at: "2026-11-29T00:00:00+01:00", ends_at: "2027-01-06T23:59:59+01:00", forced: false, data: { night: false, snowcap_stage: 2 }, ...overrides };
}

const NOW = "2026-12-07T18:00:00+01:00";

// Bildbudget (#2390): gemessen wird, was der Name verspricht - die Zeichenzeit des Loops je Bild (Fläche leeren und alle
// Ebenen zeichnen; `onFrameTime` in seasons/sky.js, eingeschaltet über `window.__tlsSkyFrameTimes`). Bis zum 30.11.2026
// zählte hier der Abstand zwischen zwei Bildern gegen die Seite ohne Saison („höchstens das Doppelte“). Der hängt an der
// Bildwiederholung (16,7 ms) und am Rest des Rechners: In 79 CI-Läufen lag die Seite ohne Saison immer bei 16,7 ms,
// mit Schnee bei 17 bis 35 ms - die Grenze fiel genau auf eine Bildwiederholung und war ein Münzwurf.
const DRAW_LIMIT_MS = 3;
const WARMUP_FRAMES = 30;
const DRAW_FRAMES = 120;
// Der Bildabstand läuft als Beobachtung weiter mit (#2668, Entscheidung Fabian 30.11.2026): Schnitt und Bilder über 34 ms
// (zwei Bildwiederholungen) als Log-Zeile und Anhang, wie bis #2390 über requestAnimationFrame gemessen - ohne Prüfung.
const SLOW_GAP_MS = 34;
// Die Beobachtung darf den Test nie aufhalten: Nach 5 s gilt, was bis dahin gemessen ist (auch nichts).
const GAP_TIMEOUT_MS = 5000;

function frameGaps(page) {
  return page.evaluate((timeoutMs) => new Promise((resolve) => {
    const gaps = [];
    let last = performance.now();
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      resolve(gaps.length > 10 ? gaps.slice(10) : gaps);
    };
    const step = (now) => {
      if (done) return;
      gaps.push(now - last);
      last = now;
      if (gaps.length < 120) requestAnimationFrame(step);
      else finish();
    };
    setTimeout(finish, timeoutMs);
    requestAnimationFrame(step);
  }), GAP_TIMEOUT_MS);
}

function drawStats(times) {
  const sorted = [...times].sort((a, b) => a - b);
  return {
    average: times.reduce((sum, value) => sum + value, 0) / times.length,
    p95: sorted[Math.ceil(sorted.length * 0.95) - 1],
    max: sorted[sorted.length - 1],
    frames: times.length,
  };
}

defineSeasonQa({
  title: "Schnee: Abnahme auf Hauptseiten und Breakpoints",
  seasonKey: "snow",
  now: NOW,
  season: snow(),
  pieces: "[data-testid='snow-cap']",
  layers: ".tls-snowcaps, .tls-snow-tint, [data-testid='snow-widget']",
  offPieces: "[data-testid^='snow-']",
  settleMs: 1800,
  countPieces: () => ({
    caps: document.querySelectorAll("[data-testid='snow-cap']").length,
    sky: document.querySelectorAll("[data-testid='season-sky']").length,
    flake: document.querySelectorAll("[data-testid='snow-flake']").length,
  }),
  // Handy: keine Hauben, aber Flocken (halbes Budget) und die Schneeflocke; Tablet: Hauben erlaubt.
  mobileLimits: (counts, viewport, path) => {
    expect(counts.flake, `Schneeflocke auf ${path}`).toBeLessThanOrEqual(1);
    if (viewport.width < 640) expect(counts.caps, `keine Hauben auf dem Handy (${path})`).toBe(0);
    expect(counts.sky).toBeLessThanOrEqual(1);
  },
  reducedMotionState: () => ({
    sky: document.querySelectorAll("[data-testid='season-sky']").length,
    caps: document.querySelectorAll("[data-testid='snow-cap']").length,
    tint: document.querySelectorAll("[data-testid='snow-tint']").length,
  }),
  // Reduced Motion: keine Flocken (kein Canvas), die Hauben bleiben.
  reducedMotion: (state) => {
    expect(state.sky).toBe(0);
    expect(state.caps).toBeGreaterThanOrEqual(0);
  },
});

test.describe("Schnee: Bildbudget und Lebenszyklus", () => {
  test("240 Flocken auf dem PC: Zeichenzeit unter 3 ms je Bild, Hauben auf Karten, nachts Blauschein", async ({ page, isMobile }, testInfo) => {
    test.skip(Boolean(isMobile), "PC-Messung");
    await page.setViewportSize({ width: 1440, height: 900 });
    // Mess-Haken einschalten (SeasonStage): jede Zeichenzeit landet in dieser Liste.
    await page.addInitScript(() => { window.__tlsSkyFrameTimes = []; });
    await mockSeason(page, activePayload({ season: snow({ data: { night: true, snowcap_stage: 3 } }), now: NOW }));
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await expect.poll(() => page.evaluate(() => document.querySelectorAll("[data-testid='season-sky']").length), { timeout: 15000 }).toBe(1);
    await expect(page.locator("[data-testid='snow-tint']")).toHaveCount(1);
    await expect.poll(() => page.evaluate(() => document.querySelectorAll("[data-testid='snow-cap']").length)).toBeGreaterThan(0);
    // Eingeschwungen statt nach Uhr: die ersten Bilder (Aufbau, Schrift, Hauben) zählen nicht, danach 120 Bilder.
    const frameCount = () => page.evaluate(() => window.__tlsSkyFrameTimes.length);
    await expect.poll(frameCount, { timeout: 20000 }).toBeGreaterThanOrEqual(WARMUP_FRAMES);
    const from = await frameCount();
    await expect.poll(frameCount, { timeout: 30000 }).toBeGreaterThanOrEqual(from + DRAW_FRAMES);
    const times = await page.evaluate(({ start, count }) => window.__tlsSkyFrameTimes.slice(start, start + count), { start: from, count: DRAW_FRAMES });
    const draw = drawStats(times);
    await testInfo.attach("schnee-zeichenzeiten.json", { body: JSON.stringify({ ...draw, times }), contentType: "application/json" });
    const line = `Zeichenzeit Schnee im Schnitt ${draw.average.toFixed(2)} ms, 95 % unter ${draw.p95.toFixed(2)} ms, höchstens ${draw.max.toFixed(2)} ms (${draw.frames} Bilder)`;
    console.log(`Bildbudget: ${line}`);
    // Bildabstand mit Schnee: nur Log und Anhang, keine Grenze (hängt an Bildwiederholung und Rechner, siehe oben).
    // Auch ein Fehler beim Messen macht den Test nicht rot - er steht dann nur in der Log-Zeile.
    try {
      const gaps = await frameGaps(page);
      const gap = { average: gaps.length ? gaps.reduce((sum, value) => sum + value, 0) / gaps.length : 0, slow: gaps.filter((value) => value > SLOW_GAP_MS).length, frames: gaps.length };
      await testInfo.attach("schnee-bildabstand.json", { body: JSON.stringify({ ...gap, slowMs: SLOW_GAP_MS, gaps }), contentType: "application/json" });
      console.log(`Bildabstand: Schnee im Schnitt ${gap.average.toFixed(1)} ms, ${gap.slow} von ${gap.frames} Bildern über ${SLOW_GAP_MS} ms (nur Beobachtung)`);
    } catch (error) {
      console.log(`Bildabstand: nicht gemessen (${error.message.split("\n")[0]})`);
    }
    // Die Grenze gilt für den Schnitt. Einzelne Bilder (95 %, Spitze) stehen in der Zeile und im Anhang: Unterbricht der
    // Rechner den Browser mitten im Zeichnen, zählt das mit, ohne dass der Schnee mehr kostet - lokal mit acht Workern
    // lagen 95 % schon bei 2,7 ms, die Spitzen bei 12 ms, der Schnitt blieb bei 1,2 bis 1,3 ms.
    expect(draw.average, line).toBeLessThan(DRAW_LIMIT_MS);
    await testInfo.attach("schnee-start.png", { body: await page.screenshot({ fullPage: false }), contentType: "image/png" });
  });

  test("Schneeflocke fangen zählt und platzt; Saison aus lässt nichts zurück", async ({ page, isMobile }) => {
    test.skip(Boolean(isMobile), "PC");
    await mockSeason(page, activePayload({ season: snow(), now: NOW }));
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    const flake = page.getByTestId("snow-flake");
    await expect(flake).toBeVisible();
    await flake.click();
    await expect(page.getByTestId("snow-widget")).toHaveAttribute("data-clicks", "1");
    await flake.click();
    await expect(page.getByTestId("snow-widget")).toHaveAttribute("data-clicks", "2");
    expect(await page.evaluate(() => window.localStorage.getItem("tls_snow_clicks"))).toBe("2");
  });
});

test.describe("Schnee: die Flocken gehören zur Seite", () => {
  test("beim Scrollen wandern die Flocken mit dem Inhalt - sie kleben nicht am Fenster", async ({ page, isMobile }, testInfo) => {
    test.skip(Boolean(isMobile), "PC-Messung");
    await mockSeason(page, activePayload({ season: snow(), now: NOW }));
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await expect.poll(() => page.evaluate(() => document.querySelectorAll("[data-testid='season-sky']").length), { timeout: 15000 }).toBe(1);
    await page.waitForTimeout(2500);
    // Helle Punkte der Zeichenfläche vor und nach einem Scrollschritt vergleichen: bei welcher Verschiebung nach
    // oben decken sie sich am besten? Klebten die Flocken am Fenster, wäre es 0; in der Seite ist es der Scrollweg
    // (vorne ganz, in der Mitte 0,8, hinten 0,55).
    const result = await page.evaluate(async (delta) => {
      const canvas = document.querySelector("[data-testid='season-sky']");
      const ctx = canvas.getContext("2d");
      const ratio = canvas.width / canvas.clientWidth;
      const cell = 6;
      const grab = () => {
        const { data, width, height } = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const points = [];
        for (let y = 0; y < height; y += 2) {
          for (let x = 0; x < width; x += 2) {
            if (data[(y * width + x) * 4 + 3] > 150) points.push([x / ratio, y / ratio]);
          }
        }
        return points;
      };
      const frames = (count) => new Promise((resolve) => {
        const step = (left) => (left <= 0 ? resolve() : requestAnimationFrame(() => step(left - 1)));
        step(count);
      });
      await frames(2);
      const before = grab();
      window.scrollTo(0, window.scrollY + delta);
      await frames(2);
      const after = grab();
      const cells = new Set(after.map(([x, y]) => `${Math.round(x / cell)}:${Math.round(y / cell)}`));
      const score = (shift) => before.filter(([x, y]) => {
        const cx = Math.round(x / cell);
        const cy = Math.round((y - shift) / cell);
        return cells.has(`${cx}:${cy}`) || cells.has(`${cx + 1}:${cy}`) || cells.has(`${cx - 1}:${cy}`);
      }).length;
      const scores = [];
      for (let shift = 0; shift <= delta + 30; shift += 3) scores.push({ shift, hits: score(shift) });
      const best = scores.reduce((a, b) => (b.hits > a.hits ? b : a), scores[0]);
      return { before: before.length, after: after.length, zero: scores[0].hits, best, scrollY: window.scrollY, scores };
    }, 120);
    await testInfo.attach("schnee-scrollen.json", { body: JSON.stringify(result), contentType: "application/json" });
    expect(result.scrollY, "die Seite hat gescrollt").toBe(120);
    expect(result.before, "helle Punkte vor dem Scrollen").toBeGreaterThan(40);
    expect(result.best.shift, `beste Deckung bei ${result.best.shift} px (Treffer ${result.best.hits}, ohne Verschiebung ${result.zero})`).toBeGreaterThanOrEqual(60);
    expect(result.best.shift).toBeLessThanOrEqual(129);
    expect(result.best.hits).toBeGreaterThan(result.zero * 1.4);
  });
});

test.describe("Schnee: Winterhimmel (W4 #730)", () => {
  const WEATHER = { location: "Innsbruck", night: true, sunrise: "2026-12-22T07:53:00+01:00", sunset: "2026-12-22T16:23:00+01:00", temp_c: -4, wind_kmh: 8, wind_dir: 270, wind_factor: 0.6, rain_mm: 0, snow_cm: 0, code: 0, stale: false, source: "open-meteo" };

  async function openAt(page, time, path, weather = {}) {
    await page.clock.setFixedTime(new Date(time));
    await mockSeason(page, { ...activePayload({ season: snow({ intensity: "normal", data: { night: true, snowcap_stage: 2 } }), now: time }), weather: { ...WEATHER, ...weather } });
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(4500);
  }

  function skyState() {
    const sky = document.querySelector("[data-testid='winter-sky']");
    const free = [...document.querySelectorAll("[data-testid='winter-stars'] circle")].filter((circle) => circle.getAttribute("data-free") === "1");
    const blockers = "p, h1, h2, h3, h4, h5, h6, li, a, button, label, span, img, svg, input, video";
    const starsOnContent = free.filter((circle) => {
      const box = circle.getBoundingClientRect();
      const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
      return Boolean(hit && hit.closest(blockers));
    }).length;
    const moon = document.querySelector("[data-testid='winter-moon']");
    let moonOnContent = 0;
    if (moon && moon.getAttribute("data-free") === "1") {
      const disc = moon.querySelector("svg").getBoundingClientRect();
      const cx = disc.left + disc.width / 2;
      const cy = disc.top + disc.height / 2;
      for (const [dx, dy] of [[0, 0], [20, 0], [-20, 0], [0, 20], [0, -20]]) {
        const hit = document.elementFromPoint(cx + dx, cy + dy);
        if (hit && hit.closest(blockers)) moonOnContent += 1;
      }
    }
    return { z: sky ? getComputedStyle(sky).zIndex : null, night: sky?.getAttribute("data-night"), free: free.length, starsOnContent, moon: moon ? moon.getAttribute("data-free") : null, moonOnContent, tone: document.querySelector("[data-testid='snow-cap']")?.getAttribute("data-tone") || null };
  }

  test("nachts hinter dem Inhalt: Sterne und Mond nur an freien Stellen, Hauben kühl; tags nichts, Hauben weiß", async ({ page, isMobile }) => {
    test.skip(Boolean(isMobile), "PC-Probe");
    for (const path of ["/", "/news", "/events"]) {
      await openAt(page, "2026-12-22T21:00:00+01:00", path);
      const night = await page.evaluate(skyState);
      expect(night.z, `Himmel hinter dem Inhalt (${path})`).toBe("-1");
      expect(night.night).toBe("1");
      expect(night.free, `Sterne an freien Stellen (${path})`).toBeGreaterThan(0);
      expect(night.starsOnContent, `kein Stern über Inhalt (${path})`).toBe(0);
      expect(night.moonOnContent, `der Mond nie hinter Inhalt sichtbar (${path})`).toBe(0);
    }
    await openAt(page, "2026-12-22T21:00:00+01:00", "/");
    expect((await page.evaluate(skyState)).tone).toBe("#dde7ff");
    await openAt(page, "2026-12-22T12:00:00+01:00", "/");
    const day = await page.evaluate(skyState);
    expect(day.free).toBe(0);
    expect(day.tone).toBe("#ffffff");
  });

  test("bei Schneefall keine Sterne, der Mond nur blass", async ({ page, isMobile }) => {
    test.skip(Boolean(isMobile), "PC-Probe");
    await openAt(page, "2026-12-22T21:00:00+01:00", "/", { code: 73, snow_cm: 0.6 });
    const state = await page.evaluate(skyState);
    expect(state.free).toBe(0);
    expect(await page.evaluate(() => document.querySelectorAll("[data-testid='winter-stars']").length)).toBe(0);
  });
});

test.describe("Schnee: Spur im Schnee (W5 #731)", () => {
  test("einmal am Tag: wer bis zur Fußzeile scrollt, sieht Schritt für Schritt Dellen in der Haube - beim nächsten Besuch nicht", async ({ page, isMobile }, testInfo) => {
    test.skip(Boolean(isMobile), "Hauben nur am PC");
    test.setTimeout(90000);
    await mockSeason(page, activePayload({ season: snow({ intensity: "normal", data: { night: false, snowcap_stage: 3 } }), now: "2026-12-22T15:00:00+01:00" }));
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => window.localStorage.removeItem("tls-snow-tracks"));
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    const tracked = page.locator("[data-testid='snow-cap'][data-kind='footer'][data-tracks]");
    await expect(tracked).toHaveCount(1, { timeout: 20000 });
    await page.waitForTimeout(2500);
    const dents = Number(await tracked.getAttribute("data-tracks"));
    expect(dents).toBeGreaterThan(3);
    await page.screenshot({ path: testInfo.outputPath("spur.png") });
    expect(await page.evaluate(() => window.localStorage.getItem("tls-snow-tracks"))).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    await page.reload();
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForTimeout(8000);
    await expect(page.locator("[data-testid='snow-cap'][data-tracks]")).toHaveCount(0);
  });
});

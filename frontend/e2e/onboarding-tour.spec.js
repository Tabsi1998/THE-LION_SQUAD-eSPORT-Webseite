const { test, expect } = require("@playwright/test");

// Rundgang für neue Konten (#2690) bei 390 und 1440 px: Ein neues Konto sieht ihn nach der Anmeldung einmal von selbst -
// sechs Schritte mit Ring um den Bereich und dem Weg dorthin, Weiter/Zurück/Überspringen, Fortschritt „2 von 6“. Erst „Fertig“
// meldet den Abschluss (dann feiert die Seite den Erfolg „Rundgang“), Überspringen nicht. Er kommt nicht wieder, lässt sich
// in den Grunddaten wiederholen; ältere Konten sehen nur den Hinweis in Mein Bereich. Nie zugleich mit dem Cookie-Hinweis.
// API über page.route nachgestellt, erfundene Namen. Bilder mit ONBOARDING_SHOTS=<Ordner>.

const SHOTS = process.env.ONBOARDING_SHOTS || "";
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const STEPS = ["profile", "events", "tournaments", "achievements", "app", "notifications"];

function newAccount(extra = {}) {
  return { id: "u-kompass", username: "kompassfuchs", display_name: "Kompassfuchs", role: "player", email: "kompass@example.test", created_at: "2026-12-01T09:00:00Z", onboarding_auto: true, ...extra };
}

function olderAccount(extra = {}) {
  return { id: "u-alt", username: "altlowe", display_name: "Altlöwe", role: "player", email: "alt@example.test", created_at: "2025-03-01T09:00:00Z", ...extra };
}

function view(user) {
  const untouched = !user.onboarding_seen_at && !user.onboarding_completed_at;
  return {
    auto: Boolean(user.onboarding_auto) && untouched,
    hint: !user.onboarding_auto && untouched && !user.onboarding_hint_closed_at,
    seen_at: user.onboarding_seen_at || null,
    completed_at: user.onboarding_completed_at || null,
    hint_closed_at: user.onboarding_hint_closed_at || null,
    steps: STEPS,
  };
}

async function mockServer(page, start, { cookies = true } = {}) {
  const server = { user: { ...start }, calls: [], awarded: false };
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me" || path === "/users/me") return route.fulfill(json(server.user));
    if (path === "/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD" }));
    if (path === "/users/me/onboarding" && request.method() === "GET") return route.fulfill(json(view(server.user)));
    if (path.startsWith("/users/me/onboarding/")) {
      const stamp = new Date().toISOString();
      server.calls.push({ path, body: request.postDataJSON() });
      let newly = 0;
      if (path.endsWith("/seen")) server.user.onboarding_seen_at ||= stamp;
      if (path.endsWith("/hint/close")) server.user.onboarding_hint_closed_at ||= stamp;
      if (path.endsWith("/complete")) {
        newly = server.user.onboarding_completed_at ? 0 : 1;
        server.user.onboarding_completed_at ||= stamp;
        server.user.onboarding_seen_at ||= stamp;
        server.awarded = server.awarded || newly > 0;
      }
      return route.fulfill(json({ ...view(server.user), completed: path.endsWith("/complete"), first: newly > 0, newly_awarded: newly }));
    }
    if (path === "/achievements/me/ceremony") return route.fulfill(json({ detail: "Not Found" }, 404));
    if (path === "/achievements/me") {
      const tiers = server.awarded ? [{ code: "tutorial_1", name: "Rundgang", description: "Rundgang beendet.", earned: true, earned_at: new Date().toISOString(), material: "wood", rank: 1, level: 1, points: 5, art: "compass", icon: "compass" }] : [];
      return route.fulfill(json({ groups: [{ code: "tutorial", name: "Rundgang", category: "profile", art: "compass", tiers }] }));
    }
    if (path === "/mobile/dashboard") return route.fulfill(json({ me: { tournaments: [], events: [], matches: [], staff_matches: [], actions: [] } }));
    if (path === "/users/me/profile-completeness") return route.fulfill(json({ score: 40, missing: [] }));
    if (path === "/me/platform-links") return route.fulfill(json({ links: [], available: {}, platforms: {} }));
    if (path === "/users/me/notification-preferences") return route.fulfill(json({ topics: [], levels: [], discord: { linked: false } }));
    if (request.method() !== "GET") return route.fulfill(json({ ok: true }));
    return route.fulfill(json(["/home/about", "/chats/unread", "/seasonal/active"].includes(path) ? {} : []));
  });
  if (cookies) {
    await page.addInitScript(() => {
      window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 864e5 }));
    });
  }
  return server;
}

const noSidewaysScroll = (page) => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);

async function shot(page, name) {
  if (!SHOTS) return;
  // Erst, wenn Karte und Ring stehen - nicht mitten im Gleiten.
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${SHOTS}/${name}.png` });
}

async function boxOf(locator) {
  const box = await locator.boundingBox();
  if (!box) throw new Error("nicht sichtbar");
  return box;
}

// Wie weit liegt der Ring neben dem Bereich? Erwartet: 6 px Luft rundum, am Fensterrand 2 px davor begrenzt (Review N4).
// Größte Abweichung einer Kante in px; dazu, ob der Ring ganz im Fenster liegt.
function ringOffset(page, selector) {
  return page.evaluate((sel) => {
    const ring = document.querySelector('[data-testid="onboarding-ring"]').getBoundingClientRect();
    const target = document.querySelector(sel).getBoundingClientRect();
    const [vw, vh] = [window.innerWidth, window.innerHeight];
    const want = {
      left: Math.max(2, target.left - 6), top: Math.max(2, target.top - 6),
      right: Math.min(vw - 2, target.right + 6), bottom: Math.min(vh - 2, target.bottom + 6),
    };
    const off = Math.max(...["left", "top", "right", "bottom"].map((edge) => Math.abs(ring[edge] - want[edge])));
    return { off, inside: ring.left >= 2 && ring.top >= 2 && ring.right <= vw - 2 && ring.bottom <= vh - 2 };
  }, selector);
}

for (const [width, height] of [[390, 844], [1440, 900]]) {
  test.describe(`${width} px`, () => {
    test.skip(({ isMobile }) => Boolean(isMobile), "die Breiten stehen hier ausdrücklich");
    test.use({ viewport: { width, height } });
    const phone = width < 1024;

    test("neues Konto: Rundgang kommt einmal, führt durch sechs Schritte, Fertig zählt", async ({ page }) => {
      const server = await mockServer(page, newAccount());
      await page.goto("/dashboard");
      const card = page.getByTestId("onboarding-card");
      await expect(card).toBeVisible();
      await expect(page.getByRole("dialog", { name: "Dein Profil" })).toBeVisible();
      await expect(page.getByTestId("onboarding-progress")).toHaveText("1 von 6");
      await expect(page.getByTestId("onboarding-next")).toBeFocused();
      await expect.poll(() => server.calls.map((call) => call.path)).toContain("/users/me/onboarding/seen");
      // Der Bereich leuchtet auf: am Handy „Mein Bereich“ unten, am PC das Benutzermenü oben.
      const ring = page.getByTestId("onboarding-ring");
      await expect(ring).toBeVisible();
      const target = page.getByTestId(phone ? "bottom-nav-profile" : "nav-user");
      const targetBox = await boxOf(target);
      // Er sitzt auf dem Bereich und bleibt ganz im Fenster - auch die Leiste unten liegt am Rand (Review N4).
      const placed = await ringOffset(page, phone ? '[data-testid="bottom-nav-profile"]' : '[data-testid="nav-user"]');
      expect(placed.off).toBeLessThanOrEqual(1);
      expect(placed.inside).toBe(true);
      // Die Karte verdeckt die Leiste unten nicht (Handy) und bleibt im Fenster.
      const cardBox = await boxOf(card);
      expect(cardBox.x).toBeGreaterThanOrEqual(0);
      expect(cardBox.x + cardBox.width).toBeLessThanOrEqual(width);
      if (phone) expect(cardBox.y + cardBox.height).toBeLessThanOrEqual((await boxOf(page.getByTestId("bottom-nav"))).y);
      else expect(cardBox.y).toBeGreaterThan(targetBox.y + targetBox.height);
      expect(await noSidewaysScroll(page)).toBe(true);
      await shot(page, `${width}-1-profil`);

      await page.getByTestId("onboarding-next").click();
      await expect(page.getByTestId("onboarding-progress")).toHaveText("2 von 6");
      await expect(page.getByTestId("onboarding-title")).toHaveText("Events");
      await page.getByTestId("onboarding-back").click();
      await expect(page.getByTestId("onboarding-title")).toHaveText("Dein Profil");
      // „Zurück“ ist auf dem ersten Schritt weg - der Fokus fällt nicht aus dem Rundgang.
      await expect(page.getByTestId("onboarding-next")).toBeFocused();
      await page.keyboard.press("ArrowRight");
      await page.keyboard.press("ArrowRight");
      await expect(page.getByTestId("onboarding-title")).toHaveText("Turniere");
      await expect(page.getByTestId("onboarding-ring")).toBeVisible();
      await shot(page, `${width}-3-turniere`);
      await page.getByTestId("onboarding-next").click();
      await page.getByTestId("onboarding-next").click();
      // Die App hat keinen Bereich auf dem Bildschirm: nur die Karte mit dem Weg.
      await expect(page.getByTestId("onboarding-title")).toHaveText("Die LionsAPP");
      await expect(page.getByTestId("onboarding-ring")).toHaveCount(0);
      await expect(page.getByTestId("onboarding-way")).toContainText("App & Rechtliches");
      await shot(page, `${width}-5-app`);
      await page.getByTestId("onboarding-next").click();
      await expect(page.getByTestId("onboarding-title")).toHaveText("Benachrichtigungen");
      await expect(page.getByTestId("onboarding-progress")).toHaveText("6 von 6");
      await shot(page, `${width}-6-benachrichtigungen`);
      await page.getByTestId("onboarding-finish").click();
      await expect(card).toHaveCount(0);
      const done = server.calls.find((call) => call.path === "/users/me/onboarding/complete");
      expect(done.body).toEqual({ steps: STEPS });
      // Danach feiert die Seite den Erfolg „Rundgang“ - erst, wenn der Rundgang zu ist.
      await expect(page.getByTestId("achievement-unlock-overlay")).toBeVisible();
      await shot(page, `${width}-7-erfolg`);

      // Kommt nicht wieder - auch nicht nach dem Neuladen.
      await page.reload();
      await page.waitForTimeout(1500);
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
    });

    test("Überspringen: kein Abschluss, kein Erfolg - und er kommt nicht wieder", async ({ page }) => {
      const server = await mockServer(page, newAccount());
      await page.goto("/dashboard");
      await expect(page.getByTestId("onboarding-card")).toBeVisible();
      await page.getByTestId("onboarding-next").click();
      await page.getByTestId("onboarding-skip").click();
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      expect(server.calls.map((call) => call.path)).not.toContain("/users/me/onboarding/complete");
      await page.reload();
      await page.waitForTimeout(1500);
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      expect(server.calls.map((call) => call.path)).not.toContain("/users/me/onboarding/complete");
    });

    test("die Spitze der Karte zeigt sichtbar zum Bereich (Review M2)", async ({ page }) => {
      await mockServer(page, newAccount());
      await page.goto("/dashboard");
      await expect(page.getByTestId("onboarding-card")).toBeVisible();
      await page.waitForTimeout(700);
      const tip = await page.evaluate(() => {
        const caret = document.querySelector(".tls-tour__caret");
        if (!caret) return null;
        const box = caret.getBoundingClientRect();
        const y = caret.dataset.side === "top" ? box.top + 3 : box.bottom - 3;
        const hit = document.elementFromPoint(box.left + box.width / 2, y);
        return { side: caret.dataset.side, hit: Boolean(hit?.classList.contains("tls-tour__caret")) };
      });
      // Am Handy liegt das Profil unten (Spitze nach unten), am PC oben im Kopf (Spitze nach oben).
      expect(tip).toEqual({ side: phone ? "bottom" : "top", hit: true });
      await shot(page, `${width}-spitze`);
    });

    test("die Seite steht still, der Ring bleibt auf dem Bereich (Review N3)", async ({ page }) => {
      await mockServer(page, newAccount());
      await page.goto("/dashboard");
      await expect(page.getByTestId("onboarding-card")).toBeVisible();
      await page.waitForTimeout(500);
      await page.mouse.move(width / 2, 300);
      await page.mouse.wheel(0, 600);
      await page.waitForTimeout(600);
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
      const placed = await ringOffset(page, phone ? '[data-testid="bottom-nav-profile"]' : '[data-testid="nav-user"]');
      expect(placed.off).toBeLessThanOrEqual(1);
      // Nach dem Rundgang scrollt die Seite wieder.
      await page.getByTestId("onboarding-skip").click();
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      await page.mouse.wheel(0, 400);
      await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
    });

    test("Tastatur: Tab bleibt im Rundgang, Escape überspringt", async ({ page }) => {
      const server = await mockServer(page, newAccount());
      await page.goto("/dashboard");
      await expect(page.getByTestId("onboarding-card")).toBeVisible();
      await expect(page.getByTestId("onboarding-next")).toBeFocused();
      const inside = () => page.evaluate(() => Boolean(document.activeElement?.closest('[data-testid="onboarding-card"]')));
      for (let i = 0; i < 4; i += 1) {
        await page.keyboard.press("Tab");
        expect(await inside()).toBe(true);
      }
      await page.keyboard.press("Escape");
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      expect(server.calls.map((call) => call.path)).not.toContain("/users/me/onboarding/complete");
    });

    test("wiederholen aus den Grunddaten", async ({ page }) => {
      await mockServer(page, newAccount({ onboarding_seen_at: "2026-12-01T10:00:00Z", onboarding_completed_at: "2026-12-01T10:02:00Z" }));
      await page.goto("/einstellungen/profil");
      const repeat = page.getByTestId("profile-tour-start");
      await expect(repeat).toBeVisible();
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      await repeat.scrollIntoViewIfNeeded();
      await shot(page, `${width}-grunddaten-wiederholen`);
      await repeat.click();
      await expect(page.getByTestId("onboarding-card")).toBeVisible();
      await expect(page.getByTestId("onboarding-progress")).toHaveText("1 von 6");
      await page.getByTestId("onboarding-skip").click();
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      // Der Knopf ist noch da - der Fokus kehrt zu ihm zurück.
      await expect(repeat).toBeFocused();
    });

    test("älteres Konto: nicht aufgedrängt, nur der Hinweis in Einstellungen → Profil (#2753)", async ({ page }) => {
      const server = await mockServer(page, olderAccount());
      await page.goto("/dashboard");
      await page.waitForTimeout(1500);
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      await page.goto("/einstellungen/profil");
      const hint = page.getByTestId("onboarding-hint");
      await expect(hint).toBeVisible();
      await expect(hint).toContainText("Kurzer Rundgang?");
      expect(await noSidewaysScroll(page)).toBe(true);
      await shot(page, `${width}-hinweis-mein-bereich`);
      await page.getByTestId("onboarding-hint-start").focus();
      await page.keyboard.press("Enter");
      await expect(page.getByTestId("onboarding-card")).toBeVisible();
      await page.keyboard.press("Escape");
      // Gesehen: Der Hinweis ist weg - und mit ihm sein Knopf. Der Fokus landet auf der Überschrift, nicht auf <body> (N5).
      await expect(hint).toHaveCount(0);
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      await expect(page.locator("[data-mein-bereich-titel]")).toBeFocused();

      // Ein zweites älteres Konto schließt den Hinweis - der Server merkt es; auch dann steht der Fokus auf der Überschrift.
      server.user = olderAccount({ id: "u-alt-2" });
      await page.reload();
      await expect(page.getByTestId("onboarding-hint")).toBeVisible();
      await page.getByTestId("onboarding-hint-close").click();
      await expect(page.getByTestId("onboarding-hint")).toHaveCount(0);
      await expect(page.locator("[data-mein-bereich-titel]")).toBeFocused();
      await expect.poll(() => server.calls.map((call) => call.path)).toContain("/users/me/onboarding/hint/close");
      await page.reload();
      await page.waitForTimeout(800);
      await expect(page.getByTestId("onboarding-hint")).toHaveCount(0);
    });

    test("nie zugleich mit dem Cookie-Hinweis: erst die Wahl, dann der Rundgang", async ({ page }) => {
      await mockServer(page, newAccount(), { cookies: false });
      await page.goto("/dashboard");
      await expect(page.getByTestId("cookie-sheet")).toBeVisible();
      await page.waitForTimeout(1500);
      await expect(page.getByTestId("onboarding-card")).toHaveCount(0);
      await page.getByTestId("cookie-essential-only").click();
      await expect(page.getByTestId("onboarding-card")).toBeVisible();
      await expect(page.getByTestId("cookie-sheet")).toHaveCount(0);
    });

    test("Bewegung reduzieren: alles steht sofort, nichts gleitet", async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await mockServer(page, newAccount());
      await page.goto("/dashboard");
      const card = page.getByTestId("onboarding-card");
      await expect(card).toBeVisible();
      expect(await card.evaluate((node) => getComputedStyle(node).animationName)).toBe("none");
      await page.getByTestId("onboarding-next").click();
      await expect(page.getByTestId("onboarding-title")).toHaveText("Events");
      expect(await page.locator(".tls-tour__body").evaluate((node) => getComputedStyle(node).animationName)).toBe("none");
    });
  });
}

const { test, expect } = require("@playwright/test");

// Gruppen-Chats am Handy als Vollbild (#2640): Team-, Turnier- und Match-Chat öffnen am Handy wie die Direktnachrichten
// (#1243) als Vollbild - beim Antippen der Eingabe oder über den Knopf neben der Überschrift. Kopfleiste, Fußzeile und
// untere Leiste fallen weg, die Eingabe sitzt über der Tastatur, „Zurück“ führt auf die Seite. Tablet und PC bleiben
// eingebettet. Fremde Nachrichten lassen sich melden.
//
// Die Tastatur wird wie in chat-mobile-fullscreen.spec.js über einen nachgestellten sichtbaren Ausschnitt geöffnet.
// Erfundene Daten, keine echten Personen. Mit SHOTS_DIR legt der Test Bilder für die Abnahme ab.

const me = { id: "user-1", username: "testplayer", display_name: "Test Player", role: "player" };
const bob = { id: "user-2", username: "bob", display_name: "Bob", role: "player" };
const KEYBOARD = 336;

const chat = Array.from({ length: 24 }, (_, index) => {
  const i = index + 1;
  const mine = i % 3 === 0;
  return {
    id: `g-${i}`,
    user_id: mine ? me.id : bob.id,
    message: mine ? `Antwort ${i}: passt` : `Nachricht ${i} - Lobby um 20 Uhr?`,
    attachments: [],
    sticker: null,
    author: mine ? me : bob,
    created_at: `2026-12-01T${String(8 + Math.floor(i / 6)).padStart(2, "0")}:${String((i * 7) % 60).padStart(2, "0")}:00Z`,
  };
});

const TEAM = { id: "team-1", name: "Guardians", tag: "GRD", member_ids: [me.id, bob.id], members: [me, bob], member_count: 2, is_member: true, can_manage: false };
const TOURNAMENT = { id: "tour-1", slug: "herbst-cup", title: "Herbst-Cup", status: "running", show_chat: true, game: "Rocket League", start_date: "2026-12-01T18:00:00Z", registrations: [] };
const MATCH_PAGE = {
  match: { id: "m1", match_key: "A1", status: "scheduled", round: 1 },
  participants: [{ id: "r1", name: "Guardians" }, { id: "r2", name: "Pixelpiraten" }],
  tournament: { id: "tour-1", slug: "herbst-cup", title: "Herbst-Cup" },
  can_act: true,
  schedule_proposals: [],
};

const json = (body) => ({ contentType: "application/json", body: JSON.stringify(body) });

async function mockServer(page, reports = []) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/auth/me") return route.fulfill(json(me));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", tagline: "eSports" }));
    if (path === "/api/notifications") return route.fulfill(json({ items: [], unread: 0 }));
    if (path === "/api/teams/team-1") return route.fulfill(json(TEAM));
    if (path === "/api/teams/team-1/chat" || path === "/api/tournaments/tour-1/chat" || path === "/api/matches/m1/chat") return route.fulfill(json(chat));
    if (path === "/api/tournaments/herbst-cup" || path === "/api/tournaments/tour-1") return route.fulfill(json(TOURNAMENT));
    if (path === "/api/matches/m1/page") return route.fulfill(json(MATCH_PAGE));
    if (path === "/api/moderation/reports" && request.method() === "POST") {
      reports.push(request.postDataJSON());
      return route.fulfill(json({ ok: true }));
    }
    return route.fulfill(json([]));
  });
}

async function fakeVisualViewport(page) {
  await page.addInitScript(() => {
    const fake = new window.EventTarget();
    let keyboard = 0;
    let shift = 0;
    Object.defineProperties(fake, {
      height: { get: () => window.innerHeight - keyboard },
      width: { get: () => window.innerWidth },
      offsetTop: { get: () => shift },
      offsetLeft: { get: () => 0 },
      pageTop: { get: () => window.scrollY },
      scale: { get: () => 1 },
    });
    Object.defineProperty(window, "visualViewport", { configurable: true, get: () => fake });
    window.__keyboard = (px, top = 0) => {
      keyboard = px;
      shift = top;
      fake.dispatchEvent(new Event("resize"));
    };
  });
}

async function shot(page, name) {
  if (!process.env.SHOTS_DIR) return;
  await page.waitForTimeout(350);
  await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png` });
}

const CHATS = [
  { name: "Team-Chat", url: "/teams/team-1", testId: "team-chat", subtitle: "Guardians" },
  { name: "Turnier-Chat", url: "/tournaments/herbst-cup", testId: "tournament-chat", subtitle: "Herbst-Cup" },
  { name: "Matchchat", url: "/matches/m1", testId: "match-chat", subtitle: "" },
];

for (const size of [{ width: 390, height: 844 }, { width: 375, height: 667 }]) {
  test.describe(`Handy ${size.width}×${size.height}`, () => {
    test.use({ viewport: size, hasTouch: true });

    for (const item of CHATS) {
      test(`${item.name}: Antippen der Eingabe öffnet das Vollbild, die Eingabe bleibt über der Tastatur, Zurück führt auf die Seite`, async ({ page }) => {
        await fakeVisualViewport(page);
        await mockServer(page);
        await page.goto(item.url);
        const section = page.getByTestId(item.testId);
        await expect(section.getByText("Nachricht 1 - Lobby um 20 Uhr?")).toBeAttached();
        await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);

        const input = section.locator("textarea");
        await input.focus();
        await expect(page.locator("html")).toHaveAttribute("data-chat-fullscreen", "1");
        await expect(page.getByTestId("site-header")).toBeHidden();
        await expect(page.getByTestId("bottom-nav")).toBeHidden();
        await expect(page.locator("footer")).toBeHidden();
        const header = page.getByTestId(`${item.testId}-header`);
        await expect(header).toContainText(item.name);
        if (item.subtitle) await expect(header).toContainText(item.subtitle);

        const shell = section.locator("[data-fullscreen]");
        const box = await shell.boundingBox();
        expect(Math.round(box.y)).toBe(0);
        expect(Math.round(box.height)).toBe(size.height);
        expect(Math.round(box.width)).toBe(size.width);
        // 16 px in der Eingabe: kleiner zoomt iOS beim Antippen in die Seite.
        expect(await input.evaluate((el) => Number.parseFloat(getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(16);

        // Tastatur auf: das Vollbild wird niedriger, die Eingabe sitzt direkt darüber, die neueste Nachricht darüber.
        await page.evaluate((px) => window.__keyboard(px), KEYBOARD);
        const visible = size.height - KEYBOARD;
        await expect.poll(async () => Math.round((await shell.boundingBox()).height)).toBe(visible);
        const composer = await page.getByTestId(`${item.testId}-composer`).boundingBox();
        expect(composer.y + composer.height).toBeLessThanOrEqual(visible + 0.5);
        expect(composer.y + composer.height).toBeGreaterThan(visible - 4);
        await expect(input).toBeFocused();
        await expect(input).toBeInViewport();
        expect(Math.round((await header.boundingBox()).y)).toBe(0);
        await expect.poll(async () => {
          const last = await section.getByText("Antwort 24: passt").boundingBox();
          return last.y + last.height <= composer.y + 1;
        }).toBe(true);

        // Die Seite dahinter scrollt nicht, nichts steht seitlich über.
        expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY)).toBe("hidden");
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
        await shot(page, `${item.testId}-${size.width}-tastatur`);

        await page.evaluate(() => window.__keyboard(0));
        await page.getByTestId(`${item.testId}-back`).click();
        await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);
        await expect(page.getByTestId("site-header")).toBeVisible();
        await expect(page.getByTestId("bottom-nav")).toBeVisible();
        await expect(input).not.toBeFocused();
        expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY)).not.toBe("hidden");
        await expect(page).toHaveURL(new RegExp(`${item.url}$`));
      });
    }

    test("Seitenwechsel aus dem offenen Gruppen-Chat: Kopf, Leiste und Scrollen sind wieder da", async ({ page }) => {
      await mockServer(page);
      await page.goto("/teams/team-1");
      await page.getByTestId("team-chat-expand").click();
      await expect(page.locator("html")).toHaveAttribute("data-chat-fullscreen", "1");
      await page.evaluate(() => {
        window.history.pushState({}, "", "/teams");
        window.dispatchEvent(new window.PopStateEvent("popstate"));
      });
      await expect(page).toHaveURL(/\/teams$/);
      await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);
      await expect(page.getByTestId("site-header")).toBeVisible();
      await expect(page.getByTestId("bottom-nav")).toBeVisible();
      expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY)).not.toBe("hidden");
    });

    test("Melden im Vollbild: Fähnchen an fremden Nachrichten, die Meldung trägt Kennung und Wortlaut", async ({ page }) => {
      const reports = [];
      await mockServer(page, reports);
      await page.goto("/teams/team-1");
      await page.getByTestId("team-chat-expand").click();
      await expect(page.getByTestId("team-chat-report-g-3")).toHaveCount(0);
      const flag = page.getByTestId("team-chat-report-g-1");
      await expect(flag).toHaveAccessibleName("Nachricht von Bob melden");
      await flag.click();
      await page.getByRole("dialog", { name: "Nachricht melden" }).locator("textarea").fill("Beleidigung im Chat");
      await page.getByRole("button", { name: "Meldung senden" }).click();
      await expect.poll(() => reports.length).toBe(1);
      expect(reports[0]).toEqual({
        target_user_id: bob.id,
        category: "other",
        details: "Beleidigung im Chat\n\nGemeldete Nachricht (g-1): „Nachricht 1 - Lobby um 20 Uhr?“",
        message_id: null,
      });
      await shot(page, `team-chat-${size.width}-gemeldet`);
    });
  });
}

for (const viewport of [{ width: 768, height: 1024 }, { width: 1440, height: 900 }]) {
  test.describe(`${viewport.width === 768 ? "Tablet" : "PC"} ${viewport.width}`, () => {
    test.use({ viewport });

    for (const item of CHATS) {
      test(`${item.name} bleibt eingebettet: kein Vollbild, kein Knopf dafür, Kopf und Leiste bleiben`, async ({ page, isMobile }) => {
        test.skip(isMobile, "Breite im Desktop-Projekt");
        await mockServer(page);
        await page.goto(item.url);
        const section = page.getByTestId(item.testId);
        await expect(section.getByText("Nachricht 1 - Lobby um 20 Uhr?")).toBeAttached();
        await section.locator("textarea").focus();
        await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);
        await expect(page.getByTestId(`${item.testId}-expand`)).toBeHidden();
        await expect(page.getByTestId("site-header")).toBeVisible();
        expect(await section.evaluate((el) => [...el.querySelectorAll("*")].some((child) => getComputedStyle(child).position === "fixed"))).toBe(false);
        await expect(page.getByTestId(`${item.testId}-report-g-1`)).toBeVisible();
        await shot(page, `${item.testId}-${viewport.width}`);
      });
    }
  });
}

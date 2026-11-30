const { test, expect } = require("@playwright/test");

// Chat am Handy als Vollbild (#1243): Eine offene Unterhaltung füllt am Handy den Bildschirm - ohne Kopfleiste,
// Fußzeile und untere Leiste, die Seite dahinter scrollt nicht. Öffnet sich die Tastatur, bleibt das Eingabefeld direkt
// darüber. Melden und Blockieren stehen im Menü mit den drei Punkten. Tablet und PC behalten Liste links, Chat rechts.
//
// Die Tastatur lässt sich im Browser nicht öffnen: Der sichtbare Ausschnitt (visualViewport) wird nachgestellt - so,
// wie iOS und Android ihn mit offener Tastatur melden. Zusätzlich ein echtes Verkleinern des Fensters (Android mit
// „resizes-content“). Mit SHOTS_DIR legt der Test Bilder für die Abnahme ab.

const me = { id: "user-1", username: "testplayer", display_name: "Test Player", role: "player" };
const bob = { id: "user-2", username: "bob", display_name: "Bob", role: "player" };
const KEYBOARD = 336;

const messages = Array.from({ length: 30 }, (_, index) => {
  const i = index + 1;
  const mine = i % 3 === 0;
  return {
    id: `m-${i}`,
    sender_id: mine ? me.id : bob.id,
    recipient_id: mine ? bob.id : me.id,
    message: mine ? `Antwort ${i}: passt, bis später` : `Nachricht ${i} - Training heute um 20 Uhr?`,
    attachments: [],
    sticker: null,
    created_at: `2026-11-30T${String(8 + Math.floor(i / 6)).padStart(2, "0")}:${String((i * 7) % 60).padStart(2, "0")}:00Z`,
    sender: mine ? me : bob,
    recipient: mine ? bob : me,
  };
});

async function mockServer(page) {
  await page.route("**/api/settings/public", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ club_name: "THE LION SQUAD", tagline: "eSports" }) }));
  await page.route("**/api/sponsors**", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(me) }));
  await page.route("**/api/notifications**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ items: [], unread: 0 }) }));
  await page.route("**/api/chats", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ items: [{ key: "direct:user-2", kind: "direct", target_id: bob.id, title: bob.display_name, subtitle: "Nachricht", last_message: { text: "Nachricht 30", created_at: messages[29].created_at }, unread_count: 0, updated_at: messages[29].created_at }], unread_total: 0 }),
  }));
  await page.route("**/api/chats/**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, unread_total: 0 }) }));
  await page.route("**/api/stickers", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ packs: [{ id: "p-1", name: "Löwen", stickers: [{ id: "s-1", name: "Pokal", keywords: ["pokal"], url: "/sticker.png" }] }] }) }));
  await page.route("**/api/messages/direct/user-2**", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ user: bob, can_send: true, message_hint: "", blocked_by_me: false, messages, has_more: false, page_size: 50 }),
  }));
}

// Nachgestellter sichtbarer Ausschnitt: window.__keyboard(px, top) „öffnet“ eine Tastatur dieser Höhe, (0) schließt sie;
// top ist die Verschiebung des Ausschnitts nach unten, wie iOS sie beim Fokus meldet (offsetTop).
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

async function acceptCookies(page) {
  const button = page.getByRole("button", { name: /alle erlauben/i });
  if (await button.count()) await button.click();
}

async function shot(page, name) {
  if (!process.env.SHOTS_DIR) return;
  await page.waitForTimeout(350);
  await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png` });
}

async function openConversation(page) {
  await mockServer(page);
  await page.goto("/messages/user-2");
  await acceptCookies(page);
  await expect(page.getByTestId("conversation-message-m-30")).toBeVisible();
}

for (const size of [{ width: 390, height: 844 }, { width: 375, height: 667 }]) {
  test.describe(`Handy ${size.width}×${size.height}`, () => {
    test.use({ viewport: size, hasTouch: true });

    test("die offene Unterhaltung füllt den Bildschirm, ohne Kopf, Fußzeile und untere Leiste", async ({ page }) => {
      await fakeVisualViewport(page);
      await openConversation(page);

      await expect(page.locator("html")).toHaveAttribute("data-chat-fullscreen", "1");
      await expect(page.getByTestId("site-header")).toBeHidden();
      await expect(page.getByTestId("bottom-nav")).toBeHidden();
      await expect(page.locator("footer")).toBeHidden();
      await expect(page.getByTestId("conversation-back")).toBeVisible();
      await expect(page.getByTestId("conversation-name")).toHaveText("Bob");
      await expect(page.getByTestId("conversation-menu")).toBeVisible();

      // Die Unterhaltung deckt genau den Bildschirm; das Eingabefeld sitzt unten.
      const pane = await page.getByTestId("conversation-pane").boundingBox();
      expect(Math.round(pane.y)).toBe(0);
      expect(Math.round(pane.height)).toBe(size.height);
      expect(Math.round(pane.width)).toBe(size.width);
      const composer = await page.getByTestId("direct-chat-composer").boundingBox();
      expect(composer.y + composer.height).toBeLessThanOrEqual(size.height + 0.5);
      expect(composer.y + composer.height).toBeGreaterThan(size.height - 4);

      // 16 px im Eingabefeld: kleiner zoomt iOS beim Antippen in die Seite.
      const fontSize = await page.getByTestId("direct-chat-input").evaluate((el) => Number.parseFloat(getComputedStyle(el).fontSize));
      expect(fontSize).toBeGreaterThanOrEqual(16);
      // Auch die Sticker-Suche: kein Eingabefeld im Vollbild-Chat unter 16 px.
      await page.getByTestId("direct-chat-stickers").click();
      await expect(page.getByTestId("chat-sticker-search")).toBeVisible();
      const small = await page.getByTestId("conversation-pane").evaluate((pane) => [...pane.querySelectorAll("input:not([type=file]), textarea, select")]
        .filter((el) => el.offsetParent !== null && Number.parseFloat(getComputedStyle(el).fontSize) < 16)
        .map((el) => el.getAttribute("data-testid") || el.outerHTML.slice(0, 60)));
      expect(small).toEqual([]);
      await page.getByTestId("direct-chat-stickers").click();

      // Die Seite dahinter scrollt nicht - weder mit dem Rad über dem Kopf noch beim Wischen.
      await page.mouse.move(size.width / 2, 30);
      await page.mouse.wheel(0, 1200);
      await page.waitForTimeout(150);
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
      expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY)).toBe("hidden");
      // Kein seitliches Scrollen.
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

      await shot(page, `chat-${size.width}`);
    });

    test("mit offener Tastatur bleibt das Eingabefeld direkt darüber und die letzte Nachricht sichtbar", async ({ page }) => {
      await fakeVisualViewport(page);
      await openConversation(page);
      const input = page.getByTestId("direct-chat-input");
      await input.focus();
      await page.evaluate((px) => window.__keyboard(px), KEYBOARD);

      const visible = size.height - KEYBOARD;
      await expect.poll(async () => Math.round((await page.getByTestId("conversation-pane").boundingBox()).height)).toBe(visible);
      const composer = await page.getByTestId("direct-chat-composer").boundingBox();
      expect(composer.y + composer.height).toBeLessThanOrEqual(visible + 0.5);
      expect(composer.y + composer.height).toBeGreaterThan(visible - 4);
      await expect(input).toBeFocused();
      await expect(input).toBeInViewport();
      // Der Kopf bleibt oben stehen, die neueste Nachricht über dem Eingabefeld.
      expect(Math.round((await page.getByTestId("conversation-header").boundingBox()).y)).toBe(0);
      await expect.poll(async () => {
        const last = await page.getByTestId("conversation-message-m-30").boundingBox();
        return last.y + last.height <= composer.y + 1;
      }).toBe(true);

      await input.fill("Bin dabei!");
      await expect(input).toHaveValue("Bin dabei!");

      // Tastatur zu: wieder ganze Höhe.
      await page.evaluate(() => window.__keyboard(0));
      await expect.poll(async () => Math.round((await page.getByTestId("conversation-pane").boundingBox()).height)).toBe(size.height);
    });

    test("ein kleiner werdendes Fenster (Android, Tastatur schiebt den Inhalt) behält das Eingabefeld im Bild", async ({ page }) => {
      await openConversation(page);
      await page.getByTestId("direct-chat-input").focus();
      await page.setViewportSize({ width: size.width, height: size.height - KEYBOARD });
      await expect(page.getByTestId("direct-chat-input")).toBeInViewport();
      const composer = await page.getByTestId("direct-chat-composer").boundingBox();
      expect(composer.y + composer.height).toBeLessThanOrEqual(size.height - KEYBOARD + 0.5);
      await expect(page.getByTestId("conversation-header")).toBeInViewport();
    });

    test("iOS verschiebt den Ausschnitt beim Fokus (offsetTop > 0): die Unterhaltung rückt mit, das Eingabefeld sitzt auf der Tastatur", async ({ page }) => {
      await fakeVisualViewport(page);
      await openConversation(page);
      const input = page.getByTestId("direct-chat-input");
      await input.focus();
      const shift = 120;
      await page.evaluate(([px, top]) => window.__keyboard(px, top), [KEYBOARD, shift]);

      const visible = size.height - KEYBOARD;
      const pane = page.getByTestId("conversation-pane");
      await expect.poll(async () => Math.round((await pane.boundingBox()).y)).toBe(shift);
      expect(Math.round((await pane.boundingBox()).height)).toBe(visible);
      // Der Kopf steht oben im sichtbaren Ausschnitt, das Eingabefeld direkt über der Tastatur - ohne Lücke.
      expect(Math.round((await page.getByTestId("conversation-header").boundingBox()).y)).toBe(shift);
      const composer = await page.getByTestId("direct-chat-composer").boundingBox();
      expect(composer.y + composer.height).toBeLessThanOrEqual(shift + visible + 0.5);
      expect(composer.y + composer.height).toBeGreaterThan(shift + visible - 4);
      await expect(pane).toHaveAttribute("data-keyboard", "1");

      await page.evaluate(() => window.__keyboard(0, 0));
      await expect.poll(async () => Math.round((await pane.boundingBox()).y)).toBe(0);
      await expect(pane).not.toHaveAttribute("data-keyboard", /.*/);
    });

    test("Wechsel auf eine andere Seite aus der offenen Unterhaltung: Kopf, Leiste und Scrollen sind wieder da", async ({ page }) => {
      await fakeVisualViewport(page);
      await mockServer(page);
      await page.goto("/messages");
      await acceptCookies(page);
      await page.getByTestId("conversation-item-user-2").click();
      await expect(page.getByTestId("conversation-message-m-30")).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("data-chat-fullscreen", "1");
      await expect(page.getByTestId("bottom-nav")).toBeHidden();

      // Wie ein Link aus einer Benachrichtigung: die App wechselt die Seite, ohne neu zu laden.
      await page.evaluate(() => {
        window.history.pushState({}, "", "/community");
        window.dispatchEvent(new window.PopStateEvent("popstate"));
      });
      await expect(page).toHaveURL(/\/community$/);
      await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);
      await expect(page.getByTestId("site-header")).toBeVisible();
      await expect(page.getByTestId("bottom-nav")).toBeVisible();
      expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY)).not.toBe("hidden");
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollHeight > window.innerHeight)).toBe(true);
      await page.mouse.move(size.width / 2, size.height / 2);
      await page.mouse.wheel(0, 600);
      await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
    });

    test("Melden und Blockieren stehen im Menü mit den drei Punkten; Zurück bringt Liste und Leiste wieder", async ({ page }) => {
      await fakeVisualViewport(page);
      await openConversation(page);
      const trigger = page.getByTestId("conversation-menu");
      await expect(trigger).toHaveAccessibleName("Melden oder blockieren");
      await expect(page.getByRole("button", { name: "Melden", exact: true })).toHaveCount(0);
      await trigger.click();
      const menu = page.getByRole("menu");
      await expect(menu).toBeVisible();
      await expect(menu.getByRole("menuitem")).toHaveText(["Benutzer melden", "Blockieren"]);
      // Einträge sind groß genug für den Finger (gemessen nach dem Aufgehen - davor ist das Menü noch leicht verkleinert).
      await expect.poll(async () => Math.round((await menu.getByRole("menuitem").first().boundingBox()).height)).toBeGreaterThanOrEqual(44);
      const box = await menu.boundingBox();
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(size.width);
      await shot(page, `chat-${size.width}-menu`);

      // Esc schließt, ein Tipp neben das Menü auch.
      await page.keyboard.press("Escape");
      await expect(menu).toBeHidden();
      await expect(trigger).toBeFocused();
      await trigger.click();
      await expect(menu).toBeVisible();
      await page.getByTestId("conversation-name").click();
      await expect(menu).toBeHidden();

      await page.getByTestId("conversation-back").click();
      await expect(page).toHaveURL(/\/messages$/);
      await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);
      await expect(page.getByTestId("bottom-nav")).toBeVisible();
      await expect(page.getByTestId("site-header")).toBeVisible();
      await expect(page.getByTestId("conversation-item-user-2")).toBeVisible();
    });
  });
}

test.describe("Tablet 768 hochkant", () => {
  test.use({ viewport: { width: 768, height: 1024 } });

  test("Liste links, Unterhaltung rechts - kein Vollbild", async ({ page, isMobile }) => {
    test.skip(isMobile, "Tablet-Breite im Desktop-Projekt");
    await openConversation(page);
    await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);
    await expect(page.getByTestId("site-header")).toBeVisible();
    await expect(page.getByTestId("conversation-item-user-2")).toBeVisible();
    await expect(page.getByTestId("conversation-back")).toBeHidden();
    expect(await page.getByTestId("conversation-pane").evaluate((el) => getComputedStyle(el).position)).not.toBe("fixed");
  });
});

test.describe("PC 1440", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("unverändert: Liste links, Chat rechts im Seitenrahmen mit Kopf und Fußzeile; Melden und Blockieren im Menü", async ({ page, isMobile }) => {
    test.skip(isMobile, "PC-Breite im Desktop-Projekt");
    await openConversation(page);
    await expect(page.locator("html")).not.toHaveAttribute("data-chat-fullscreen", /.*/);
    await expect(page.getByTestId("site-header")).toBeVisible();
    await expect(page.getByTestId("bottom-nav")).toBeHidden();
    await expect(page.locator("footer")).toBeAttached();
    await expect(page.getByTestId("conversation-back")).toBeHidden();

    const list = await page.getByTestId("conversation-item-user-2").boundingBox();
    const pane = await page.getByTestId("conversation-pane").boundingBox();
    expect(list.x + list.width).toBeLessThanOrEqual(pane.x);
    expect(pane.y).toBeGreaterThan(60);
    expect(await page.getByTestId("conversation-pane").evaluate((el) => getComputedStyle(el).position)).not.toBe("fixed");
    await expect(page.getByTestId("direct-chat-send")).toContainText("Senden");
    await shot(page, "chat-1440");

    await page.getByTestId("conversation-menu").click();
    await expect(page.getByRole("menu").getByRole("menuitem")).toHaveText(["Benutzer melden", "Blockieren"]);
    await shot(page, "chat-1440-menu");
    await page.keyboard.press("Escape");

    // Die Fußzeile steht weiter unter der Seite.
    await page.locator("footer").scrollIntoViewIfNeeded();
    await expect(page.locator("footer")).toBeVisible();
  });
});

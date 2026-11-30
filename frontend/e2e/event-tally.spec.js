const zlib = require("node:zlib");
const { test, expect } = require("@playwright/test");

// Getränke-Strichliste am Event (#2616):
// - Handy (390 px): Getränke mit Preis, Tipp setzt einen Strich, eigene Summe, eigenen Strich zurücknehmen.
// - Terminal am Tablet (1024 und 1280 px): Namen als Kacheln, Getränk wählen, Bestätigung mit eigener Summe, Rückgängig.
// - Verwaltung (1440 px): Getränke aus Dolibarr, Summen je Person, „bezahlt“ abhaken, Striche einsehen.
// - Bilder der Getränke (#2634) überall, mit Bild und ohne (Platzhalter), Hinweis in der Verwaltung.
// Die API ist nachgestellt (nichts geht an Dolibarr, nichts wird verschickt), die Uhr steht fest; Namen sind erfunden. Mit
// SHOT_DIR legt der Lauf Bildschirmfotos dort ab (nicht im Repo).

test.use({ timezoneId: "Europe/Vienna", locale: "de-AT" });

const NOW = new Date("2026-12-31T21:30:00Z");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

// Bilder der Getränke (#2634): synthetische PNGs mit durchsichtigem Grund, hier gezeichnet - eine Flasche, ein Glas, eine
// dunkle Dose (prüft die Lesbarkeit auf dunklem Grund). Glühwein und Wasser haben kein Bild: dort steht der Platzhalter.
const CRC_TABLE = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
function crc32(buffer) {
  let c = 0xffffffff;
  for (const byte of buffer) c = CRC_TABLE[(c ^ byte) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
function chunk(type, data) {
  const head = Buffer.alloc(8);
  head.writeUInt32BE(data.length, 0);
  head.write(type, 4, "ascii");
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([head.subarray(4), data])), 0);
  return Buffer.concat([head, data, crc]);
}
function png(size, paint) {
  const rows = Buffer.alloc(size * (size * 4 + 1));
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const [r, g, b, a] = paint(x / size, y / size) || [0, 0, 0, 0];
      rows.set([r, g, b, a], y * (size * 4 + 1) + 1 + x * 4);
    }
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header.set([8, 6, 0, 0, 0], 8);
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", header), chunk("IDAT", zlib.deflateSync(rows)), chunk("IEND", Buffer.alloc(0))]);
}
const PICTURES = {
  // Bierflasche: Hals, Körper, Etikett.
  "bier.png": png(256, (x, y) => {
    if (Math.abs(x - 0.5) < 0.06 && y > 0.1 && y < 0.36) return [118, 74, 24, 255];
    if (Math.abs(x - 0.5) < 0.15 && y >= 0.36 && y < 0.9) return Math.abs(y - 0.6) < 0.09 ? [236, 214, 150, 255] : [150, 92, 28, 255];
    return null;
  }),
  // Spritzerglas: nach unten schmaler, hell mit Perlen.
  "spritzer.png": png(256, (x, y) => {
    const half = 0.1 + (0.9 - y) * 0.22;
    if (y > 0.18 && y < 0.82 && Math.abs(x - 0.5) < half) return (x * 37 + y * 53) % 0.2 < 0.012 ? [255, 255, 255, 255] : [242, 214, 120, 215];
    if (y >= 0.82 && y < 0.88 && Math.abs(x - 0.5) < 0.2) return [220, 220, 220, 230];
    return null;
  }),
  // Dunkle Dose: fast schwarz - auf dunklem Grund nur mit Mulde und Schatten lesbar.
  "cola.png": png(256, (x, y) => {
    if (Math.abs(x - 0.5) < 0.2 && y > 0.14 && y < 0.86) return Math.abs(y - 0.5) < 0.06 ? [196, 30, 40, 255] : [34, 26, 26, 255];
    return null;
  }),
};
const DRINKS = [
  { id: "d-bier", name: "Bier 0,5", price_cents: 350, image_url: "/api/static/uploads/bier.png" },
  { id: "d-spritzer", name: "Spritzer", price_cents: 250, image_url: "/api/static/uploads/spritzer.png" },
  { id: "d-cola", name: "Cola", price_cents: 200, image_url: "/api/static/uploads/cola.png" },
  { id: "d-gluehwein", name: "Glühwein", price_cents: 400, image_url: null },
  { id: "d-wasser", name: "Wasser", price_cents: 0, image_url: null },
];
/** Ein Bild der Website (auch eine kleinere Fassung `?w=`) - sonst `null`. */
function drinkPicture(route, path) {
  const name = path.startsWith("/api/static/uploads/") ? path.split("/").pop() : "";
  return name && PICTURES[name] ? route.fulfill({ status: 200, contentType: "image/png", body: PICTURES[name] }) : null;
}
/** Wartet, bis die Bilder der Kacheln wirklich geladen sind - das Foto zeigt sie dann. */
async function picturesLoaded(scope) {
  // Bilder unterhalb des Fensters laden sonst erst beim Hinscrollen (loading="lazy") - für das Foto sofort.
  await scope.locator(".tally-drink-img__pic").evaluateAll((items) => items.forEach((img) => { img.loading = "eager"; }));
  await expect.poll(() => scope.locator(".tally-drink-img__pic").evaluateAll((items) => items.length > 0 && items.every((img) => img.complete && img.naturalWidth > 0))).toBe(true);
}
const GUESTS = ["Anna", "Ben", "Clara", "David", "Elif", "Felix", "Greta", "Hannes", "Ida", "Jonas", "Lena", "Paula"]
  .map((name, index) => ({ key: `r:reg${index + 1}`, kind: "user", name, tag: name === "Anna" ? "B." : "" }))
  .concat([{ key: "r:reg13", kind: "door", name: "Anna", tag: "an der Tür" }]);
const EVENT = {
  id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026", status: "registration_open", visibility: "public", event_type: "general",
  start_date: "2026-12-31T16:00:00+00:00", end_date: "2027-01-01T01:00:00+00:00", show_map: false,
  location: "Vereinsheim", address: "Vereinsweg 1", postal_code: "6410", city: "Telfs", country: "Österreich",
  locations: [{ key: "ort-1", name: "Vereinsheim", address_line: "Vereinsweg 1, 6410 Telfs, Österreich", map_query: "Vereinsweg 1, 6410 Telfs, Österreich" }],
  has_registration: true, max_participants: 30, public_phase: { state: "live", label: "Läuft" },
  registration_summary: { registered_count: 12, waitlist_count: 0, reserved_seats: 12, companion_count: 0, spots_left: 18 },
  registrations: [], sponsors: [], albums: [], news: [], f1_challenges: [], partners: [], tournaments: [], polls: [],
};
const OWN = { id: "r1", status: "checked_in", seat_count: 1, companion_count: 0, can_cancel: false };
const USER = { id: "u12", username: "paula", display_name: "Paula", role: "player", roles: ["player"], areas: [] };
const ADMIN = { id: "admin-1", email: "admin@example.test", display_name: "Leitung", username: "leitung", role: "tournament_admin",
  is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true };

function mark(id, drink, minutes, via = "Handy/Website") {
  return { id, drink_id: drink.id, drink_name: drink.name, price_cents: drink.price_cents, created_at: new Date(NOW.getTime() - minutes * 60000).toISOString(),
    via: via === "Terminal" ? "terminal" : "web", via_label: via, can_revoke: via !== "Terminal", drink_image_url: drink.image_url || null };
}

function ownTally(marks, paid = 0) {
  const total = marks.reduce((sum, row) => sum + row.price_cents, 0);
  return {
    enabled: true, status: "open", status_label: "Offen", drinks: DRINKS, can_mark: true, reason: null, reason_text: "",
    guests: [{ key: "user:u12", kind: "user", self: true, name: "", count: marks.length, total_cents: total, paid_cents: paid,
      balance_cents: Math.max(total - paid, 0), overpaid_cents: 0, pay_status: total ? (paid >= total ? "paid" : "open") : "none",
      pay_label: total ? (paid >= total ? "Bezahlt" : "Offen") : "Keine Striche", marks: [...marks].reverse() }],
  };
}

async function consent(page) {
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
}

async function noSideScroll(page) {
  const overflow = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(2);
}

async function shot(target, name) {
  const dir = process.env.SHOT_DIR;
  if (dir) await target.screenshot({ path: `${dir}/${name}.png` });
}

test.describe("Handy (390 px)", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
  });

  test("Getränk antippen setzt einen Strich, die eigene Summe steigt, eigener Strich lässt sich zurücknehmen", async ({ page }) => {
    const marks = [mark("m1", DRINKS[0], 95, "Terminal"), mark("m2", DRINKS[2], 40)];
    const posted = [];
    await consent(page);
    await page.route("**/api/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (path === "/api/events/silvesterparty") return route.fulfill(json({ ...EVENT, own_registration: OWN, tally: ownTally(marks) }));
      if (path === "/api/events/e-silvester/tally/marks" && request.method() === "POST") {
        const body = request.postDataJSON();
        posted.push(body);
        const drink = DRINKS.find((row) => row.id === body.drink_id);
        marks.push(mark(`m${marks.length + 1}`, drink, 0));
        return route.fulfill(json({ mark: marks.at(-1), duplicate: false, tally: ownTally(marks) }));
      }
      const revoke = path.match(/^\/api\/events\/e-silvester\/tally\/marks\/([^/]+)\/revoke$/);
      if (revoke) {
        marks.splice(marks.findIndex((row) => row.id === revoke[1]), 1);
        return route.fulfill(json({ ok: true, tally: ownTally(marks) }));
      }
      if (path === "/api/events/silvesterparty/friends") return route.fulfill(json({ sharing: true, hint: false, friends: [] }));
      if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
      if (path === "/api/auth/me") return route.fulfill(json(USER));
      return drinkPicture(route, path) || route.abort();
    });
    await page.goto("/events/silvesterparty");
    const tally = page.getByTestId("event-tally");
    await expect(tally.getByTestId("event-tally-total")).toHaveText("5,50 €");
    // Bilder der Getränke (#2634): mit Bild das Bild, ohne Bild das Glas-Symbol; die eigenen Striche klein mit Bild.
    await expect(tally.getByTestId("event-tally-drink-image-d-bier")).toHaveAttribute("data-image", "bild");
    await expect(tally.getByTestId("event-tally-drink-image-d-gluehwein")).toHaveAttribute("data-image", "platzhalter");
    await expect(tally.getByTestId("event-tally-marks").locator("[data-image='bild']")).toHaveCount(2);
    await expect(tally.getByTestId("event-tally-sumline")).toHaveText("2 Striche · 5,50 €");
    await expect(tally.getByTestId("event-tally-pay")).toContainText("Offen");
    await expect(tally.getByTestId("event-tally-marks")).toContainText("heute 21:50 · Handy/Website");
    await expect(tally.getByTestId("event-tally-marks")).toContainText("heute 20:55 · Terminal");
    await tally.scrollIntoViewIfNeeded();
    await noSideScroll(page);

    await tally.getByTestId("event-tally-drink-d-spritzer").click();
    await expect.poll(() => posted.length).toBe(1);
    expect(posted[0].drink_id).toBe("d-spritzer");
    expect(posted[0].tap_id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
    await expect(tally.getByTestId("event-tally-total")).toHaveText("8,00 €");
    await expect(tally.getByTestId("event-tally-sumline")).toHaveText("3 Striche · 8,00 €");
    await page.mouse.move(0, 0);
    await tally.evaluate((element) => element.scrollIntoView({ block: "start" }));
    await picturesLoaded(tally);
    await page.waitForTimeout(500);
    await shot(tally, "handy-eigene-summe-390");

    await tally.getByTestId("event-tally-revoke-m3").click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Strich zurücknehmen?");
    await expect(dialog).toContainText("Spritzer (2,50 €)");
    await dialog.getByTestId("confirm-dialog-confirm").click();
    await expect(tally.getByTestId("event-tally-total")).toHaveText("5,50 €");
    await noSideScroll(page);
  });
});

for (const [label, width, height] of [["tablet-hoch", 1024, 1366], ["tablet-quer", 1280, 800]]) {
  test.describe(`Terminal ${label} (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(Boolean(isMobile), "das Terminal ist ein Tablet - das Handy-Projekt prüft nur die Handy-Breite");
      await page.setViewportSize({ width, height });
    });

    test("Name antippen, Getränk wählen, Bestätigung mit eigener Summe, Rückgängig", async ({ page }) => {
      const posted = [];
      const revoked = [];
      await consent(page);
      await page.route("**/api/**", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        const path = url.pathname;
        if (url.searchParams.get("key") !== "terminal-schluessel" && path.includes("/tally/terminal")) return route.fulfill(json({ detail: "Dieser Terminal-Zugang gilt nicht (mehr)." }, 403));
        if (path === "/api/events/e-silvester/tally/terminal") {
          return route.fulfill(json({ event: { id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026" }, status: "open", status_label: "Offen", drinks: DRINKS, guests: GUESTS }));
        }
        if (path.startsWith("/api/events/e-silvester/tally/terminal/guests/")) {
          return route.fulfill(json({ key: "r:reg12", name: "Paula", last_mark: null }));
        }
        if (path === "/api/events/e-silvester/tally/terminal/marks" && request.method() === "POST") {
          const body = request.postDataJSON();
          posted.push(body);
          const drink = DRINKS.find((row) => row.id === body.drink_id);
          return route.fulfill(json({ mark: { id: "m-neu", drink_id: drink.id, drink_name: drink.name, price_cents: drink.price_cents, created_at: NOW.toISOString(), can_revoke: true },
            duplicate: false, guest: { key: body.guest_key, name: "Paula" }, total_cents: 900 }));
        }
        if (path === "/api/events/e-silvester/tally/terminal/marks/m-neu/revoke") {
          revoked.push(path);
          return route.fulfill(json({ ok: true }));
        }
        if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
        if (path === "/api/auth/me") return route.fulfill(json({ detail: "nicht angemeldet" }, 401));
        return drinkPicture(route, path) || route.abort();
      });
      await page.goto("/display/event/e-silvester/strichliste?key=terminal-schluessel");
      const terminal = page.getByTestId("tally-terminal");
      await expect(terminal.getByTestId("tally-terminal-guest-r:reg12")).toHaveText("Paula");
      // Zweimal „Anna“: der Zusatz unterscheidet die Kacheln.
      await expect(terminal.getByTestId("tally-terminal-tag-r:reg1")).toHaveText("B.");
      await expect(terminal.getByTestId("tally-terminal-tag-r:reg13")).toHaveText("an der Tür");
      // Bei den Namen stehen keine Beträge - keine Summen anderer.
      await expect(terminal).not.toContainText("€");
      expect(await terminal.locator("[data-testid^='tally-terminal-guest-']").count()).toBe(13);
      // Große Ziele am Tablet: jede Kachel mindestens 88 px hoch.
      const box = await terminal.getByTestId("tally-terminal-guest-r:reg1").boundingBox();
      expect(box.height).toBeGreaterThanOrEqual(88);
      await noSideScroll(page);
      // Der Seitenwechsel blendet ein - das Foto zeigt den fertigen Stand.
      await page.waitForTimeout(900);
      await shot(page, `terminal-kacheln-${width}`);

      await terminal.getByTestId("tally-terminal-guest-r:reg12").click();
      await expect(page.getByRole("heading", { name: "Für Paula" })).toBeVisible();
      const drinkBox = await terminal.getByTestId("tally-terminal-drink-d-bier").boundingBox();
      expect(drinkBox.height).toBeGreaterThanOrEqual(120);
      // Große Kacheln mit dem Bild des Getränks (#2634); ohne Bild das Glas-Symbol in derselben Mulde, gleich groß.
      await expect(terminal.getByTestId("tally-terminal-drink-image-d-bier")).toHaveAttribute("data-image", "bild");
      await expect(terminal.getByTestId("tally-terminal-drink-image-d-gluehwein")).toHaveAttribute("data-image", "platzhalter");
      const pictureBox = await terminal.getByTestId("tally-terminal-drink-image-d-bier").boundingBox();
      const placeholderBox = await terminal.getByTestId("tally-terminal-drink-image-d-gluehwein").boundingBox();
      expect(Math.round(pictureBox.width)).toBe(120);
      expect(Math.round(placeholderBox.height)).toBe(Math.round(pictureBox.height));
      // Die Kacheln einer Reihe sind gleich hoch - mit und ohne Bild.
      const heights = await terminal.locator("[data-testid^='tally-terminal-drink-d-']").evaluateAll((items) => items.map((item) => Math.round(item.getBoundingClientRect().height)));
      expect(new Set(heights).size).toBe(1);
      await picturesLoaded(terminal);
      await noSideScroll(page);
      await page.waitForTimeout(600);
      await shot(page, `terminal-getraenk-${width}`);
      // Detail-Runde (Review K1): beim Drücken hebt sich das Bild an - das Einblenden darf das nicht überstimmen. Losgelassen
      // wird neben der Kachel, damit kein Strich entsteht.
      const cola = terminal.getByTestId("tally-terminal-drink-d-cola");
      const colaBox = await cola.boundingBox();
      await page.mouse.move(colaBox.x + colaBox.width / 2, colaBox.y + colaBox.height / 2);
      await page.mouse.down();
      await page.waitForTimeout(400);
      // Vergrößerung aus der Matrix: angehoben ist sie über 1 (ohne Anheben „none“ bzw. matrix(1, 0, 0, 1, 0, 0)).
      const lifted = await cola.locator(".tally-drink-img__pic").evaluate((img) => new window.DOMMatrixReadOnly(window.getComputedStyle(img).transform).a);
      await page.mouse.move(2, 2);
      await page.mouse.up();
      expect(lifted).toBeGreaterThan(1.01);
      expect(posted).toHaveLength(0);

      await terminal.getByTestId("tally-terminal-drink-d-bier").click();
      await expect.poll(() => posted.length).toBe(1);
      expect(posted[0]).toMatchObject({ guest_key: "r:reg12", drink_id: "d-bier" });
      await expect(terminal.getByTestId("tally-terminal-confirm-text")).toHaveText("Bier 0,5 für Paula");
      await expect(terminal.getByTestId("tally-terminal-own-total")).toHaveText("Deine Summe: 9,00 €");
      await expect(terminal.getByTestId("tally-terminal-confirm-image")).toHaveAttribute("data-image", "bild");
      // Die Bestätigung ist fertig gezeichnet, bevor das Foto kommt.
      await page.waitForTimeout(900);
      await shot(page, `terminal-bestaetigung-${width}`);

      await terminal.getByTestId("tally-terminal-undo").click();
      await expect.poll(() => revoked.length).toBe(1);
      await expect(terminal.getByTestId("tally-terminal-confirm-text")).toHaveText("Bier 0,5 zurückgenommen");
      // Nach dem Zurücknehmen keine Summe - sonst ließe sich jede Summe am Terminal auslesen.
      await expect(terminal.getByTestId("tally-terminal-own-total")).toHaveCount(0);
      await terminal.getByTestId("tally-terminal-done").click();
      await expect(terminal.getByTestId("tally-terminal-guest-r:reg1")).toBeVisible();
    });

    test("ohne gültigen Zugang nur der Hinweis", async ({ page }) => {
      await consent(page);
      await page.route("**/api/**", (route) => {
        const path = new URL(route.request().url()).pathname;
        if (path.includes("/tally/terminal")) return route.fulfill(json({ detail: "Dieser Terminal-Zugang gilt nicht (mehr)." }, 403));
        if (path === "/api/auth/me") return route.fulfill(json({ detail: "nicht angemeldet" }, 401));
        if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD" }));
        return route.abort();
      });
      await page.goto("/display/event/e-silvester/strichliste?key=falsch");
      await expect(page.getByTestId("tally-terminal-refused")).toContainText("gilt nicht");
      await expect(page.locator("[data-testid^='tally-terminal-guest-']")).toHaveCount(0);
    });
  });
}

test.describe("Verwaltung (1440 px)", () => {
  test.beforeEach(async ({ page, isMobile }) => {
    test.skip(Boolean(isMobile), "die Verwaltung prüft der PC");
    await page.setViewportSize({ width: 1440, height: 1000 });
  });

  test("Getränke aus Dolibarr, Summen je Person, bezahlt abhaken, Striche einsehen", async ({ page }) => {
    const paid = [];
    const added = [];
    // Bilder (#2634): Bier und Spritzer aus Dolibarr, Cola mit einem als PNG getarnten SVG (Hinweis, ohne Bild),
    // Glühwein als eigener Eintrag ohne Bild.
    const fromDolibarr = (file) => ({ image_source: "dolibarr", image_file: file, image_taken_at: "2026-12-30T10:00:00Z", image_issue: null, image_issue_text: "", image_note_text: "" });
    const drinks = [
      { ...DRINKS[0], active: true, source: "dolibarr", product_id: 31, product_ref: "BIER", price_taken_at: "2026-12-30T10:00:00Z", marks: 14, ...fromDolibarr("bier.png") },
      { ...DRINKS[1], active: true, source: "dolibarr", product_id: 32, product_ref: "SPRITZER", price_taken_at: "2026-12-30T10:00:00Z", marks: 6, ...fromDolibarr("spritzer.png") },
      { ...DRINKS[2], image_url: null, active: true, source: "dolibarr", product_id: 35, product_ref: "COLA", price_taken_at: "2026-12-30T10:00:00Z", marks: 5,
        image_issue: "svg", image_issue_text: "Das Bild ist ein SVG – das geht aus Sicherheitsgründen nicht. Bitte als PNG oder WebP hinterlegen. Das Getränk steht ohne Bild da." },
      { ...DRINKS[3], active: true, source: "manual", product_id: null, product_ref: "", price_taken_at: "2026-12-31T15:00:00Z", marks: 3, image_issue: null },
    ];
    const guestRow = (name, index, count, total, paidCents = 0) => ({
      key: `user:u${index}`, kind: "user", kind_label: "Angemeldet", name, registered: true, count, total_cents: total, paid_cents: paidCents,
      balance_cents: Math.max(total - paidCents, 0), overpaid_cents: 0, pay_status: total ? (paidCents >= total ? "paid" : "open") : "none",
      pay_label: total ? (paidCents >= total ? "Bezahlt" : "Offen") : "Keine Striche", paid_at: paidCents ? "2026-12-31T21:00:00Z" : null, paid_by_name: paidCents ? "Leitung" : "",
      tag: "", revoked_count: name === "Ben" ? 1 : 0,
    });
    const manage = true;
    let guests = [guestRow("Anna", 1, 5, 1650, 1650), guestRow("Ben", 2, 3, 1050), guestRow("Clara", 3, 0, 0), guestRow("Paula", 12, 4, 1250, 900)];
    const view = () => {
      const total = guests.reduce((sum, row) => sum + row.total_cents, 0);
      const paidTotal = guests.reduce((sum, row) => sum + Math.min(row.paid_cents, row.total_cents), 0);
      return { enabled: true, status: "open", status_label: "Offen", closed_at: null, closed_by_name: "", can_manage: manage, window: "open", window_text: "",
        event: { id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026" }, drinks, guests,
        totals: { total_cents: total, paid_cents: paidTotal, open_cents: total - paidTotal, marks: 12, guests: 3, open_guests: guests.filter((row) => row.pay_status === "open").length },
        terminals: [{ id: "t1", label: "Tablet Bar", created_at: "2026-12-31T15:00:00Z", last_used_at: "2026-12-31T21:20:00Z" }] };
    };
    await consent(page);
    await page.route("**/api/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (path === "/api/auth/me") return route.fulfill(json(ADMIN));
      if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
      if (path === "/api/events/meta") return route.fulfill(json({ types: [{ k: "general", l: "Allgemein" }], statuses: [{ k: "registration_open", l: "Anmeldung offen" }],
        visibilities: [{ k: "public", l: "Öffentlich", short: "Alle" }] }));
      if (path === "/api/admin/events/e-silvester") return route.fulfill(json({ ...EVENT, active_registration_count: 12, place_plans: [], place_plan: null, place_plan_history: [] }));
      if (path === "/api/admin/events/e-silvester/polls") return route.fulfill(json([]));
      if (path === "/api/admin/events/e-silvester/tally" && request.method() === "GET") return route.fulfill(json(view()));
      if (path === "/api/admin/events/e-silvester/tally/products") {
        return route.fulfill(json({ available: true, source: "goods", complete: true, limit: 1000, products: [
          // Wie der Server: nach Namen sortiert.
          { id: 34, ref: "PFAND", label: "Becherpfand", amount_cents: 100, tax_rate: 0, kind: "service" },
          { id: 31, ref: "BIER", label: "Bier 0,5", amount_cents: 350, tax_rate: 0, kind: "product" },
          { id: 33, ref: "SEKT", label: "Sekt zum Anstoßen", amount_cents: 300, tax_rate: 0, kind: "product" },
        ] }));
      }
      if (path === "/api/admin/events/e-silvester/tally/drinks" && request.method() === "POST") {
        added.push(request.postDataJSON());
        drinks.push({ id: "d-sekt", name: "Sekt zum Anstoßen", price_cents: 300, active: true, source: "dolibarr", product_id: 33, product_ref: "SEKT", price_taken_at: NOW.toISOString(), marks: 0,
          image_url: null, image_issue: "none", image_issue_text: "In Dolibarr hat das Produkt unter „Verknüpfte Dateien“ kein Bild – das Getränk steht ohne Bild da." });
        return route.fulfill(json({ ...view(), image_notice: "In Dolibarr hat das Produkt unter „Verknüpfte Dateien“ kein Bild – das Getränk steht ohne Bild da." }));
      }
      const pay = path.match(/^\/api\/admin\/events\/e-silvester\/tally\/guests\/([^/]+)\/paid$/);
      if (pay) {
        const key = decodeURIComponent(pay[1]);
        const body = request.postDataJSON();
        paid.push({ key, ...body });
        guests = guests.map((row) => (row.key === key ? guestRow(row.name, Number(key.slice(6)), row.count, row.total_cents, body.paid ? body.amount_cents : 0) : row));
        return route.fulfill(json({}));
      }
      const marksOf = path.match(/^\/api\/admin\/events\/e-silvester\/tally\/guests\/([^/]+)\/marks$/);
      if (marksOf) {
        return route.fulfill(json({ key: "user:u2", name: "Ben", closed: false, count: 3, total_cents: 1050, paid_cents: 0, balance_cents: 1050, pay_status: "open", marks: [
          { ...mark("b3", DRINKS[0], 10, "Terminal"), device_label: "Tablet Bar", created_by_name: "", note: "", revoked_at: null },
          { ...mark("b2", DRINKS[0], 50), device_label: "", created_by_name: "Ben", note: "", revoked_at: null },
          { ...mark("b1", DRINKS[1], 70, "Terminal"), device_label: "Tablet Bar", created_by_name: "", note: "", can_revoke: false,
            revoked_at: new Date(NOW.getTime() - 69 * 60000).toISOString(), revoked_via_label: "Terminal", revoked_device_label: "Tablet Bar", revoked_by_name: "", revoke_reason: "" },
          { ...mark("b0", DRINKS[0], 90, "Terminal"), device_label: "Tablet Bar", created_by_name: "", note: "", revoked_at: null },
        ] }));
      }
      if (path === "/api/events/e-silvester/program") return route.fulfill(json({ event: { id: "e-silvester" }, tournaments: [], fastlaps: [], candidates: { tournaments: [], fastlaps: [] }, defaults: {}, sponsors: { items: [], own_choice: false } }));
      if (path.startsWith("/api/feedback/")) return route.fulfill(json({ count: 0, items: [] }));
      if (path.startsWith("/api/access-links")) return route.fulfill(json([]));
      if (path === "/api/partners") return route.fulfill(json([]));
      return drinkPicture(route, path) || route.abort();
    });
    await page.goto("/admin/events/e-silvester");
    const panel = page.getByTestId("tally-admin");
    await expect(panel.getByTestId("tally-admin-enabled")).toBeChecked();
    await expect(panel.getByTestId("tally-admin-drink-d-bier")).toContainText("aus Dolibarr · BIER");
    await expect(panel.getByTestId("tally-admin-drink-d-gluehwein")).toContainText("eigener Eintrag (nicht aus Dolibarr)");
    // Bilder (#2634): Herkunft je Getränk, der Grund in Warnfarbe, Upload nur beim eigenen Eintrag.
    await expect(panel.getByTestId("tally-admin-drink-image-d-bier")).toHaveAttribute("data-image", "bild");
    await expect(panel.getByTestId("tally-admin-drink-image-line-d-bier")).toContainText("Bild aus Dolibarr (bier.png)");
    await expect(panel.getByTestId("tally-admin-drink-image-issue-d-cola")).toContainText("SVG");
    await expect(panel.getByTestId("tally-admin-drink-image-d-cola")).toHaveAttribute("data-image", "platzhalter");
    await expect(panel.getByTestId("tally-admin-drink-upload-d-bier")).toHaveCount(0);
    await expect(panel.getByTestId("tally-admin-drink-upload-d-gluehwein")).toHaveCount(1);
    await picturesLoaded(panel.getByTestId("tally-admin-drinks"));
    await expect(panel.getByTestId("tally-admin-totals")).toContainText("Gesamt 39,50 € · bezahlt 25,50 € · offen 14,00 €");
    await expect(panel.getByTestId("tally-admin-pay-user:u1")).toContainText("Bezahlt");
    await expect(panel.getByTestId("tally-admin-guest-user:u12")).toContainText("bezahlt 9,00 € (Leitung, heute 22:00) · offen 3,50 €");
    const select = panel.getByTestId("tally-admin-product");
    await expect(select.locator("option")).toHaveText(["– Produkt wählen –", "Becherpfand · 1,00 € (Leistung)", "Sekt zum Anstoßen · 3,00 €"]);
    await noSideScroll(page);
    // Je Abschnitt ein Foto, oben im Fenster - die Leiste „Speichern“ unten verdeckt dann nichts.
    for (const [id, name] of [["tally-admin-drinks", "verwaltung-getraenke-1440"], ["tally-admin-sums", "verwaltung-summen-1440"]]) {
      await panel.getByTestId(id).evaluate((element) => element.scrollIntoView({ block: "start" }));
      await shot(panel.getByTestId(id), name);
    }

    await select.selectOption("33");
    await panel.getByTestId("tally-admin-product-add").click();
    await expect.poll(() => added.length).toBe(1);
    expect(added[0]).toEqual({ product_id: 33 });
    await expect(panel.getByTestId("tally-admin-drink-d-sekt")).toContainText("Sekt zum Anstoßen · 3,00 €");
    // Ohne Bild in Dolibarr: das Getränk ist da, der Grund kommt als Meldung und steht am Getränk.
    await expect(panel.getByTestId("tally-admin-drink-image-issue-d-sekt")).toContainText("kein Bild");
    await expect(page.getByText("In Dolibarr hat das Produkt unter „Verknüpfte Dateien“ kein Bild", { exact: false }).first()).toBeVisible();

    await panel.getByTestId("tally-admin-paid-user:u2").check();
    await expect.poll(() => paid.length).toBe(1);
    expect(paid[0]).toEqual({ key: "user:u2", paid: true, amount_cents: 1050 });
    await expect(panel.getByTestId("tally-admin-pay-user:u2")).toContainText("Bezahlt");

    await panel.getByTestId("tally-admin-open-user:u2").click();
    const detail = panel.getByTestId("tally-admin-marks-user:u2");
    await expect(detail).toContainText("Terminal (Tablet Bar)");
    await expect(detail).toContainText("zurückgenommen heute 21:21 · Terminal (Tablet Bar)");
    await expect(detail.locator("[data-image='bild']")).toHaveCount(4);
    await picturesLoaded(detail);
    await page.mouse.move(0, 0);
    await detail.evaluate((element) => element.scrollIntoView({ block: "start" }));
    await shot(detail, "verwaltung-striche-einer-person-1440");
  });
});

test.describe("Kasse mit Finanzen allein (1440 px)", () => {
  test.beforeEach(async ({ page, isMobile }) => {
    test.skip(Boolean(isMobile), "die Kasse prüft der PC");
    await page.setViewportSize({ width: 1440, height: 1000 });
  });

  test("Strichlisten unter Finanzen: Übersicht, Summen, bezahlt abhaken - ohne Getränke und Terminals", async ({ page }) => {
    const paid = [];
    const KASSIER = { id: "kassier-1", email: "kassier@example.test", display_name: "Kassier", username: "kassier", role: "player", areas: ["finance"],
      mfa_enabled: true, auth_mfa_verified: true };
    const row = (key, name, count, total, paidCents = 0) => ({ key, kind: key.startsWith("door") ? "door" : "user", kind_label: key.startsWith("door") ? "An der Tür" : "Angemeldet",
      name, tag: "", registered: true, count, revoked_count: 0, total_cents: total, paid_cents: paidCents, balance_cents: Math.max(total - paidCents, 0), overpaid_cents: 0,
      pay_status: paidCents >= total ? "paid" : "open", pay_label: paidCents >= total ? "Bezahlt" : "Offen", paid_at: paidCents ? "2026-12-31T21:00:00Z" : null, paid_by_name: paidCents ? "Kassier" : "" });
    const collected = () => guests.reduce((sum, item) => sum + Math.min(item.paid_cents, item.total_cents), 0);
    let guests = [row("user:u1", "Anna", 5, 1650), row("door:w1", "Tom", 2, 700), row("user:u12", "Paula", 4, 1250, 1250)];
    const view = () => ({ enabled: true, status: "open", status_label: "Offen", closed_at: null, closed_by_name: "", can_manage: false, window: "open", window_text: "",
      event: { id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026" }, drinks: [], terminals: [], guests,
      totals: { total_cents: 3600, paid_cents: collected(), open_cents: 3600 - collected(), marks: 11, guests: 3,
        open_guests: guests.filter((item) => item.pay_status === "open").length } });
    await consent(page);
    await page.route("**/api/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (path === "/api/auth/me") return route.fulfill(json(KASSIER));
      if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
      if (path === "/api/admin/tallies") {
        return route.fulfill(json({ can_manage: false, events: [{ id: "e-silvester", name: "Silvesterparty 2026", slug: "silvesterparty", start_date: "2026-12-31T16:00:00+00:00",
          closed: false, total_cents: 3600, paid_cents: 1250, open_cents: 2350, marks: 11 }] }));
      }
      if (path === "/api/admin/events/e-silvester/tally") return route.fulfill(json(view()));
      const pay = path.match(/^\/api\/admin\/events\/e-silvester\/tally\/guests\/([^/]+)\/paid$/);
      if (pay) {
        const key = decodeURIComponent(pay[1]);
        const body = request.postDataJSON();
        paid.push({ key, ...body });
        guests = guests.map((item) => (item.key === key ? row(item.key, item.name, item.count, item.total_cents, body.paid ? body.amount_cents : 0) : item));
        return route.fulfill(json({}));
      }
      if (path.startsWith("/api/admin/")) return route.fulfill(json({}));
      return route.abort();
    });
    await page.goto("/admin/strichlisten");
    const list = page.getByTestId("tallies-list");
    await expect(list.getByTestId("tallies-row-e-silvester")).toContainText("offen 23,50 €");
    await noSideScroll(page);
    await shot(page.getByTestId("admin-tallies"), "kasse-uebersicht-1440");
    await list.getByTestId("tallies-row-e-silvester").click();
    const panel = page.getByTestId("tally-admin");
    await expect(panel.getByTestId("tally-admin-event")).toHaveText("Silvesterparty 2026");
    await expect(panel.getByTestId("tally-admin-cashier")).toBeVisible();
    await expect(panel.getByTestId("tally-admin-drinks")).toHaveCount(0);
    await expect(panel.getByTestId("tally-admin-terminals")).toHaveCount(0);
    await expect(panel.getByTestId("tally-admin-guest-door:w1")).toContainText("an der Tür");
    await panel.getByTestId("tally-admin-paid-door:w1").check();
    await expect.poll(() => paid.length).toBe(1);
    expect(paid[0]).toEqual({ key: "door:w1", paid: true, amount_cents: 700 });
    // Die Knöpfe stehen in jeder Zeile gleich weit rechts - auch bei langem Text (Bild vom 29.11.).
    const lefts = await Promise.all(["user:u1", "door:w1", "user:u12"].map((key) => panel.getByTestId(`tally-admin-open-${key}`).boundingBox().then((box) => Math.round(box.x))));
    expect(new Set(lefts).size).toBe(1);
    await page.mouse.move(0, 0);
    await shot(panel, "kasse-event-1440");
  });
});

for (const [label, width, height] of [["handy", 390, 844], ["pc", 1440, 900]]) {
  test.describe(`Terminal mit Begleit-Kachel (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(Boolean(isMobile) && width > 768, "das Handy-Projekt prüft die Handy-Breite");
      await page.setViewportSize({ width, height });
    });

    test(`${label}: Begleitung mit „Begleitung von …“, Strich unter ihrer Kennung`, async ({ page }) => {
      const posted = [];
      const guests = [
        { key: "r:reg1", kind: "user", name: "Paula", tag: "" },
        { key: "c:comp1", kind: "companion", name: "Gast Anna", tag: "Begleitung von Paula" },
        { key: "r:reg2", kind: "user", name: "Ben", tag: "" },
        { key: "c:comp2", kind: "companion", name: "Gast Moritz", tag: "Begleitung von Ben" },
      ];
      await consent(page);
      await page.route("**/api/**", async (route) => {
        const request = route.request();
        const path = new URL(request.url()).pathname;
        if (path === "/api/events/e-silvester/tally/terminal") {
          return route.fulfill(json({ event: { id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026" }, status: "open", status_label: "Offen",
            window: "open", window_text: "", drinks: DRINKS, guests }));
        }
        if (path.startsWith("/api/events/e-silvester/tally/terminal/guests/")) return route.fulfill(json({ key: "c:comp1", name: "Gast Anna", last_mark: null }));
        if (path === "/api/events/e-silvester/tally/terminal/marks" && request.method() === "POST") {
          posted.push(request.postDataJSON());
          return route.fulfill(json({ mark: { id: "m-1", drink_id: "d-spritzer", drink_name: "Spritzer", price_cents: 250, created_at: NOW.toISOString() },
            duplicate: false, guest: { key: "c:comp1", name: "Gast Anna" }, total_cents: 250 }));
        }
        if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
        if (path === "/api/auth/me") return route.fulfill(json({ detail: "nicht angemeldet" }, 401));
        return drinkPicture(route, path) || route.abort();
      });
      await page.goto("/display/event/e-silvester/strichliste?key=terminal-schluessel");
      const terminal = page.getByTestId("tally-terminal");
      const anna = terminal.getByTestId("tally-terminal-guest-c:comp1");
      await expect(anna).toContainText("Gast Anna");
      await expect(terminal.getByTestId("tally-terminal-tag-c:comp1")).toHaveText("Begleitung von Paula");
      await expect(terminal).not.toContainText("@");
      await noSideScroll(page);
      await page.waitForTimeout(900);
      await shot(page, `terminal-begleitung-${width}`);
      await anna.click();
      await terminal.getByTestId("tally-terminal-drink-d-spritzer").click();
      await expect.poll(() => posted.length).toBe(1);
      expect(posted[0]).toMatchObject({ guest_key: "c:comp1", drink_id: "d-spritzer" });
      await expect(terminal.getByTestId("tally-terminal-confirm-text")).toHaveText("Spritzer für Gast Anna");
    });
  });
}
// Bestand aus dem Dolibarr-Lager (#2655): „Nur noch X“ ab 5, bei 0 der schräge Stempel „Ausverkauft“ quer über der Kachel -
// die Kachel nimmt keinen Tipp. Der Stempel setzt einmal kurz auf; mit „Bewegung reduzieren“ steht er einfach da.
const STOCK_DRINKS = DRINKS.map((drink) => ({
  ...drink,
  ...(drink.id === "d-bier" ? { sold_out: false, stock_left: 3 } : {}),
  ...(drink.id === "d-cola" ? { sold_out: true, stock_left: 0 } : {}),
  ...(drink.id === "d-spritzer" ? { sold_out: false, stock_left: null } : {}),
}));

/** Der Drehwinkel (Grad) und die Größe eines Elements aus seiner Matrix. */
async function turnAndScale(locator) {
  return locator.evaluate((element) => {
    const matrix = new window.DOMMatrixReadOnly(window.getComputedStyle(element).transform);
    return { angle: Math.round(Math.atan2(matrix.b, matrix.a) * 180 / Math.PI), scale: Math.hypot(matrix.a, matrix.b) };
  });
}

test.describe("Bestand am Terminal (1280 px)", () => {
  test.beforeEach(async ({ page, isMobile }) => {
    test.skip(Boolean(isMobile), "das Terminal ist ein Tablet");
    await page.setViewportSize({ width: 1280, height: 800 });
  });

  for (const reduced of [false, true]) {
    test(`„Nur noch 3“ und „Ausverkauft“ als Stempel, leere Kachel nicht tippbar${reduced ? " – Bewegung reduziert" : ""}`, async ({ page }) => {
      const posted = [];
      if (reduced) await page.emulateMedia({ reducedMotion: "reduce" });
      await consent(page);
      await page.route("**/api/**", async (route) => {
        const request = route.request();
        const path = new URL(request.url()).pathname;
        if (path === "/api/events/e-silvester/tally/terminal") {
          return route.fulfill(json({ event: { id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026" }, status: "open", status_label: "Offen",
            window: "open", window_text: "", drinks: STOCK_DRINKS, guests: GUESTS }));
        }
        if (path.startsWith("/api/events/e-silvester/tally/terminal/guests/")) return route.fulfill(json({ key: "r:reg12", name: "Paula", last_mark: null }));
        if (path === "/api/events/e-silvester/tally/terminal/marks") {
          posted.push(request.postDataJSON());
          return route.fulfill(json({ detail: "Cola ist ausverkauft." }, 409));
        }
        if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
        if (path === "/api/auth/me") return route.fulfill(json({ detail: "nicht angemeldet" }, 401));
        return drinkPicture(route, path) || route.abort();
      });
      await page.goto("/display/event/e-silvester/strichliste?key=terminal-schluessel");
      const terminal = page.getByTestId("tally-terminal");
      await terminal.getByTestId("tally-terminal-guest-r:reg12").click();
      await expect(terminal.getByTestId("tally-terminal-drink-left-d-bier")).toHaveText("Nur noch 3");
      await expect(terminal.getByTestId("tally-terminal-drink-left-d-spritzer")).toHaveCount(0);
      const cola = terminal.getByTestId("tally-terminal-drink-d-cola");
      const stamp = terminal.getByTestId("tally-terminal-drink-stamp-d-cola");
      await expect(stamp).toHaveText("Ausverkauft");
      await expect(cola).toBeDisabled();
      await expect(cola).toHaveAccessibleName(/Cola.*ausverkauft/);
      const label = stamp.locator(".tally-stamp__label");
      if (reduced) {
        // Ohne Bewegung: keine Animation, der Stempel steht sofort schräg und in voller Größe da.
        expect(await label.evaluate((element) => window.getComputedStyle(element).animationName)).toBe("none");
      } else {
        expect(await label.evaluate((element) => window.getComputedStyle(element).animationName)).toBe("tally-stamp");
        await page.waitForTimeout(700);
      }
      const { angle, scale } = await turnAndScale(label);
      expect(angle).toBe(-12);
      expect(scale).toBeCloseTo(1, 2);
      // Der Stempel liegt quer über der Kachel, in ihr - nichts ragt heraus.
      const tileBox = await cola.boundingBox();
      const stampBox = await label.boundingBox();
      expect(stampBox.x).toBeGreaterThanOrEqual(tileBox.x);
      expect(stampBox.x + stampBox.width).toBeLessThanOrEqual(tileBox.x + tileBox.width + 1);
      // Die Kacheln einer Reihe bleiben gleich hoch - mit Hinweis, mit Stempel, ohne beides.
      const heights = await terminal.locator("[data-testid^='tally-terminal-drink-d-']").evaluateAll((items) => items.map((item) => Math.round(item.getBoundingClientRect().height)));
      expect(new Set(heights.slice(0, 4)).size).toBe(1);
      await cola.click({ force: true });
      expect(posted).toHaveLength(0);
      await noSideScroll(page);
      if (!reduced) {
        await picturesLoaded(terminal);
        await page.mouse.move(0, 0);
        await shot(page, "terminal-bestand-1280");
      }
    });
  }
});

test.describe("Bestand am Handy (390 px)", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
  });

  test("„Nur noch 3“ und der Stempel „Ausverkauft“; ein abgelehnter Tipp holt den Stand neu", async ({ page }) => {
    let drinks = STOCK_DRINKS.map((drink) => (drink.id === "d-bier" ? { ...drink, stock_left: 1 } : drink));
    const posted = [];
    await consent(page);
    await page.route("**/api/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (path === "/api/events/silvesterparty") return route.fulfill(json({ ...EVENT, own_registration: OWN, tally: { ...ownTally([]), drinks } }));
      if (path === "/api/events/e-silvester/tally/marks" && request.method() === "POST") {
        posted.push(request.postDataJSON());
        // Jemand am Terminal war schneller: das letzte Bier ist weg.
        drinks = drinks.map((drink) => (drink.id === "d-bier" ? { ...drink, sold_out: true, stock_left: 0 } : drink));
        return route.fulfill(json({ detail: "Bier 0,5 ist ausverkauft." }, 409));
      }
      if (path === "/api/events/e-silvester/tally") return route.fulfill(json({ ...ownTally([]), drinks }));
      if (path === "/api/events/silvesterparty/friends") return route.fulfill(json({ sharing: true, hint: false, friends: [] }));
      if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
      if (path === "/api/auth/me") return route.fulfill(json(USER));
      return drinkPicture(route, path) || route.abort();
    });
    await page.goto("/events/silvesterparty");
    const tally = page.getByTestId("event-tally");
    await expect(tally.getByTestId("event-tally-drink-left-d-bier")).toHaveText("Nur noch 1");
    await expect(tally.getByTestId("event-tally-drink-stamp-d-cola")).toHaveText("Ausverkauft");
    await expect(tally.getByTestId("event-tally-drink-d-cola")).toBeDisabled();
    await tally.getByTestId("event-tally-drink-d-bier").click();
    await expect.poll(() => posted.length).toBe(1);
    await expect(tally.getByTestId("event-tally-message")).toHaveText("Bier 0,5 ist ausverkauft.");
    await expect(tally.getByTestId("event-tally-drink-stamp-d-bier")).toHaveText("Ausverkauft");
    await expect(tally.getByTestId("event-tally-drink-d-bier")).toBeDisabled();
    await noSideScroll(page);
    // Die Getränke oben im Fenster, unter der Kopfleiste - das Foto zeigt sie ganz.
    await tally.locator("ul[aria-label='Getränke']").evaluate((element) => { element.scrollIntoView({ block: "start" }); window.scrollBy(0, -96); });
    await picturesLoaded(tally);
    await page.waitForTimeout(600);
    await shot(page, "handy-bestand-390");
  });
});

test.describe("Bestand in der Verwaltung (1440 px)", () => {
  test.beforeEach(async ({ page, isMobile }) => {
    test.skip(Boolean(isMobile), "die Verwaltung prüft der PC");
    await page.setViewportSize({ width: 1440, height: 1000 });
  });

  test("Lager wählen, Stand je Getränk genau, offene und fehlgeschlagene Buchungen erneut senden", async ({ page }) => {
    const calls = [];
    let failed = 1;
    const fromDolibarr = { image_source: "dolibarr", image_file: "", image_taken_at: "2026-12-30T10:00:00Z", image_issue: null, image_issue_text: "", image_note_text: "" };
    const drinks = () => [
      { ...DRINKS[0], active: true, source: "dolibarr", product_id: 31, product_ref: "BIER", price_taken_at: "2026-12-30T10:00:00Z", marks: 14, ...fromDolibarr,
        stock: { qty: 20, available: 18, pending: 2, failed: 0, read_at: "2026-12-31T21:29:00Z" } },
      { ...DRINKS[2], active: true, source: "dolibarr", product_id: 35, product_ref: "COLA", price_taken_at: "2026-12-30T10:00:00Z", marks: 24, ...fromDolibarr,
        stock: { qty: 0, available: -1, pending: 0, failed, read_at: "2026-12-31T21:29:00Z" } },
      { ...DRINKS[3], active: true, source: "manual", product_id: null, product_ref: "", price_taken_at: "2026-12-31T15:00:00Z", marks: 3, image_issue: null },
    ];
    const moves = () => [
      { id: "s1", drink_name: "Bier 0,5", direction: "out", direction_label: "Abbuchen −1", state: "pending", state_label: "wartet", attempts: 1,
        error_text: "Dolibarr ist gerade nicht erreichbar (Der Server antwortet nicht rechtzeitig) – die Buchung wird nachgeholt.", created_at: "2026-12-31T21:28:00Z" },
      { id: "s2", drink_name: "Bier 0,5", direction: "out", direction_label: "Abbuchen −1", state: "pending", state_label: "wartet", attempts: 0, error_text: "", created_at: "2026-12-31T21:29:00Z" },
      ...(failed ? [{ id: "s3", drink_name: "Cola", direction: "out", direction_label: "Abbuchen −1", state: "failed", state_label: "fehlgeschlagen", attempts: 1,
        error_text: "Dolibarr lehnt die Buchung ab – meist zu wenig Bestand im Lager. Ware in Dolibarr einbuchen, dann „Erneut senden“.", created_at: "2026-12-31T21:20:00Z" }] : []),
    ];
    const view = () => ({ enabled: true, status: "open", status_label: "Offen", closed_at: null, closed_by_name: "", can_manage: true, window: "open", window_text: "",
      event: { id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026" }, drinks: drinks(), guests: [], terminals: [],
      totals: { total_cents: 0, paid_cents: 0, open_cents: 0, marks: 41, guests: 0, open_guests: 0 },
      stock: { active: true, warehouse_id: 7, warehouse_label: "Bar", reason: null, reason_text: "", read_at: "2026-12-31T21:29:00Z", low_stock: 5,
        pending: 2, failed, moves: moves() } });
    await consent(page);
    await page.route("**/api/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (path === "/api/auth/me") return route.fulfill(json(ADMIN));
      if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
      if (path === "/api/events/meta") return route.fulfill(json({ types: [{ k: "general", l: "Allgemein" }], statuses: [{ k: "registration_open", l: "Anmeldung offen" }],
        visibilities: [{ k: "public", l: "Öffentlich", short: "Alle" }] }));
      if (path === "/api/admin/events/e-silvester") return route.fulfill(json({ ...EVENT, active_registration_count: 12, place_plans: [], place_plan: null, place_plan_history: [] }));
      if (path === "/api/admin/events/e-silvester/polls") return route.fulfill(json([]));
      if (path === "/api/admin/events/e-silvester/tally" && request.method() === "GET") return route.fulfill(json(view()));
      if (path === "/api/admin/events/e-silvester/tally/products") return route.fulfill(json({ available: true, source: "category", category_label: "Getränke", complete: true, limit: 1000, products: [] }));
      if (path === "/api/admin/events/e-silvester/tally/warehouses") {
        return route.fulfill(json({ available: true, warehouses: [{ id: 7, label: "Bar", place: "Vereinsheim" }, { id: 9, label: "Keller", place: "Vereinsheim" }] }));
      }
      if (path.startsWith("/api/admin/events/e-silvester/tally/stock/") || path === "/api/admin/events/e-silvester/tally/warehouse") {
        calls.push(`${request.method()} ${path}`);
        if (path.endsWith("/resend")) failed = 0;
        return route.fulfill(json(view()));
      }
      if (path === "/api/events/e-silvester/program") return route.fulfill(json({ event: { id: "e-silvester" }, tournaments: [], fastlaps: [], candidates: { tournaments: [], fastlaps: [] }, defaults: {}, sponsors: { items: [], own_choice: false } }));
      if (path.startsWith("/api/feedback/")) return route.fulfill(json({ count: 0, items: [] }));
      if (path.startsWith("/api/access-links")) return route.fulfill(json([]));
      if (path === "/api/partners") return route.fulfill(json([]));
      return drinkPicture(route, path) || route.abort();
    });
    await page.goto("/admin/events/e-silvester");
    const section = page.getByTestId("tally-admin-stock");
    await expect(section.getByTestId("tally-admin-stock-state")).toContainText("Lager „Bar“");
    await expect(section.getByTestId("tally-admin-stock-drink-d-bier")).toContainText("verfügbar 18 · 20 in Dolibarr · 2 offen");
    await expect(section.getByTestId("tally-admin-stock-drink-d-cola")).toContainText("verfügbar −1 · 0 in Dolibarr · 1 fehlgeschlagen");
    await expect(section.getByTestId("tally-admin-stock-drink-d-gluehwein")).toHaveCount(0);
    await expect(section.getByTestId("tally-admin-stock-moves")).toContainText("zu wenig Bestand");
    await section.getByTestId("tally-admin-stock-pick").click();
    await expect(section.getByTestId("tally-admin-warehouse").locator("option")).toHaveText(["– ohne Bestand –", "Bar · Vereinsheim", "Keller · Vereinsheim"]);
    await noSideScroll(page);
    await section.evaluate((element) => element.scrollIntoView({ block: "start" }));
    await picturesLoaded(section);
    await page.mouse.move(0, 0);
    await shot(section, "verwaltung-bestand-1440");
    await section.getByTestId("tally-admin-stock-resend").click();
    await expect.poll(() => calls).toContain("POST /api/admin/events/e-silvester/tally/stock/resend");
    await expect(section.getByTestId("tally-admin-stock-resend")).toHaveCount(0);
    await section.getByTestId("tally-admin-warehouse").selectOption("9");
    await expect.poll(() => calls).toContain("PUT /api/admin/events/e-silvester/tally/warehouse");
  });
});

const { test, expect } = require("@playwright/test");

// Eine linke Kante für alle Seiten (#1309): Der Inhalt beginnt an derselben Kante wie das Logo - bei 768, 1440 und
// 2560 px höchstens 1 px daneben. Abschnitte (`tls-section`) liegen 72 px am PC und 48 px am Handy auseinander.
// Mit SHOT_DIR=… legt der Test je Seite und Breite ein Bild ab (Vorher/Nachher für den PR). Alle Daten sind erfunden.

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
const SHOTS = process.env.SHOT_DIR || "";
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const ABOUT = {
  texts: {
    hero_eyebrow: "Über uns", hero_title: "", hero_text: "Ein eingetragener eSports-Verein: wir spielen gemeinsam, organisieren Turniere und treffen uns auch offline.",
    values_title: "Mehr als nur Zocken", values_text: "Gemeinschaft, Spaß und Zusammenhalt.",
    values: [
      { title: "Fairplay", text: "Wir gratulieren auch, wenn wir verlieren." },
      { title: "Rudel-Mentalität", text: "Niemand wird zurückgelassen." },
      { title: "Ambition", text: "Spaß zuerst – aber wir wollen besser werden." },
    ],
    goals: ["**Eine Heimat schaffen** für eSports-Begeisterte."],
    timeline: [{ year: "2023", title: "Gründung in Musterdorf", text: "Sieben Leute, ein Discord, eine Idee." }],
    games_title: "Vom Casual bis zum Cup", games_text: "Wir spielen, worin wir auch antreten.",
    offline_title: "Gaming endet nicht am Bildschirm", offline_text: "Grillabende und LAN-Partys.", offline_items: ["Grillabende"],
    cta_title: "Du willst Teil des Rudels werden?", cta_text: "Registriere dich und lerne uns kennen.",
  },
  organization: { name: "Beispielverein", founded_year: 2023, nonprofit: true, source: "manual" },
  numbers: { members: 42, tournaments_completed: 14 }, numbers_shown: ["members", "tournaments_completed"],
  games: [], offline_events: [],
};

const BOARD = [
  { id: "p-obmann", slug: "obmann", display_title: "Obmann", neutral_title: "Obmann/Obfrau", is_active: true, order_index: 1,
    user: { id: "cp-leo", display_name: "Leo Beispiel", gamertag: "LeoLöwe", avatar_url: "", photo_url: "", profile_url: "/members/leoloewe" } },
  { id: "p-jugend", slug: "jugendreferent", display_title: "Jugendreferent", neutral_title: "Jugendreferent:in", is_active: true, order_index: 10,
    user: null, vacant: true, vacancy_text: "Zwei Stunden im Monat – du planst Turniere für Jugendliche." },
];

const FEES = { available: true, stale: false, as_of: "2026-10-07T08:00:00Z", purpose: "", fees: [
  { id: 2, label: "Ordentliches Mitglied", description: "Mit Stimmrecht", amount: 60, currency: "EUR", period_label: "je Jahr", subscription_required: true, admission_fee: 0 },
] };

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 864e5 }));
  });
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path.startsWith("/static/uploads/")) return route.fulfill({ status: 200, contentType: "image/png", body: PNG });
    if (path === "/auth/me") return route.fulfill(json({ detail: "Nicht angemeldet" }, 401));
    if (path === "/settings/public") return route.fulfill(json({ club_name: "Beispielverein" }));
    if (path === "/seasonal/active") return route.fulfill(json({ enabled: false, preview: false, weather: null, seasons: [] }));
    if (path === "/home/state") return route.fulfill(json({}));
    if (path === "/home/about") return route.fulfill(json(ABOUT));
    if (path === "/board") return route.fulfill(json(BOARD));
    if (path === "/board/statutes") return route.fulfill(json({ available: false }));
    if (path === "/membership/fees") return route.fulfill(json(FEES));
    if (path === "/membership/join-page") return route.fulfill(json({ benefits: [], fee_purpose: "" }));
    return route.fulfill(json([]));
  });
}

// Seite, das erste Stück Inhalt, an dem die Kante gemessen wird.
const PAGES = [
  { name: "startseite", path: "/", first: "[data-testid='hero-title']" },
  { name: "ueber-uns", path: "/about", first: "[data-testid='about-title']" },
  { name: "werte", path: "/about#werte", first: "[data-testid='about-values'] h2" },
  { name: "vorstand", path: "/board", first: "#main-content h1" },
  { name: "mitglied-werden", path: "/membership/join", first: "#main-content h1" },
  // Textseiten (Teil 2): reiner Text in `tls-read` (720 px, links), Seiten mit Raster, Bild oder Formular links mit eigener Breite.
  { name: "faq", path: "/faq", first: "#main-content h1" },
  { name: "hilfe", path: "/faq/turniere", first: "#main-content h1" },
  { name: "kontakt", path: "/contact", first: "#main-content h1" },
  { name: "datenschutz", path: "/privacy", first: "#main-content h1", read: true },
  { name: "impressum", path: "/imprint", first: "#main-content h1", read: true },
  { name: "nutzungsbedingungen", path: "/terms", first: "#main-content h1", read: true },
  { name: "neu", path: "/neu", first: "#main-content h1", read: true },
  // Verein und eSports (Teil 3): Partner und Liga-Übersicht (der Antrag braucht eine Anmeldung).
  { name: "partner", path: "/partners", first: "#main-content h1" },
  { name: "liga", path: "/liga", first: "#main-content h1" },
];

async function logoLeft(page) {
  const brand = page.getByTestId("site-header-brand");
  await expect(brand).toBeVisible();
  return (await brand.boundingBox()).x;
}

for (const width of [768, 1440, 2560]) {
  test.describe(`Linke Kante bei ${width} px`, () => {
    test.use({ viewport: { width, height: 1000 } });

    for (const entry of PAGES) {
      test(`${entry.name}: Inhalt beginnt an der Kante des Logos (${width})`, async ({ page }) => {
        await mockServer(page);
        await page.goto(entry.path);
        const first = page.locator(entry.first).first();
        await expect(first).toBeVisible();
        const [logo, content] = [await logoLeft(page), (await first.boundingBox()).x];
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/${entry.name}-${width}.png`, fullPage: true });
        expect(Math.abs(content - logo), `Logo bei ${logo} px, Inhalt bei ${content} px`).toBeLessThanOrEqual(1);
        if (entry.read) {
          const read = await page.locator("#main-content .tls-read").first().boundingBox();
          expect(Math.abs(read.x - logo)).toBeLessThanOrEqual(1);
          expect(read.width).toBeLessThanOrEqual(720.5);
        }
      });
    }
  });
}

for (const [width, gap] of [[390, 48], [1440, 72]]) {
  test(`Abschnitte ${gap} px auseinander (${width})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await mockServer(page);
    await page.goto("/about");
    await expect(page.getByTestId("about-values")).toBeVisible();
    const paddings = await page.locator(".tls-section").evaluateAll((sections) => sections.map((section) => {
      const style = getComputedStyle(section);
      return [parseFloat(style.paddingTop), parseFloat(style.paddingBottom)];
    }));
    expect(paddings.length).toBeGreaterThanOrEqual(4);
    for (const pair of paddings) expect(pair).toEqual([gap, gap]);
  });
}

// Vorstand: das erste Porträt steht an der Kante, nicht mittig in einer breiten Spalte (gefunden im Bildvergleich, #1309).
for (const width of [768, 1440, 2560]) {
  test(`Vorstand: erstes Porträt an der Kante des Logos (${width})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 });
    await mockServer(page);
    await page.goto("/board");
    const first = page.getByTestId("board-core").locator(".tls-reveal-item").first();
    await expect(first).toBeVisible();
    const [logo, portrait] = [await logoLeft(page), (await first.boundingBox()).x];
    expect(Math.abs(portrait - logo), `Logo bei ${logo} px, Porträt bei ${portrait} px`).toBeLessThanOrEqual(1);
  });
}

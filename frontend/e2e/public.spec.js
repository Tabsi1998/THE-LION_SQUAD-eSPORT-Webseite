const { test, expect } = require("@playwright/test");
const RING = require("../src/lib/loewenRangRing.json");

async function acceptCookies(page) {
  const button = page.getByRole("button", { name: /alle erlauben/i });
  if (await button.count()) await button.click();
}

async function mockPublicChrome(page) {
  await page.route("**/api/settings/public", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ club_name: "THE LION SQUAD", tagline: "eSports" }) });
  });
  await page.route("**/api/sponsors**", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify([]) });
  });
}

async function expectNoPageXOverflow(page) {
  await page.waitForTimeout(250);
  const overflow = await page.evaluate(() => {
    const root = document.documentElement;
    const body = document.body;
    const viewport = root.clientWidth;
    return Math.max(root.scrollWidth, body.scrollWidth) - viewport;
  });
  expect(overflow).toBeLessThanOrEqual(1);
}

async function dispatchDoubleSubmit(page, submitTestId) {
  await page.evaluate((testId) => {
    const submitter = document.querySelector(`[data-testid="${testId}"]`);
    const form = submitter?.closest("form");
    if (!form) throw new Error(`Form for ${testId} not found`);
    form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  }, submitTestId);
}

const canonicalPublicSettings = {
  club_name: "THE LION SQUAD - eSPORTS",
  tagline: "Verein",
  domain: "https://lionsquad.at",
  contact_email: "kontakt@lionsquad.at",
  privacy_contact_email: "datenschutz@lionsquad.at",
  legal_name: "THE LION SQUAD - eSPORTS",
  legal_form: "eingetragener Verein",
  zvr_number: "1234567890",
  street_address: "Vereinsstraße 1",
  postal_code: "6410",
  city: "Telfs",
  state: "Tirol",
  country: "Österreich",
  registered_seat: "Telfs",
  register_authority: "Bezirkshauptmannschaft Innsbruck",
  representative_name: "Vereinsvertretung",
  representative_role: "Obmann",
  content_responsible: "Vereinsvertretung",
  phone: "+43 123 456",
  hosting_provider: "Eigenhosting",
  hosting_country: "Österreich/EU",
  legal_updated_at: "2026-08-12T10:00:00Z",
  legal_ready: true,
};

test("403, 404 and 500 views explain recovery and stay out of search indexes", async ({ page }) => {
  await mockPublicChrome(page);

  for (const entry of [
    { path: "/403", code: "403", title: "Nur für Mitglieder" },
    { path: "/audit-does-not-exist", code: "404", title: "Hier ist kein Rudel" },
    { path: "/500", code: "500", title: "Da ist uns ein Kabel rausgerutscht" },
  ]) {
    await page.goto(entry.path);
    await expect(page.getByTestId(`error-title-${entry.code}`)).toHaveText(entry.title);
    await expect(page.getByTestId("error-home-btn")).toHaveAttribute("href", "/");
    // Nur die Kachel der Fehlerseite - der Footer hat seit #403 ebenfalls einen Link „Turniere“.
    await expect(page.locator("#main-content").getByRole("link", { name: "Turniere" })).toHaveAttribute("href", "/tournaments");
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "noindex, nofollow");
    await expect(page).toHaveTitle(new RegExp(`^${entry.code} .+THE LION SQUAD - eSPORTS$`));
  }

  await page.goto("/403");
  await expect(page.getByTestId("error-login-btn")).toHaveAttribute("href", "/login");
  await page.goto("/500");
  await expect(page.getByTestId("error-retry-btn")).toBeVisible();
});

test("news keeps stale mentions as text without linking to unavailable profiles", async ({ page }) => {
  await mockPublicChrome(page);
  await page.route("**/api/news/stale-profile-mention", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({
      id: "news-1",
      slug: "stale-profile-mention",
      title: "Rennbericht",
      category: "Turniere",
      published: true,
      published_at: "2026-08-12T10:00:00Z",
      content: "[@PublicPlayer](/u/PublicPlayer) und [@FormerPlayer](/u/FormerPlayer)",
      mentioned_users: [{ id: "user-1", username: "PublicPlayer", display_name: "Public Player" }],
      content_embeds: [],
    }),
  }));

  await page.goto("/news/stale-profile-mention");
  const content = page.locator(".prose-cms");
  await expect(content).toContainText("@PublicPlayer und @FormerPlayer");
  await expect(content.locator('a[href="/u/PublicPlayer"]')).toHaveCount(1);
  await expect(content.locator('a[href="/u/FormerPlayer"]')).toHaveCount(0);
});

test("contact form validates fields, prevents duplicate submits and confirms success", async ({ page }) => {
  await mockPublicChrome(page);
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: "null" }));
  await page.route("**/api/contact/topics", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify([{ value: "general", label: "Allgemein" }]),
  }));
  let submissions = 0;
  await page.route("**/api/contact/submit", async (route) => {
    submissions += 1;
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, id: "contact-1" }) });
  });

  await page.goto("/contact");
  await acceptCookies(page);
  await page.getByTestId("contact-submit").click();
  await expect(page.locator("#contact-name-error")).toBeVisible();
  await expect(page.getByTestId("contact-name")).toBeFocused();
  expect(submissions).toBe(0);

  await page.getByTestId("contact-name").fill("Test Person");
  await page.getByTestId("contact-email-input").fill("person@example.com");
  await page.getByTestId("contact-subject").fill("Testanfrage");
  await page.getByTestId("contact-message").fill("Das ist eine echte Testnachricht.");
  await page.getByTestId("contact-privacy").check();
  await dispatchDoubleSubmit(page, "contact-submit");

  await expect(page.getByTestId("contact-success")).toBeVisible();
  expect(submissions).toBe(1);
});

test("membership application waits for auth, validates inline and submits only once", async ({ page }) => {
  await mockPublicChrome(page);
  const user = { id: "user-1", username: "testplayer", display_name: "Test Player", role: "player", user_type: "community_user" };
  let application = null;
  let submissions = 0;
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(user) }));
  await page.route("**/api/membership/apply/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify(application),
  }));
  await page.route("**/api/membership/apply", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    submissions += 1;
    await new Promise((resolve) => setTimeout(resolve, 250));
    application = { id: "application-1", status: "pending", created_at: "2026-08-12T10:00:00Z" };
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(application) });
  });

  await page.goto("/membership/apply");
  await acceptCookies(page);
  await expect(page.getByTestId("apply-form")).toBeVisible();
  await page.getByTestId("apply-submit").click();
  await expect(page.locator("#apply-motivation-error")).toBeVisible();
  await expect(page.getByTestId("apply-motivation")).toBeFocused();
  expect(submissions).toBe(0);

  await page.getByTestId("apply-motivation").fill("Ich möchte den Verein langfristig aktiv unterstützen.");
  // Mindestalter (#1698): ohne Geburtsdatum geht kein Antrag hinaus - der Satz sagt „ab 18“.
  await expect(page.locator("#apply-birth-error")).toContainText("ab 18 Jahren");
  await page.getByTestId("apply-birth").click();
  await page.getByTestId("apply-birth-year").selectOption("1995");
  await page.getByTestId("apply-birth-day-15").click();
  await page.getByTestId("apply-statutes").check();
  await page.getByTestId("apply-privacy").check();
  await dispatchDoubleSubmit(page, "apply-submit");

  await expect(page.getByTestId("apply-pending")).toBeVisible();
  expect(submissions).toBe(1);
});

test("login shows inline validation and blocks simultaneous requests", async ({ page }) => {
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: "null" }));
  let submissions = 0;
  await page.route("**/api/auth/login", async (route) => {
    submissions += 1;
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Ungültige Zugangsdaten" }) });
  });

  await page.goto("/login");
  await acceptCookies(page);
  await page.getByTestId("login-submit").click();
  await expect(page.locator("#login-email-error")).toBeVisible();
  expect(submissions).toBe(0);

  await page.getByTestId("login-email").fill("person@example.com");
  await page.getByTestId("login-password").fill("ungueltiges-passwort");
  await dispatchDoubleSubmit(page, "login-submit");

  await expect(page.locator("#login-error")).toContainText("Ungültige Zugangsdaten");
  await expect(page.getByTestId("login-submit")).toBeEnabled();
  expect(submissions).toBe(1);
});

test("logout keeps the visible session when server revocation fails", async ({ page, isMobile }) => {
  // Abmelden liegt seit #282 im Benutzermenü, am Handy im aufgeklappten Menü.
  const logoutButton = async () => {
    const id = isMobile ? "nav-logout-mobile" : "nav-logout";
    if (!(await page.getByTestId(id).isVisible())) await page.getByTestId(isMobile ? "nav-mobile-toggle" : "nav-user").click();
    return page.getByTestId(id);
  };
  await mockPublicChrome(page);
  const user = { id: "user-1", username: "testplayer", display_name: "Test Player", role: "player" };
  let loggedIn = true;
  let attempts = 0;
  await page.route("**/api/auth/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify(loggedIn ? user : null),
  }));
  await page.route("**/api/auth/logout", async (route) => {
    attempts += 1;
    if (attempts === 1) {
      await route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Logout derzeit nicht möglich" }) });
      return;
    }
    loggedIn = false;
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) });
  });

  await page.goto("/403");
  await acceptCookies(page);
  await (await logoutButton()).click();
  const errorToast = page.getByText("Logout derzeit nicht möglich");
  await expect(errorToast).toBeVisible();
  await expect(await logoutButton()).toBeVisible();

  // Der Toast liegt oben rechts über der Navigation. Für den zweiten Klick
  // fährt Playwright mit dem Zeiger dorthin, und Sonner hält das Ausblenden
  // an, solange der Zeiger darauf steht - der Klick käme nie an. Also den
  // Zeiger wegstellen und den Toast von selbst verschwinden lassen.
  await page.mouse.move(0, 0);
  await expect(errorToast).toBeHidden({ timeout: 15_000 });

  await (await logoutButton()).click();
  await expect(page.getByTestId("nav-user")).toHaveCount(0);
  await expect(page.getByTestId("nav-login")).toHaveCount(1);
  expect(attempts).toBe(2);
});

test("registration validates consent and exposes a single API failure", async ({ page }) => {
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: "null" }));
  let submissions = 0;
  await page.route("**/api/auth/register", async (route) => {
    submissions += 1;
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ detail: "Benutzername bereits vergeben" }) });
  });

  await page.goto("/register");
  await acceptCookies(page);
  await page.getByTestId("register-submit").click();
  await expect(page.locator("#register-username-error")).toBeVisible();
  await expect(page.getByTestId("register-username")).toBeFocused();
  expect(submissions).toBe(0);

  await page.getByTestId("register-username").fill("newplayer");
  await page.getByTestId("register-email").fill("newplayer@example.com");
  await page.getByTestId("register-password").fill("sicheres-passwort");
  await page.getByTestId("register-accept").check();
  await page.getByTestId("register-accept-terms").check();
  await dispatchDoubleSubmit(page, "register-submit");

  // #1326: Die Antwort gehört zum Benutzernamen - sie steht orange am Feld, nicht oben.
  await expect(page.locator("#register-username-error")).toContainText("Dieser Benutzername ist schon vergeben.");
  await expect(page.getByTestId("register-username")).toBeFocused();
  await expect(page.locator("#register-error")).toHaveCount(0);
  await expect(page.getByTestId("register-submit")).toBeEnabled();
  expect(submissions).toBe(1);
});

test("password recovery prevents duplicate mail requests and shows a stable success state", async ({ page }) => {
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: "null" }));
  let submissions = 0;
  await page.route("**/api/auth/forgot-password", async (route) => {
    submissions += 1;
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) });
  });

  await page.goto("/forgot-password");
  await acceptCookies(page);
  await page.getByTestId("forgot-submit").click();
  await expect(page.locator("#forgot-email-error")).toBeVisible();
  expect(submissions).toBe(0);

  await page.getByTestId("forgot-email").fill("person@example.com");
  await dispatchDoubleSubmit(page, "forgot-submit");

  await expect(page.locator("#forgot-success")).toBeVisible();
  expect(submissions).toBe(1);
});

test("password reset validates confirmation and keeps an API error visible", async ({ page }) => {
  await page.route("**/api/auth/me", (route) => route.fulfill({ contentType: "application/json", body: "null" }));
  let submissions = 0;
  await page.route("**/api/auth/reset-password", async (route) => {
    submissions += 1;
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.fulfill({ status: 400, contentType: "application/json", body: JSON.stringify({ detail: "Token abgelaufen" }) });
  });

  await page.goto("/reset-password?token=expired-token");
  await acceptCookies(page);
  await page.getByTestId("reset-submit").click();
  await expect(page.locator("#reset-password-error")).toBeVisible();
  await expect(page.getByTestId("reset-password")).toBeFocused();
  expect(submissions).toBe(0);

  await page.getByTestId("reset-password").fill("neues-passwort");
  await page.getByTestId("reset-password-confirm").fill("neues-passwort");
  await dispatchDoubleSubmit(page, "reset-submit");

  await expect(page.locator("#reset-submit-error")).toContainText("Token abgelaufen");
  await expect(page.getByTestId("reset-submit")).toBeEnabled();
  expect(submissions).toBe(1);
});

// Rechtstexte kommen seit #545 fertig als Abschnitte vom Backend - aus denselben öffentlichen Daten.
// Der Test stellt sie so nach, wie das Backend sie aus `canonicalPublicSettings` bauen würde.
function legalPageFixture(pageKey, settings) {
  const mail = (email) => (email ? `[${email}](mailto:${email})` : "");
  const contact = settings.contact_email;
  const privacy = settings.privacy_contact_email || contact;
  const ready = settings.legal_ready !== false;
  if (pageKey === "imprint") {
    return {
      page: "imprint", title: "Impressum", intro: "Anbieterkennzeichnung, Offenlegung und Kontaktinformationen des Vereins.", updated_at: settings.legal_updated_at || null, legal_ready: ready,
      sections: [
        { id: "operator", title: "Medieninhaber und Betreiber", blocks: [{ type: "info", rows: [["Verein", settings.legal_name || settings.club_name || "THE LION SQUAD"], ...(contact ? [["E-Mail", mail(contact)]] : [])] }] },
        ...(privacy ? [{ id: "privacy-contact", title: "Datenschutzkontakt", blocks: [{ type: "p", text: `Datenschutzanfragen können an ${mail(privacy)} gerichtet werden.` }] }] : []),
      ],
    };
  }
  return {
    page: pageKey, title: pageKey === "privacy" ? "Datenschutzerklärung" : "Nutzungsbedingungen", intro: "Informationen zur Verarbeitung personenbezogener Daten auf dieser Vereinsplattform.", updated_at: settings.legal_updated_at || null, legal_ready: ready,
    sections: [
      { id: "controller", title: "Verantwortlicher", blocks: [{ type: "info", rows: [["Verantwortlicher", settings.legal_name || settings.club_name || "THE LION SQUAD"], ...(contact ? [["Kontakt", mail(contact)]] : []), ...(privacy ? [["Datenschutz", mail(privacy)]] : [])] }] },
      { id: "rights", title: "Betroffenenrechte", blocks: [{ type: "p", text: privacy ? `Zur Ausübung nutze bitte ${mail(privacy)}.` : "Zur Ausübung nutze bitte [das Kontaktformular](/contact)." }] },
    ],
  };
}

async function mockLegalPages(page, settings) {
  await page.route("**/api/settings/public/legal/*", (route) => {
    const pageKey = new URL(route.request().url()).pathname.split("/").pop();
    return route.fulfill({ contentType: "application/json", body: JSON.stringify(legalPageFixture(pageKey, settings)) });
  });
}

test("contact and legal pages share one configured public data source", async ({ page }) => {
  await page.route("**/api/settings/public**", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify(canonicalPublicSettings),
  }));
  await mockLegalPages(page, canonicalPublicSettings);
  await page.route("**/api/contact/topics", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify([{ value: "general", label: "Allgemein" }]),
  }));

  await page.goto("/contact");
  await expect(page.getByTestId("contact-email-link")).toHaveAttribute("href", "mailto:kontakt@lionsquad.at");

  await page.goto("/imprint");
  await expect(page.getByRole("heading", { name: "Impressum" })).toBeVisible();
  // Im Seiteninhalt - der Footer zeigt die Kontaktadresse seit #403 ebenfalls.
  await expect(page.locator('#main-content a[href="mailto:kontakt@lionsquad.at"]')).toBeVisible();
  await expect(page.locator('a[href="mailto:datenschutz@lionsquad.at"]')).toBeVisible();
  await expect(page.getByText("Stand: 12.08.2026")).toBeVisible();

  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "Datenschutzerklärung" })).toBeVisible();
  // Im Seiteninhalt - der Footer zeigt die Kontaktadresse seit #403 ebenfalls.
  await expect(page.locator('#main-content a[href="mailto:kontakt@lionsquad.at"]')).toBeVisible();
  await expect(page.locator('a[href="mailto:datenschutz@lionsquad.at"]').first()).toBeVisible();
  await expect(page.locator("body")).not.toContainText(/noch im adminbereich zu hinterlegen|image:\s*null|example\.(com|test)/i);
});

test("missing public settings never create a fake email or internal placeholder", async ({ page }) => {
  await page.route("**/api/settings/public**", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ club_name: "THE LION SQUAD", legal_ready: false }),
  }));
  await mockLegalPages(page, { club_name: "THE LION SQUAD", legal_ready: false });
  await page.route("**/api/contact/topics", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify([{ value: "general", label: "Allgemein" }]),
  }));

  await page.goto("/contact");
  await expect(page.getByTestId("contact-email-unavailable")).toBeVisible();
  await expect(page.locator('a[href^="mailto:"]')).toHaveCount(0);

  await page.goto("/imprint");
  await expect(page.getByTestId("legal-data-incomplete")).toBeVisible();
  await expect(page.locator("body")).not.toContainText(/office@|info@|noch im adminbereich zu hinterlegen|image:\s*null|example\.(com|test)/i);
});

// #1270: keine Verteilerseite mehr - /community öffnet als Gast die Teams, darüber die Reiterleiste ohne Chats.
test("public community opens the first tab", async ({ page }) => {
  await page.goto("/community");
  await acceptCookies(page);
  await expect(page).toHaveURL(/\/teams$/);
  const tabs = page.getByTestId("community-tabs");
  await expect(tabs.getByRole("link")).toHaveText(["Teams", "Spieler", "Jahreswertung", "Erfolge", "Server"]);
  await expect(page.getByTestId("community-tab-teams")).toHaveAttribute("aria-current", "page");
});

test("legacy SPA aliases converge on canonical routes", async ({ page }) => {
  for (const [legacy, canonical] of [
    ["/f1", "/fastlap"],
    ["/f1/example", "/fastlap/example"],
    ["/gallery", "/galerie"],
    ["/gallery/example", "/galerie/example"],
    ["/players/example", "/u/example"],
  ]) {
    await page.goto(legacy);
    await expect(page).toHaveURL(new RegExp(`${canonical.replaceAll("/", "\\/")}$`));
  }
});

test("verein and community navigation are separated", async ({ page, isMobile }) => {
  await page.goto("/");
  await acceptCookies(page);
  if (isMobile) {
    await page.getByTestId("nav-mobile-toggle").click();
    await page.getByTestId("mobile-nav-verein").click();
    await expect(page.getByTestId("mobile-nav-sub-vereinsmitglieder")).toBeVisible();
    await expect(page.getByTestId("mobile-nav-sub-mitglied-werden")).toBeVisible();
    await page.getByTestId("mobile-nav-community").click();
    await expect(page.getByTestId("mobile-nav-sub-community-spieler")).toBeVisible();
    await expect(page.getByTestId("mobile-nav-sub-teams")).toBeVisible();
    return;
  }
  await page.getByTestId("nav-verein").hover();
  await expect(page.getByTestId("nav-sub-vereinsmitglieder")).toBeVisible();
  await expect(page.getByTestId("nav-sub-mitglied-werden")).toBeVisible();
  await page.getByTestId("nav-community").hover();
  await expect(page.getByTestId("nav-sub-community-spieler")).toBeVisible();
  await expect(page.getByTestId("nav-sub-teams")).toBeVisible();
});

test("club members render gamertag-first cards", async ({ page }) => {
  await page.route("**/api/membership/profiles", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([
        {
          id: "member-1",
          slug: "tabsi98",
          display_name: "Fabian Tabelander",
          gamertag: "Tabsi98",
          real_name: "Fabian Tabelander",
          role_title: "Obmann",
          photo_url: "",
          games: ["F1 25", "Mario Kart"],
          platforms: ["PC", "PS5"],
          level: 27,
        },
      ]),
    });
  });

  await page.goto("/members");
  await acceptCookies(page);

  const card = page.getByTestId("member-card-tabsi98");
  await expect(card).toBeVisible();
  await expect(card.getByText("Tabsi98")).toBeVisible();
  await expect(card.getByText("Fabian Tabelander")).toBeVisible();
  await expect(card.getByText("Obmann")).toBeVisible();
});

// #1536: Mitglieder ohne Zustimmung zur Nennung stehen nach den Karten nur als Figuren mit Zahl da - ohne Namen und Bild.
test("club members without consent appear only as an anonymous count", async ({ page }) => {
  await page.route("**/api/membership/profiles", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify([
    { id: "member-1", slug: "tabsi98", display_name: "Fabian Tabelander", gamertag: "Tabsi98", role_title: "Obmann", photo_url: "", games: [], platforms: [] },
  ]) }));
  await page.route("**/api/membership/count", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ members: 4, listed: 1, anonymous: 3 }) }));

  await page.goto("/members");
  await acceptCookies(page);
  await expect(page.getByTestId("member-card-tabsi98")).toBeVisible();
  const anonymous = page.getByTestId("members-anonymous");
  await expect(anonymous).toHaveText("Dazu 3 weitere Mitglieder ohne Namen und Bild – sie haben der Nennung hier nicht zugestimmt.");
  await expect(anonymous.locator("a, img")).toHaveCount(0);
});

test("level frames: the drawn frame of the rank sits with its ring exactly on the photo (#1454)", async ({ page }) => {
  // Löwen-Rang: die Grafiken sind nicht genau mittig gezeichnet - der gemessene Ring (cx, cy, r) muss auf dem Foto liegen.
  await mockPublicChrome(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/api/users/public-list**", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ total: 2, items: [
      { id: "u9", username: "garlic", display_name: "Garlic Jr.", achievement_level: { level: 9 }, achievements_count: 12 },
      { id: "u32", username: "totor", display_name: "TotorRuns", achievement_level: { level: 32 }, achievements_count: 24 },
    ] }) });
  });
  await page.route("**/api/membership/public", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.route("**/api/achievements/crowns", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ crowns: {} }) }));

  await page.goto("/players");
  await acceptCookies(page);
  for (const [username, key] of [["garlic", "02"], ["totor", "07"]]) {
    const card = page.getByTestId(`player-card-${username}`);
    await expect(card).toBeVisible();
    await expect(card.locator(".tls-lvf")).toHaveAttribute("data-rank", String(Number(key)));
    const img = card.locator("img.tls-lvf-img");
    await expect(img).toHaveAttribute("src", new RegExp(`rang-${key}-320[.]webp`));
    const ring = RING[key];
    const photo = await card.locator(".tls-lvf-photo").boundingBox();
    const art = await img.boundingBox();
    // Feste Fläche (Liste 92 px) für jeden Rang; das Foto ist so groß, dass die ganze Grafik hineinpasst.
    const area = await card.locator(".tls-lvf").boundingBox();
    expect(Math.abs(area.width - 92) <= 1 && Math.abs(area.height - 92) <= 1, `${username}: Fläche 92 px`).toBe(true);
    const fit = Number(await card.locator(".tls-lvf").evaluate((el) => el.style.getPropertyValue("--lvf-fit")));
    expect(Math.abs(photo.width - 92 * fit), `${username}: Foto ${photo.width} px`).toBeLessThanOrEqual(1);
    expect(Math.abs(art.x + ring.cx * art.width - (photo.x + photo.width / 2)), `${username}: Ring waagrecht mittig`).toBeLessThanOrEqual(1);
    expect(Math.abs(art.y + ring.cy * art.height - (photo.y + photo.height / 2)), `${username}: Ring senkrecht mittig`).toBeLessThanOrEqual(1);
    expect(Math.abs(ring.r * art.width - photo.width / 2), `${username}: Ring so groß wie das Foto`).toBeLessThanOrEqual(1);
    // Die gezeichnete Grafik bleibt seitlich und unten in der Fläche, oben ragt sie höchstens 15 % hinaus.
    const [left, top, right, bottom] = ring.box;
    expect(art.y + top * art.height, `${username}: oben höchstens 15 % über der Fläche`).toBeGreaterThanOrEqual(area.y - 0.15 * area.height - 1);
    expect(art.x + right * art.width, `${username}: rechts in der Fläche`).toBeLessThanOrEqual(area.x + area.width + 1);
    expect(art.y + bottom * art.height, `${username}: unten in der Fläche`).toBeLessThanOrEqual(area.y + area.height + 1);
    expect(art.x + left * art.width, `${username}: links in der Fläche`).toBeGreaterThanOrEqual(area.x - 1);
    // Der Rahmen nimmt keine Klicks an - was darunter liegt, bleibt bedienbar.
    expect(await card.locator(".tls-lvf").evaluate((el) => getComputedStyle(el).pointerEvents)).toBe("none");
    await expect(card.locator(".tls-lvf")).toHaveAttribute("aria-label", new RegExp(`^Level ${username === "garlic" ? 9 : 32}, Rang `));
  }
});

test("profile head: the featured award in the banner stays clickable under the bigger frame (#1454)", async ({ page }) => {
  // Kopf und Rahmen ragen in den Banner. Die Auszeichnung dort muss trotzdem überall anklickbar bleiben.
  await mockPublicChrome(page);
  for (const level of [3, 42]) {
    await page.route("**/api/users/public/tabsi98", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
      id: "user-1", username: "tabsi98", display_name: "Tabsi98", bio: "", created_at: "2025-01-01T00:00:00Z", privacy_public_profile: true, stats: {},
      featured_award: { id: "aw1", kind: "trophy", rank_label: "1. Platz", tournament: { title: "Herbst-Cup", slug: "herbst-cup" } },
      achievement_level: { level, xp: 1000, next_level_xp: 2000, progress: 40, prestige: 0 }, tournaments: [], f1_bests: [], teams: [],
      references: { items: [], stats: { total: 0, tournaments: 0, fastlaps: 0, wins: 0, podiums: 0, season_points: 0 } } }) }));
    await page.route("**/api/streams/live", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
    await page.route("**/api/achievements/user/user-1", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ groups: [], awards: [] }) }));
    await page.route("**/api/achievements/crowns", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ crowns: {} }) }));
    await page.goto("/u/tabsi98");
    await acceptCookies(page);
    await expect(page.getByTestId("profile-avatar-frame")).toHaveAttribute("data-level", String(level));
    const award = await page.getByTestId("profile-featured-award").boundingBox();
    const points = [];
    for (const fx of [0.1, 0.5, 0.9]) for (const fy of [0.2, 0.5, 0.8]) points.push([award.x + fx * award.width, award.y + fy * award.height]);
    const covered = await page.evaluate((list) => list.filter(([x, y]) => !document.elementFromPoint(x, y)?.closest("[data-testid='profile-featured-award']")).length, points);
    expect(covered, `Level ${level}: Stellen der Auszeichnung, die etwas verdeckt`).toBe(0);
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await mockPublicChrome(page);
  }
});

test("rank signature: canvas only in the profile head, face stays free, none in lists or with reduced motion (#1455)", async ({ page }) => {
  await mockPublicChrome(page);
  const profileRoutes = async (level) => {
    await page.route("**/api/users/public/tabsi98", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
      id: "user-1", username: "tabsi98", display_name: "Tabsi98", bio: "", created_at: "2025-01-01T00:00:00Z", privacy_public_profile: true, stats: {},
      achievement_level: { level, xp: 1000, next_level_xp: 2000, progress: 40, prestige: 0 }, tournaments: [], f1_bests: [], teams: [],
      references: { items: [], stats: { total: 0, tournaments: 0, fastlaps: 0, wins: 0, podiums: 0, season_points: 0 } } }) }));
    await page.route("**/api/streams/live", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
    await page.route("**/api/achievements/user/user-1", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ groups: [], awards: [] }) }));
    await page.route("**/api/achievements/crowns", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ crowns: {} }) }));
  };
  await profileRoutes(59);
  await page.goto("/u/tabsi98");
  await acceptCookies(page);
  const frame = page.getByTestId("profile-avatar-frame");
  await expect(frame).toHaveAttribute("data-level", "59");
  const canvas = frame.getByTestId("loewen-signature");
  await expect(canvas).toBeVisible();
  await expect(canvas).toHaveAttribute("data-signature", "storm");
  expect(await canvas.evaluate((el) => getComputedStyle(el).pointerEvents)).toBe("none");
  await expect(frame.locator("canvas.tls-lvf-sig")).toHaveCount(2);
  // Es wird wirklich gezeichnet - aber nie über dem Foto.
  const photo = await frame.locator(".tls-lvf-photo").boundingBox();
  await expect.poll(async () => canvas.evaluate((el, box) => {
    const ctx = el.getContext("2d");
    const { data } = ctx.getImageData(0, 0, el.width, el.height);
    let drawn = 0;
    for (let i = 3; i < data.length; i += 4) if (data[i] > 0) drawn++;
    const rect = el.getBoundingClientRect();
    const sx = el.width / rect.width;
    const sy = el.height / rect.height;
    const cx = (box.x + box.width / 2 - rect.left) * sx;
    const cy = (box.y + box.height / 2 - rect.top) * sy;
    const r = (box.width / 2) * 0.9 * sx;
    let onFace = 0;
    for (let y = -r; y <= r; y += 3) for (let x = -r; x <= r; x += 3) {
      if (x * x + y * y > r * r) continue;
      if (data[((Math.round(cy + y) * el.width + Math.round(cx + x)) * 4) + 3] > 0) onFace++;
    }
    return drawn > 50 && onFace === 0 ? "ok" : `drawn ${drawn}, onFace ${onFace}`;
  }, photo), { timeout: 5000 }).toBe("ok");

  // Erstes Level im Rang: nur Glanz, kein Canvas.
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await mockPublicChrome(page);
  await profileRoutes(55);
  await page.goto("/u/tabsi98");
  await expect(page.getByTestId("profile-avatar-frame")).toHaveAttribute("data-level", "55");
  await expect(page.getByTestId("loewen-signature")).toHaveCount(0);

  // Listen (Spieler): Rahmen ohne Signatur.
  await page.route("**/api/users/public-list**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ total: 1, items: [
    { id: "u59", username: "kingly", display_name: "Kingly", achievement_level: { level: 59 }, achievements_count: 40 },
  ] }) }));
  await page.route("**/api/membership/public", (route) => route.fulfill({ contentType: "application/json", body: "[]" }));
  await page.goto("/players");
  await expect(page.getByTestId("player-card-kingly").locator(".tls-lvf")).toHaveAttribute("data-rank", "12");
  await expect(page.locator("canvas.tls-lvf-sig")).toHaveCount(0);

  // Bewegung reduzieren: auch im Profil kein Effekt.
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await mockPublicChrome(page);
  await profileRoutes(60);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/u/tabsi98");
  await expect(page.getByTestId("profile-avatar-frame")).toHaveAttribute("data-level", "60");
  await page.waitForTimeout(300);
  await expect(page.locator("canvas.tls-lvf-sig")).toHaveCount(0);
});

test("public profile social links render as icons without raw values", async ({ page }) => {
  await mockPublicChrome(page);
  await page.route("**/api/users/public/tabsi98", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        id: "user-1",
        username: "tabsi98",
        display_name: "Tabsi98",
        bio: "",
        created_at: "2025-01-01T00:00:00Z",
        privacy_public_profile: true,
        discord_name: "tabsi98#1234",
        twitch_handle: "https://www.twitch.tv/tabsi98",
        youtube_handle: "https://www.youtube.com/@tabsi98",
        instagram_handle: "tabsi98",
        tiktok_handle: "@tabsi98",
        x_handle: "tabsi98",
        website: "https://lionsquad.at",
        stats: {},
        achievement_level: { level: 4, points: 320, next_level_points: 500, progress: 64 },
        tournaments: [],
        f1_bests: [],
        teams: [],
        references: { items: [], stats: { total: 0, tournaments: 0, fastlaps: 0, wins: 0, podiums: 0, season_points: 0 } },
      }),
    });
  });
  await page.route("**/api/streams/live", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify([]) });
  });
  await page.route("**/api/achievements/user/user-1", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ groups: [], awards: [] }) });
  });

  await page.goto("/u/tabsi98");
  await acceptCookies(page);

  // Konten einmal sauber (#527): jede Plattform genau eine Zeile im Kasten, Namen statt roher Adressen.
  const socials = page.getByTestId("public-profile-socials");
  await expect(socials).toBeVisible();
  for (const key of ["discord", "twitch", "youtube", "instagram", "tiktok", "x", "website"]) {
    await expect(socials.getByTestId(`profile-account-${key}`)).toHaveCount(1);
  }
  await expect(socials).not.toContainText(/https?:\/\/|twitch\.tv\/|youtube\.com\/|instagram\.com\/|tiktok\.com\//i);
  await expect(page.getByTestId("profile-verified-chips")).toHaveCount(0);
});

test("public profile renders references from profile payload", async ({ page }) => {
  await mockPublicChrome(page);
  await page.route("**/api/users/public/tabsi98", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        id: "user-1",
        username: "tabsi98",
        display_name: "Tabsi98",
        bio: "",
        created_at: "2025-01-01T00:00:00Z",
        privacy_public_profile: true,
        stats: {},
        achievement_level: { level: 4, points: 320, next_level_points: 500, progress: 64 },
        tournaments: [],
        f1_bests: [],
        teams: [],
        references: {
          stats: { total: 2, tournaments: 1, fastlaps: 1, wins: 1, podiums: 2, season_points: 42 },
          items: [
            {
              id: "season:tournament:t1",
              kind: "tournament",
              title: "Winter Cup",
              subtitle: "Mario Kart",
              rank: 1,
              points: 30,
              status: "results_published",
              date: "2026-02-01T12:00:00Z",
              target_id: "winter-cup",
              participant_count: 16,
            },
            {
              id: "fastlap:c1:track1",
              kind: "fastlap",
              title: "F1 Hotlap",
              subtitle: "Spielberg",
              rank: 2,
              time_str: "1:22.123",
              date: "2026-01-15T12:00:00Z",
              target_id: "f1-hotlap",
              participant_count: 8,
            },
          ],
        },
      }),
    });
  });
  await page.route("**/api/streams/live", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify([]) });
  });
  await page.route("**/api/achievements/user/user-1", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ groups: [], awards: [] }) });
  });

  await page.goto("/u/tabsi98");
  await acceptCookies(page);

  await expect(page.getByTestId("profile-tab-references")).toContainText("Referenzen (2)");
  await page.getByTestId("profile-tab-references").click();
  await expect(page.getByTestId("public-profile-references")).toBeVisible();
  await expect(page.getByTestId("profile-reference-season:tournament:t1")).toContainText("Winter Cup");
  await expect(page.getByTestId("profile-reference-fastlap:c1:track1")).toContainText("1:22,123");
});

test("public pages do not create horizontal page scroll on mobile and tablet", async ({ page }) => {
  await mockPublicChrome(page);
  await page.route("**/api/events/meta", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        primary_types: ["public_event", "f1_event"],
        types: [
          { k: "public_event", l: "Public Event" },
          { k: "f1_event", l: "F1 Event" },
        ],
      }),
    });
  });
  await page.route("**/api/events?**", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([
        {
          id: "event-1",
          slug: "gamers-heaven-2026",
          name: "Gamers Heaven 2026",
          description: "Ein Event mit Turnieren, Fast-Lap Challenges und Community.",
          event_type: "public_event",
          status: "scheduled",
          public_phase: { state: "announced", label: "Angekündigt", target_at: "2026-06-20T10:00:00+02:00", countdown_kind: "starts" },
          start_date: "2026-06-20T10:00:00+02:00",
          location: "Telfs",
          banner_url: "",
        },
      ]),
    });
  });
  await page.route("**/api/home/state", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        has_live: false,
        live: { events: [], tournaments: [], challenges: [] },
        today: { events: [], tournaments: [], challenges: [] },
        soon: { events: [], tournaments: [], challenges: [] },
        upcoming: {
          events: [
            {
              id: "event-1",
              slug: "gamers-heaven-2026",
              name: "Gamers Heaven 2026",
              status: "scheduled",
              public_phase: { state: "announced", label: "Angekündigt", target_at: "2026-06-20T10:00:00+02:00", countdown_kind: "starts" },
              start_date: "2026-06-20T10:00:00+02:00",
            },
          ],
          tournaments: [],
          challenges: [
            {
              id: "f1-1",
              slug: "gamers-heaven-f1-25-fastest-lap-challenge-samstag",
              title: "Gamers Heaven • F1 25 • Fastest Lap Challenge | Samstag",
              status: "scheduled",
              public_phase: { state: "announced", label: "Angekündigt", target_at: "2026-06-20T10:00:00+02:00", countdown_kind: "starts" },
              start_date: "2026-06-20T10:00:00+02:00",
            },
          ],
        },
        news: [],
        featured_news: [],
      }),
    });
  });
  await page.route("**/api/twitch/live", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ streams: [] }) });
  });
  await page.route("**/api/seasons/current/standings", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify([]) });
  });
  await page.route("**/api/membership/profiles", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([
        {
          id: "member-1",
          slug: "tabsi98",
          display_name: "Fabian Tabelander",
          gamertag: "Tabsi98",
          real_name: "Fabian Tabelander",
          role_title: "Obmann",
          photo_url: "",
          games: ["F1 25", "Mario Kart"],
          platforms: ["PC", "PS5"],
          level: 27,
        },
      ]),
    });
  });

  for (const viewport of [{ width: 390, height: 844 }, { width: 768, height: 1024 }]) {
    await page.setViewportSize(viewport);
    for (const path of ["/", "/events", "/members"]) {
      await page.goto(path);
      await acceptCookies(page);
      await expectNoPageXOverflow(page);
    }
  }
});

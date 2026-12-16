const { execFileSync } = require("node:child_process");
const path = require("node:path");
const { test, expect, devices } = require("@playwright/test");
const { ENABLED, state, signIn, watch } = require("./abnahmeSession");

// Konto-Abnahme gegen den echten Server (docs/entwicklung/abnahme-lokal.md): registrieren, Adresse bestätigen,
// anmelden, abmelden - und „Mein Bereich“ als Mitglied und ohne Mitgliedschaft. Alles über die Oberfläche, am PC und
// am Handy (Touch). Die Bestätigungsmail wird nicht versendet; ihr Link kommt aus der Mail-Warteschlange des Stands
// (scripts/seed_abnahme.py --mail-link).

const ROOT = path.join(__dirname, "..", "..", "..");
const SHOTS = process.env.ABNAHME_SHOTS;
// Ohne defaultBrowserType: der darf nicht innerhalb eines describe stehen, und beide Geräte laufen im selben Browser.
const { defaultBrowserType: _desktop, ...DESKTOP } = devices["Desktop Chrome"];
const { defaultBrowserType: _phone, ...PHONE } = devices["Pixel 5"];

test.skip(!ENABLED, "Nur mit ABNAHME=1 gegen den lokalen Abnahme-Stand");
test.skip(ENABLED && !state?.accounts?.member, "Stand-Datei ohne Mitgliedskonto - scripts/seed_abnahme.py ausführen");

function mailLink(email) {
  const out = execFileSync(process.env.PYTHON || "python3", [path.join(ROOT, "scripts", "seed_abnahme.py"), "--mail-link", email], { encoding: "utf8" });
  return out.trim().split(/\r?\n/).pop();
}

// Der Stand läuft über HTTP. WebKit (iPhone, Safari) hält sich bei 127.0.0.1 an „upgrade-insecure-requests“ der
// Content-Security-Policy, lädt Skripte dann über HTTPS und zeigt eine leere Seite - darum fällt nur diese Zeile weg.
async function allowHttpInWebKit(page, browserName) {
  if (browserName !== "webkit") return;
  await page.route((url) => !url.pathname.startsWith("/api/"), async (route) => {
    if (route.request().resourceType() !== "document") return route.fallback();
    const response = await route.fetch();
    const headers = response.headers();
    const policy = headers["content-security-policy"] || "";
    headers["content-security-policy"] = policy.replace(/;\s*upgrade-insecure-requests/, "");
    return route.fulfill({ response, headers });
  });
}

// Bekannter Fehler (#2797): Die Messwert-Sendung (sendBeacon) kann keinen CSRF-Kopf setzen und bekommt angemeldet 403.
// Mit der Behebung fällt diese Ausnahme weg.
const knownVitals = (response) => response.status() === 403 && response.url().endsWith("/api/ops/vitals");

async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, `konto-${name}.png`) });
}

async function noSidewaysScroll(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
}

async function fillLogin(page, email, password) {
  await page.getByTestId("login-email").fill(email);
  await page.getByTestId("login-password").fill(password);
  await page.getByTestId("login-submit").click();
}

for (const [label, device] of [["pc", DESKTOP], ["handy", PHONE]]) {
  test.describe(label, () => {
    test.use(device);
    test.skip(({ browserName }) => label === "handy" && browserName === "firefox", "Firefox kann kein Handy nachstellen");
    test.beforeEach(({ page, browserName }) => allowHttpInWebKit(page, browserName));

    test("registrieren, bestätigen, anmelden, abmelden", async ({ page }) => {
      test.setTimeout(90_000);
      const id = `${Date.now().toString(36)}${label[0]}`;
      const email = `e2e-${id}@abnahme.lionsquad.at`;
      const password = `Abnahme-Neukonto-${id}`;
      // Erwartet: 403 bei der Anmeldung vor der Bestätigung. Und 503 auf die stille Passkey-Anfrage der Anmeldeseite:
      // an einer IP-Adresse wie 127.0.0.1 sind Passkeys am Server aus (services/passkeys.py).
      const problems = watch(page, {
        allow: (response) => knownVitals(response) || (response.status() === 403 && response.url().endsWith("/api/auth/login"))
          || (response.status() === 503 && response.url().endsWith("/api/auth/passkeys/login/options")),
        allowConsole: (text) => text.includes("status of 403") || text.includes("status of 503"),
      });
      await signIn(page, "anon");

      await page.goto("/register");
      await page.locator("#register-username").fill(`e2e_${id}`);
      await page.locator("#register-email").fill(email);
      await page.locator("#register-password").fill(password);
      await page.getByTestId("register-accept").check();
      await page.getByTestId("register-accept-terms").check();
      await noSidewaysScroll(page);
      await shot(page, `${label}-1-registrieren`);
      await page.getByTestId("register-submit").click();
      await expect(page).toHaveURL(/\/verify-email\?sent=1/);
      await shot(page, `${label}-2-mail-unterwegs`);

      await page.goto("/login");
      await fillLogin(page, email, password);
      await expect(page.getByTestId("login-verification-recovery")).toBeVisible();

      await page.goto(mailLink(email));
      await expect(page.getByTestId("verify-continue")).toBeVisible();
      await page.getByTestId("verify-continue").click();
      await fillLogin(page, email, password);
      // Das Passkey-Angebot kommt nur, wenn der Browser Passkeys kann.
      const later = page.getByTestId("passkey-offer-later");
      await expect(later.or(page.getByTestId("nav-user")).or(page.getByTestId("onboarding-tour")).first()).toBeVisible();
      if (await later.isVisible()) await later.click();
      await expect(page).not.toHaveURL(/\/login/);
      // Ein neues Konto bekommt den Rundgang (#2690) - schließen wie ein Mensch, mit Escape.
      const tour = page.getByTestId("onboarding-tour");
      await expect(tour).toBeVisible();
      await shot(page, `${label}-3-erste-anmeldung`);
      await page.keyboard.press("Escape");
      await expect(tour).toBeHidden();
      const me = await (await page.request.get("/api/auth/me")).json();
      expect(me.email).toBe(email);

      if (label === "handy") {
        await page.getByTestId("nav-mobile-toggle").tap();
        await page.getByTestId("nav-logout-mobile").tap();
      } else {
        await page.getByTestId("nav-user").click();
        await page.getByTestId("nav-logout").click();
      }
      await expect.poll(async () => (await (await page.request.get("/api/auth/me")).json())?.email ?? null).toBeNull();
      expect(problems).toEqual([]);
    });

    test("falsches Passwort meldet nicht an", async ({ page }) => {
      await signIn(page, "anon");
      await page.goto("/login");
      await fillLogin(page, state.accounts.guest.email, "ganz-sicher-falsch-123");
      await expect(page.locator("#login-error")).toContainText("Ungültige Zugangsdaten");
      await expect(page).toHaveURL(/\/login/);
    });

    test("Mein Bereich verlangt eine Anmeldung und führt danach dorthin", async ({ page }) => {
      await signIn(page, "anon");
      await page.goto("/einstellungen/mitgliedschaft");
      await expect(page).toHaveURL(/\/login\?next=/);
      await fillLogin(page, state.accounts.member.email, state.accounts.member.password);
      const later = page.getByTestId("passkey-offer-later");
      await expect(later.or(page.getByTestId("my-membership")).first()).toBeVisible();
      if (await later.isVisible()) await later.click();
      await expect(page).toHaveURL(/\/einstellungen\/mitgliedschaft/);
    });

    test("Mein Bereich als Mitglied", async ({ page }) => {
      const problems = watch(page, { allow: knownVitals, allowConsole: (text) => text.includes("status of 403") });
      await signIn(page, "member");
      await page.goto("/einstellungen/mitgliedschaft");
      await expect(page.getByTestId("membership-status")).toContainText("ABN-0001");
      await noSidewaysScroll(page);
      await shot(page, `${label}-4-mitgliedschaft`);
      await page.goto("/einstellungen/verein");
      await expect(page).toHaveURL(/\/einstellungen\/verein/);
      await expect(page.getByRole("heading", { level: 1, name: "Verein" })).toBeVisible();
      // Erst wenn der Inhalt da ist (kein Ladeplatzhalter mehr), zählt die Seite als geladen.
      const panel = page.getByTestId("mein-bereich-panel");
      await expect(panel).toBeVisible();
      await expect(panel.locator("[aria-busy='true']")).toHaveCount(0);
      await expect(panel).toContainText(/\S/);
      await noSidewaysScroll(page);
      await shot(page, `${label}-5-verein`);
      expect(problems).toEqual([]);
    });

    test("Mein Bereich ohne Mitgliedschaft bietet den Antrag an", async ({ page }) => {
      const problems = watch(page, { allow: knownVitals, allowConsole: (text) => text.includes("status of 403") });
      await signIn(page, "guest");
      await page.goto("/einstellungen/mitgliedschaft");
      await expect(page.getByTestId("membership-join-cta")).toBeVisible();
      await expect(page.getByTestId("membership-status")).toHaveCount(0);
      await shot(page, `${label}-6-ohne-mitgliedschaft`);
      expect(problems).toEqual([]);
    });
  });
}

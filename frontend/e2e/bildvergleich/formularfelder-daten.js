// Nachgestellte API für die Formular-Felder (#1326): Registrieren, Kontakt und Anmelden ohne Konto. Alles erfunden.
// Liegt im Ordner des Bildvergleichs, weil der Workflow nur diesen Ordner auf main kopiert; e2e/formularfelder.spec.js
// nimmt dieselben Daten. Die Uhr steht fest (kein Saison-Schmuck im Bild).

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const SETTINGS = { club_name: "THE LION SQUAD", tagline: "eSports", domain: "lionsquad.example", registration_enabled: true };
const TOPICS = [
  { value: "general", label: "Allgemeine Anfrage" },
  { value: "membership", label: "Mitgliedschaft" },
];
const NOW = new Date("2026-06-17T10:00:00Z");
const TOKEN = { token: "contact.1.a.sig", honeypot: "hp_fax", min_seconds: 0, max_age_seconds: 7200, turnstile: null };

async function mockApi(page) {
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({
      essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000,
    }));
  });
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");
    if (path === "/auth/me") return route.fulfill(json({ detail: "anonym" }, 401));
    if (path === "/settings/public") return route.fulfill(json(SETTINGS));
    if (path === "/contact/topics") return route.fulfill(json(TOPICS));
    if (path === "/spam-guard/token") return route.fulfill(json(TOKEN));
    return route.fulfill(json([]));
  });
}

module.exports = { NOW, mockApi };

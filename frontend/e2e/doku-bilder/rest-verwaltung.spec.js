const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder der Verwaltung (#2733): Dokumente, Adminmenü mit „Zuletzt“ und am Tablet, öffentliche Profile, Logo-Feld mit
// SVG, Grenze je Netz und die Vorschau der Sammel-Mail. Die API ist nachgestellt, alle Namen sind erfunden.

const ADMIN = {
  id: "admin-doku", email: "admin@example.test", username: "admin", display_name: "Admin", role: "superadmin",
  areas: ["tournaments", "leagues", "content", "club", "finance", "system", "moderation"],
  is_tournament_staff: true, mfa_enabled: true, auth_mfa_verified: true,
};

const DOCS = [
  { id: "d-1", title: "Statuten 2026", original_filename: "statuten-2026.pdf", category: "statutes", visibility: "public", file_size: 481_997,
    view_count: 1, download_count: 3, allow_download: true, pinned: true },
  { id: "d-2", title: "Protokoll Generalversammlung", original_filename: "protokoll-gv.pdf", category: "minutes", visibility: "members", file_size: 209_818,
    view_count: 12, download_count: 1, allow_download: false, pinned: false },
  { id: "d-3", title: "Kassabericht 2025", original_filename: "kassabericht-2025.pdf", category: "other", visibility: "internal", file_size: 97_997,
    view_count: 0, download_count: 0, allow_download: false, pinned: false },
];

const PROFILES = [
  { id: "p-1", display_name: "Paula Beispiel", gamertag: "Paula-B", slug: "paula-b", games: ["F1 25"], platforms: ["PC"], is_active: true },
  { id: "p-2", display_name: "Max Probe", gamertag: "Maxi", slug: "maxi", games: ["Rocket League"], platforms: ["PC"], is_active: true },
];

// Ein erfundenes Probe-Logo: Schild mit Krone, Schrift „PROBE“ weiß (verschwindet auf hellem Grund) und „LÖWEN“ in Farbe.
const PROBE_LOGO = `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="160" viewBox="0 0 320 160">
<path d="M40 20 L80 8 L120 20 L120 80 Q120 125 80 145 Q40 125 40 80 Z" fill="#23AAE1"/>
<path d="M54 32 L80 24 L106 32 L106 80 Q106 112 80 128 Q54 112 54 80 Z" fill="#0A0A0A"/>
<path d="M62 62 L68 44 L80 56 L92 44 L98 62 Z" fill="#FFD700"/><rect x="62" y="64" width="36" height="12" fill="#FFD700"/>
<circle cx="80" cy="100" r="6" fill="#23AAE1"/>
<text x="140" y="78" font-family="Arial, sans-serif" font-size="40" font-weight="700" fill="#FFFFFF">PROBE</text>
<text x="140" y="122" font-family="Arial, sans-serif" font-size="34" font-weight="700" fill="#23AAE1">LÖWEN</text>
</svg>`;

// Die Vorschau der Sammel-Mail, wie sie der Server baut: backend/services/mail_digest.py preview() mit den Beispielzeilen,
// gerendert über email_service.tpl_notification_digest (ohne Admin-Fassung und Sponsoren), Name „Paula“.
const DIGEST_ITEMS = [
  ["Turnier-Updates", [["https://lionsquad.example/tournaments/mario-kart-winter-cup", "Anmeldung bestätigt: Mario Kart Winter Cup", "Check-in ab 17:30 Uhr."],
    ["https://lionsquad.example/liga", "Liga 1: Neue Rundnachricht", "Spieltag 4 ist verschoben."]]],
  ["Gewinne &amp; Abholung", [["https://lionsquad.example/mein-bereich/rechnungen?tab=gewinne", "Dein Gewinn ist bereit", "Gutschein 50 € – abholbar bis 31.10.2026."]]],
  ["Nachrichten &amp; Erwähnungen", [["https://lionsquad.example/messages", "Neue Nachricht von Max", "Bist du am Samstag dabei?"]]],
].map(([label, rows]) => '<p style="margin:18px 0 6px;font-size:13px;font-weight:700;color:#111827;text-transform:uppercase;letter-spacing:.06em">'
  + `${label}</p><ul style="margin:0;padding-left:18px">${rows.map(([url, title, line]) => `<li style="margin:0 0 10px"><a href="${url}" `
  + `style="color:#186f94;font-weight:700;text-decoration:none">${title}</a><br><span style="color:#5b6573">${line}</span></li>`).join("")}</ul>`).join("");
const SETTINGS_URL = "https://lionsquad.example/mein-bereich/benachrichtigungen?bereich=mail";
const DIGEST_HTML = `<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:#f4f6f8;font-family:Arial,Helvetica,sans-serif;color:#17202a">
<div style="display:none;max-height:0;overflow:hidden;color:transparent">Automatische Nachricht von THE LION SQUAD - eSPORTS.</div>
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6f8;padding:32px 0">
<tr><td align="center">
  <table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid #d8dee6;border-radius:6px">
    <tr><td style="padding:28px 32px 16px;border-bottom:1px solid #edf0f3">
      <div style="font-size:13px;font-weight:700;color:#186f94">THE LION SQUAD - eSPORTS</div>
      <div style="margin-top:10px;font-size:24px;font-weight:700;color:#111827;line-height:1.25">Deine Sammel-Mail</div>
    </td></tr>
    <tr><td style="padding:26px 32px 30px;color:#273447;font-size:15px;line-height:1.65">
      <p>Hallo Paula,</p><p>seit deiner letzten Sammel-Mail ist das passiert:</p>${DIGEST_ITEMS}<p style="margin-top:22px;font-size:12px;color:#6b7280">Du bekommst diese Mails gesammelt, weil du es so eingestellt hast. Dringendes (etwa „Dein Spiel startet in 10 Minuten“) kommt weiter sofort. <a href="${SETTINGS_URL}">Rhythmus ändern</a>.</p><p style="font-size:12px;color:#6b7280"><a href="https://lionsquad.example/sammel-mail/einzeln?token=vorschau">Zurück auf Einzelmails</a> – jede Mail wieder sofort, mit einem Klick.</p>
      <p style="margin:24px 0 0"><a href="${SETTINGS_URL}" style="display:inline-block;padding:12px 18px;background:#23AAE1;color:#001018;font-weight:700;text-decoration:none;font-family:Arial,sans-serif;font-size:14px;border-radius:4px">Einstellungen öffnen</a></p>
    </td></tr>
    <tr><td style="padding:16px 32px;border-top:1px solid #edf0f3;color:#6b7280;font-size:12px;line-height:1.5">
      Diese automatische Nachricht wurde von THE LION SQUAD - eSPORTS versendet.
      Newsletter und optionale Hinweise kannst du jederzeit in deinem Profil unter Privatsphäre deaktivieren.
    </td></tr>
  </table>
</td></tr></table></body></html>`;

async function verwaltung(page, { recent = null } = {}) {
  const json = await grundServer(page, ADMIN);
  if (recent) {
    await page.addInitScript(([key, value]) => window.localStorage.setItem(key, JSON.stringify(value)), [`tls_admin_recent_v1:${ADMIN.id}`, recent]);
  }
  for (const name of ["users**", "membership/applications**", "admin/news**", "notifications**", "mobile/push/**"]) await page.route(`**/api/${name}`, json([]));
  await page.route("**/api/settings/public", json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
  await page.route("**/api/setup/status", json({ completed: true, health_score: 100, missing: [] }));
  await page.route("**/api/membership/meta", json({ statuses: [], types: [] }));
  await page.route("**/api/documents/admin", json(DOCS));
  await page.route("**/api/documents/meta", json({ categories: [], visibilities: [] }));
  await page.route("**/api/membership/profiles/admin/all", json(PROFILES));
  return json;
}

test.describe("Doku-Bilder: Verwaltung", () => {
  test.beforeEach(({ page: _page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
  });

  test("Dokumente: Liste mit Sichtbarkeit, Nutzung und Aktionen", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await verwaltung(page);
    await page.goto("/admin/documents");
    await expect(page.getByTestId("doc-row-d-1")).toContainText("Statuten 2026");
    await expect(page.getByTestId("doc-row-d-3").getByTestId("doc-visibility-badge")).toHaveText("Vorstand");
    await dokuBild(page, "docs/assets/verwaltung/dokumente-liste.png");
  });

  test("Tablet hochkant: Menü offen über den Dokumenten", async ({ page }) => {
    await page.setViewportSize({ width: 820, height: 1180 });
    await verwaltung(page);
    await page.goto("/admin/documents");
    await expect(page.getByTestId("doc-row-d-1")).toBeVisible();
    await page.getByTestId("admin-menu-open").click();
    await expect(page.locator("nav.admin-scroll [aria-current='page']")).toHaveText(/Dokumente/);
    await expect.poll(async () => { const box = await page.locator("aside").boundingBox(); return box.x; }).toBeGreaterThanOrEqual(0);
    await dokuBild(page, "docs/assets/verwaltung/tablet-menue-offen.png");
  });

  test("Mitglieder: Reiter Öffentliche Profile", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await verwaltung(page);
    await page.goto("/admin/members?tab=profiles");
    await expect(page.getByTestId("members-main-tab-profiles")).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("Paula-B", { exact: true })).toBeVisible();
    await expect(page.getByText("Maxi", { exact: true })).toBeVisible();
    await dokuBild(page, "docs/assets/verwaltung/oeffentliche-profile.png");
  });

  test("Adminmenü: „Zuletzt“ ganz oben", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await verwaltung(page, { recent: ["/admin/documents", "/admin"] });
    await page.goto("/admin/members?tab=profiles");
    await expect(page.getByText("Paula-B", { exact: true })).toBeVisible();
    await expect(page.getByTestId("admin-nav-recent")).toContainText("Dokumente");
    const first = await page.evaluate(() => document.querySelector("nav.admin-scroll [data-testid^='admin-nav-group-']").dataset.testid);
    expect(first).toBe("admin-nav-group-Zuletzt");
    await page.evaluate(() => document.querySelector("nav.admin-scroll").scrollTo(0, 0));
    await dokuBild(page, "docs/assets/verwaltung/menue-zuletzt.png");
  });

  test("Branding: Logo-Feld mit SVG auf hellem und dunklem Grund", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const json = await verwaltung(page);
    await page.route("**/api/static/uploads/probe-loewen.svg", (route) => route.fulfill({ status: 200, contentType: "image/svg+xml", body: PROBE_LOGO }));
    await page.route("**/api/settings/branding", json({ club_name: "THE LION SQUAD", logo_dark_url: "/api/static/uploads/probe-loewen.svg" }));
    await page.route("**/api/settings/site-banners/admin", json([]));
    await page.goto("/admin/settings/branding");
    const hint = page.getByTestId("brand-logo-dark-hint");
    await expect(hint).toContainText("SVG");
    await expect(page.getByTestId("brand-logo-dark-btn")).toHaveText(/Ändern/);
    const field = hint.locator("xpath=../../..");
    await field.scrollIntoViewIfNeeded();
    await expect(field.locator("img").first()).toBeVisible();
    await expect.poll(() => field.locator("img").evaluateAll((imgs) => imgs.every((img) => img.complete && img.naturalWidth > 0))).toBe(true);
    await dokuBild(field, "docs/assets/verwaltung/logo-feld-svg.png");
  });

  test("Zugang: Grenze je Netz mit laufendem Event-Zeitraum", async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-10-19T21:30:00+02:00"));
    await page.setViewportSize({ width: 1440, height: 900 });
    const json = await verwaltung(page);
    await page.route("**/api/settings/auth", json({
      password_login_enabled: true, google_login_enabled: false, registration_enabled: true,
      login_ip_limit_per_minute: 60, register_ip_limit_per_hour: 5, event_login_ip_limit_per_minute: 100, event_register_ip_limit_per_hour: 50,
      event_limits_from: "2026-10-19T18:48:00Z", event_limits_until: "2026-10-19T23:58:00Z", event_limits_active: true, event_window_max_hours: 72,
      limit_bounds: {
        login_ip_limit_per_minute: { min: 10, max: 300 }, register_ip_limit_per_hour: { min: 3, max: 100 },
        event_login_ip_limit_per_minute: { min: 10, max: 1000 }, event_register_ip_limit_per_hour: { min: 3, max: 500 },
      },
    }));
    await page.goto("/admin/settings/zugang");
    const card = page.getByTestId("access-limits");
    await expect(card.getByTestId("access-limit-login_ip_limit_per_minute")).toHaveValue("60");
    await expect(card.getByTestId("access-event-active")).toHaveText(/Läuft gerade/i);
    await card.scrollIntoViewIfNeeded();
    await dokuBild(card, "docs/assets/betrieb/zugang-grenze-je-netz.png");
  });

  test("Sammel-Mail: Vorschau mit Beispielzeilen", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1100 });
    const json = await verwaltung(page);
    await page.route("**/api/settings/notification-digest", json({ settings: { default_rhythm: "instant", daily_time: "07:00", weekly_day: 0, weekly_time: "07:00" } }));
    await page.route("**/api/settings/notification-digest/preview", json({ subject: "Deine Sammel-Mail: 4 Neuigkeiten", html: DIGEST_HTML, settings: {} }));
    await page.goto("/admin/settings/sammel-mail");
    await expect(page.getByTestId("digest-preview-subject")).toHaveText("Deine Sammel-Mail: 4 Neuigkeiten");
    const frame = page.getByTestId("digest-preview-frame");
    await expect(page.frameLocator("[data-testid=digest-preview-frame]").getByText("Hallo Paula,")).toBeVisible();
    // Die ganze Mail ins Bild: das Vorschaufenster so hoch wie die Mail.
    await page.addStyleTag({ content: "[data-testid=digest-preview-frame] { height: 900px !important; }" });
    await frame.scrollIntoViewIfNeeded();
    await dokuBild(frame, "docs/handbuch/bilder/sammel-mail-vorschau.png");
  });
});

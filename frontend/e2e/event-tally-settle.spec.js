const { test, expect } = require("@playwright/test");

// Strichliste abrechnen (#3328): die Kasse sieht je Person, was passiert, und löst es mit einer Bestätigung aus; die Person sieht
// Rechnung und Getränkekonto auf der Event-Seite; die Übersicht zeigt alle Konten. Die API ist nachgestellt, Namen sind erfunden.
// Mit SHOT_DIR legt der Lauf Bildschirmfotos dort ab (nicht im Repo).

test.use({ timezoneId: "Europe/Vienna", locale: "de-AT" });

const NOW = new Date("2027-01-01T10:00:00Z");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const KASSIER = { id: "kassier-1", email: "kassier@example.test", display_name: "Kassier", username: "kassier", role: "player",
  areas: ["finance"], mfa_enabled: true, auth_mfa_verified: true };
const ACCOUNTS = { credit_cents: 650, open_cents: 350, invoice_from_cents: 500, rows: [
  { key: "user:u3", name: "Clara", cents: 650, event_id: "e-silvester" }, { key: "user:u2", name: "Bernhard-Maximilian", cents: -350, event_id: "e-silvester" }] };

const person = (key, name, total, state) => ({ key, kind: key.split(":")[0], name, tag: "", registered: true, count: total / 350, revoked_count: 0, total_cents: total,
  paid_cents: 0, balance_cents: 0, overpaid_cents: 0, pay_status: "paid", payment_count: 0, cash_cents: 0, carry_cents: 0, moved_cents: 0, invoiced_cents: 0, account_cents: 0, invoice: null, ...state });

function guests(settled) {
  return [
    settled ? person("user:u1", "Anna", 1050, { paid_cents: 1050, invoiced_cents: 1050, invoice: { ref: "FA2701-0016", label: "Offen", paid: false } })
      : person("user:u1", "Anna", 1050, { balance_cents: 1050, pay_status: "open" }),
    settled ? person("user:u2", "Bernhard-Maximilian", 350, { paid_cents: 350, moved_cents: 350, account_cents: -350 })
      : person("user:u2", "Bernhard-Maximilian", 350, { balance_cents: 350, pay_status: "open" }),
    settled ? person("user:u3", "Clara", 350, { paid_cents: 350, moved_cents: -650, account_cents: 650, payment_count: 1 })
      : person("user:u3", "Clara", 350, { paid_cents: 1000, overpaid_cents: 650, payment_count: 1 }),
    person("door:w1", "Tante Erna", 350, { balance_cents: 350, pay_status: "open" }),
  ];
}

const ERNA = { key: "door:w1", name: "Tante Erna", tag: "", action: "onsite", cents: 350, credit: false, lines: [] };
function plan(settled) {
  const base = { closed: true, reason_text: "", invoice_hint: "", invoice_from_cents: 500 };
  if (settled) return { ...base, rows: [ERNA], token: "token-danach", can_settle: false, notices: 0, settled_at: NOW.toISOString() };
  return { ...base, token: "token-vorher", can_settle: true, notices: 2, settled_at: null, rows: [ERNA,
    { key: "user:u1", name: "Anna", tag: "", action: "invoice", cents: 1050, credit: false, lines: [{ label: "Bier 0,5", quantity: 3, total_cents: 1050 }] },
    { key: "user:u2", name: "Bernhard-Maximilian", tag: "", action: "carry_debt", cents: 350, credit: false, lines: [] },
    { key: "user:u3", name: "Clara", tag: "", action: "carry_credit", cents: 650, credit: true, lines: [] }] };
}

async function prepare(page, posted) {
  let settled = false;
  await page.clock.setFixedTime(NOW);
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false,
      saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/auth/me") return route.fulfill(json(KASSIER));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/admin/tallies") return route.fulfill(json({ can_manage: false, can_see_stats: true, events: [{ id: "e-silvester", name: "Silvesterparty 2026", start_date: "2026-12-31T19:00:00+00:00", closed: true, marks: 6, total_cents: 2100, paid_cents: 700, open_cents: 350 }] }));
    if (path === "/api/admin/tallies/accounts") return route.fulfill(json(ACCOUNTS));
    if (path === "/api/admin/events/e-silvester/tally/settlement") {
      if (request.method() === "POST") {
        posted.push(request.postDataJSON());
        settled = true;
      }
      return route.fulfill(json(plan(settled)));
    }
    if (path === "/api/admin/events/e-silvester/tally") {
      return route.fulfill(json({ enabled: true, status: "closed", status_label: "Abgeschlossen", can_manage: false, can_book: true, window: "after", window_text: "",
        event: { id: "e-silvester", name: "Silvesterparty 2026" }, drinks: [], terminals: [], guests: guests(settled),
        totals: { total_cents: 2100, paid_cents: 350, open_cents: settled ? 350 : 1750, credit_cents: settled ? 0 : 650, credit_guests: settled ? 0 : 1, cash_cents: 1000,
          invoiced_cents: settled ? 1050 : 0, moved_debt_cents: settled ? 350 : 0, moved_credit_cents: settled ? 650 : 0, marks: 6, guests: 4, open_guests: settled ? 1 : 3 } }));
    }
    if (path.startsWith("/api/admin/")) return route.fulfill(json({}));
    return route.abort();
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

for (const [width, height] of [[390, 844], [1440, 1000]]) {
  test.describe(`Abrechnen (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(Boolean(isMobile) && width > 768, "das Handy-Projekt prüft die Handy-Breite");
      await page.setViewportSize({ width, height });
    });

    test("eine Bestätigung: Rechnung, Übertrag und Aufstellung; wer kein Konto hat, bleibt stehen", async ({ page }) => {
      const posted = [];
      await prepare(page, posted);
      await page.goto("/admin/strichlisten/e-silvester");
      const box = page.getByTestId("tally-settle");
      await expect(box.getByTestId("tally-settle-invoice")).toContainText("3 × Bier 0,5");
      await expect(box.getByTestId("tally-settle-notices")).toContainText("2 Personen bekommen");
      await noSideScroll(page);
      await shot(box, `abrechnen-vorher-${width}`);
      await box.getByTestId("tally-settle-go").click();
      const dialog = page.getByRole("alertdialog").or(page.getByRole("dialog"));
      await expect(dialog).toContainText("1 Rechnung über 10,50 €");
      await shot(page, `abrechnen-frage-${width}`);
      await dialog.getByRole("button", { name: "Abrechnen" }).click();
      await expect.poll(() => posted).toEqual([{ token: "token-vorher" }]);
      await expect(box.getByTestId("tally-settle-go")).toHaveCount(0);
      const panel = page.getByTestId("tally-admin-sums");
      await expect(panel.getByTestId("tally-admin-pay-user:u1")).toContainText("Auf Rechnung");
      await expect(panel.getByTestId("tally-admin-guest-user:u1")).toContainText("FA2701-0016");
      await expect(panel.getByTestId("tally-admin-paid-user:u1")).toBeDisabled();
      await expect(panel.getByTestId("tally-admin-pay-user:u2")).toContainText("Übertragen");
      await noSideScroll(page);
      await shot(panel, `abrechnen-nachher-${width}`);
    });

    test("Übersicht mit allen Getränkekonten und der Grenze", async ({ page }) => {
      await prepare(page, []);
      await page.goto("/admin/strichlisten");
      const box = page.getByTestId("tally-accounts");
      await expect(box.getByTestId("tally-account-user:u3")).toContainText("Guthaben 6,50 €");
      await expect(box.getByTestId("tally-accounts-limit")).toHaveValue("5,00");
      await noSideScroll(page);
      await shot(box, `konten-${width}`);
    });
  });
}

const { test, expect } = require("@playwright/test");

// Meldungen mit Zusammenhang (#1403) bei 390, 768 und 1440 px: Meldung öffnen, Zusammenhang und Geschichte lesen,
// verwarnen und den Chat sperren - kein Rohwert, keine Kennung, nichts abgeschnitten, kein seitliches Scrollen.
// Die API ist eine Attrappe; die Namen sind erfunden.

const WIDTHS = [["handy", 390, 844], ["tablet", 768, 1024], ["pc", 1440, 900]];
const SHOTS = process.env.E2E_SHOTS || "";
const MOD = { id: "u-mod", username: "mod", display_name: "Mia Moderation", role: "moderator", areas: ["moderation"] };
const LONG = "Beleidigt mich seit Tagen im Team-Chat, auch mit sehr langen Texten ohne Ende, Unterstellungen und Spott über das letzte Spiel.";
const REPORT = {
  id: "r-1", category: "harassment", status: "open", details: LONG, target_user_id: "u-rohe-kennung",
  target_user: { id: "u-rohe-kennung", name: "Paula Beispielhaft-Langname", display_name: "Paula Beispielhaft-Langname", username: "paula", deleted: false },
  reporter_id: "u-otto", reporter: { id: "u-otto", name: "Otto Muster", username: "otto", deleted: false }, message_id: null,
  message_excerpt: "Du Noob, spiel lieber Memory!", message_deleted: false, place: { kind: "match", label: "Match-Chat", name: "Lions Rocket gegen Die Flipper" },
  target_protected: false, created_at: "2026-11-29T18:00:00Z",
};
const PROFILE_REPORT = { ...REPORT, id: "r-2", category: "impersonation", details: "Gibt sich als unser Captain aus.", message_excerpt: null,
  place: { kind: "profile", label: "Profil", name: null }, target_user: { id: null, name: "Gelöschtes Konto", deleted: true }, created_at: "2026-11-28T09:00:00Z" };
const line = (author, text, minute, extra = {}) => ({ author, author_deleted: false, is_target: author.startsWith("Paula"), text, deleted: false,
  created_at: `2026-11-29T17:${String(minute).padStart(2, "0")}:00Z`, reported: false, ...extra });
const CONTEXT = {
  report_id: "r-1", place: REPORT.place,
  lines: [
    line("Gelöschtes Konto", null, 55, { author_deleted: true, deleted: true }),
    line("Paula Beispielhaft-Langname", "GG, aber das zweite Spiel war knapp.", 56),
    line("Paula Beispielhaft-Langname", "Du Noob, spiel lieber Memory!", 57, { reported: true }),
    line("Otto Muster", "Ganz ruhig, ist nur ein Spiel.", 58),
    line("Paula Beispielhaft-Langname", "Einmalüberlangeswortohneleerzeichendasnichtumbrechenwillundtrotzdempassenmuss", 59),
  ],
  history: { active_strike_count: 1, strike_ttl_months: 12, active: { label: "Hinweis", chat_blocked_until: null, open_until_decision: false }, sanction_count: 1, report_count: 1,
    sanctions: [{ id: "s-1", label: "Hinweis", status: "active", automatic: true, reason: "1. Treffer innerhalb von 12 Monaten", created_at: "2026-11-01T10:00:00Z" }],
    reports: [{ id: "r-0", category: "spam", status: "justified", created_at: "2026-10-31T10:00:00Z" }] },
};

async function mockApi(page, calls) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: 4102444800000 }));
  });
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (request.method() !== "GET") {
      calls.push({ method: request.method(), path, body: request.postDataJSON() });
      return json({ ok: true, strike: "k-1", sanction: { action: "warning", label: "Verwarnung mit Chat-Sperre" }, chat_hours: 168 });
    }
    calls.push({ method: "GET", path });
    if (path === "/api/auth/me") return json(MOD);
    if (path === "/api/settings/public") return json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" });
    if (path === "/api/moderation/reports") return json([REPORT, PROFILE_REPORT]);
    if (path === "/api/moderation/reports/r-1/context") return json(CONTEXT);
    if (path === "/api/moderation/reports/r-2/context") return json({ report_id: "r-2", place: PROFILE_REPORT.place, lines: [], history: null });
    const list = /notifications|games$|nav$|site-banners|sponsors|partners|events$|teams$|seasons$/.test(path);
    return json(list ? [] : {});
  });
}

async function overflow(page) {
  return page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
}

/** Kein Text ragt aus seinem Kasten der Meldung - abgeschnitten wäre er unlesbar. */
async function clipped(page, testId) {
  return page.getByTestId(testId).evaluate((root) => [...root.querySelectorAll("*")]
    .filter((el) => el.children.length === 0 && el.textContent.trim() && !el.closest(".sr-only") && el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== "visible")
    .map((el) => el.textContent.trim().slice(0, 40)));
}

async function shot(page, name, width) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/meldung-${name}-${width}.png`, fullPage: true, animations: "disabled" });
}

for (const [label, width, height] of WIDTHS) {
  test.describe(`${label} (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(isMobile, "nur im Desktop-Projekt - die Breite wird hier selbst gesetzt");
      await page.setViewportSize({ width, height });
    });

    test("Meldung öffnen: Namen, Ort, Zusammenhang und Geschichte - dann verwarnen", async ({ page }) => {
      const calls = [];
      await mockApi(page, calls);
      await page.goto("/admin/moderation");
      const row = page.getByTestId("report-r-1");
      await expect(row).toContainText("Gegen Paula Beispielhaft-Langname");
      await expect(row).toContainText("Match-Chat · Lions Rocket gegen Die Flipper");
      expect(calls.some((call) => call.path.endsWith("/context"))).toBe(false);
      await shot(page, "liste", width);

      await row.click();
      const detail = page.getByTestId("report-detail-r-1");
      await expect(detail).toBeVisible();
      // Ab 1024 px bleibt die Liste links stehen, darunter ersetzt die Meldung sie.
      await expect(row).toBeVisible({ visible: width >= 1024 });
      await expect(page.getByTestId("report-line-r-1-2")).toContainText("Du Noob, spiel lieber Memory!");
      await expect(page.getByTestId("report-line-r-1-2")).toHaveAttribute("data-reported", "true");
      await expect(page.getByTestId("report-line-r-1-0")).toContainText("Nachricht gelöscht");
      await expect(page.getByTestId("report-history-r-1")).toContainText("1 Treffer in den letzten 12 Monaten · 1 Maßnahme · 1 frühere Meldung");
      for (const raw of ["harassment", "rohe-kennung", "justified", "u-otto", "match"]) await expect(detail).not.toContainText(raw);
      await expect(page.getByRole("combobox")).toHaveCount(0);
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      expect(await clipped(page, "report-detail-r-1")).toEqual([]);
      await shot(page, "offen", width);

      await page.getByTestId("report-step-warn-r-1").click();
      await expect(page.getByTestId("report-decision-r-1")).toContainText("Zählt als Treffer gegen Paula Beispielhaft-Langname");
      await expect(page.getByTestId("report-save-r-1")).toBeDisabled();
      await page.getByTestId("report-reason-r-1").fill("Beleidigung im Match-Chat");
      await page.getByTestId("report-decision-r-1").scrollIntoViewIfNeeded();
      await shot(page, "verwarnen", width);
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      await page.getByTestId("report-save-r-1").click();
      await expect.poll(() => calls.find((call) => call.path === "/api/moderation/reports/r-1")?.body).toEqual({ status: "justified", resolution_note: "Beleidigung im Match-Chat" });
    });

    test("Chat-Sperre mit Dauer und Rückfrage; gelöschtes Konto nur verwerfen", async ({ page }) => {
      const calls = [];
      await mockApi(page, calls);
      await page.goto("/admin/moderation");
      await page.getByTestId("report-r-1").click();
      await page.getByTestId("report-step-chat-r-1").click();
      await page.getByTestId("report-hours-168-r-1").click();
      await expect(page.getByTestId("report-hint-r-1")).toContainText("7 Tage lang in keinem Chat");
      await page.getByTestId("report-reason-r-1").fill("Wiederholte Beleidigung");
      await shot(page, "chat-sperre", width);
      expect(await overflow(page)).toBeLessThanOrEqual(2);
      await page.getByTestId("report-save-r-1").click();
      await expect.poll(() => calls.find((call) => call.path === "/api/moderation/reports/r-1")?.body).toEqual({ status: "justified", resolution_note: "Wiederholte Beleidigung", chat_hours: 168 });

      // Am Handy und Tablet hochkant steht die Meldung statt der Liste - zurück zur Liste.
      if (width < 1024) await page.getByTestId("reports-back").click();
      await page.getByTestId("report-r-2").click();
      await expect(page.getByTestId("report-detail-r-2")).toContainText("Gelöschtes Konto");
      await expect(page.getByTestId("report-context-r-2")).toContainText("gemeldet über das Profil");
      await expect(page.getByTestId("report-step-warn-r-2")).toHaveCount(0);
      await expect(page.getByTestId("report-step-dismiss-r-2")).toBeVisible();
    });
  });
}

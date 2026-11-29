const { test, expect } = require("@playwright/test");

// Begleitpersonen mit Namen, Zugang und Stimme (#2615), bei 390 und 1440 px:
// - Anmeldung: je Begleitperson Name (Pflicht) und E-Mail (freiwillig), Hinweis zu Daten Dritter; danach „Deine Begleitung“
//   mit persönlichem Link.
// - Sicht der Begleitung: über den Link das Event, „Du bist als Begleitung dabei“; abstimmen nur mit verknüpftem Konto.
// - Verwaltung: Anmeldungen & Einlass mit Namen der Begleitung, einzeln entfernen und an der Tür nachtragen.
// Die API ist nachgestellt (nichts wird echt verschickt), die Uhr steht fest; Namen sind erfunden. Mit SHOT_DIR legt der Lauf
// Bildschirmfotos dort ab (nicht im Repo).

test.use({ timezoneId: "Europe/Vienna", locale: "de-AT" });

const NOW = new Date("2026-12-10T17:00:00Z");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const OPTIONS = [{ code: "o1", label: "Garage" }, { code: "o2", label: "Garten" }];
const POLL = {
  id: "p-feier", question: "Danach Garage oder Garten?", max_choices: 1, multiple: false, status: "open", status_label: "offen", options: OPTIONS,
  closes_at: "2026-12-30T17:00:00+00:00", closed_at: null, results_visibility: "live", voters: "with_companions",
  rights: [{ right_id: "companion:c1", for: "companion", name: "", state: "open", choices: [], option: "", option_label: "", can_use: true }],
  can_vote: true, reason: null, reason_text: "", result_hidden: false,
  result: { outcome: "winner", outcome_label: "Mehrheit", valid: 5, winner: "o2", winner_label: "Garten",
    counts: [{ code: "o1", label: "Garage", count: 2 }, { code: "o2", label: "Garten", count: 3 }] },
};
const EVENT = {
  id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026", status: "registration_open", visibility: "members", event_type: "general",
  start_date: "2026-12-31T16:00:00+00:00", end_date: "2027-01-01T01:00:00+00:00", show_map: false, location: "Vereinsheim", city: "Telfs",
  locations: [{ key: "ort-1", name: "Vereinsheim", address_line: "6410 Telfs, Österreich", map_query: "6410 Telfs" }],
  has_registration: true, max_participants: 40, allow_companions: true, max_companions_per_registration: 2,
  public_phase: { state: "registration_open", label: "Anmeldung offen" },
  registration_summary: { registered_count: 12, waitlist_count: 0, reserved_seats: 15, companion_count: 3, spots_left: 25 },
  registrations: [], sponsors: [], albums: [], news: [], f1_challenges: [], partners: [], tournaments: [], polls: [],
};
const USER = { id: "u1", username: "testperson", display_name: "Testperson", role: "player", roles: ["player"], areas: [], is_club_member: true };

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

for (const [label, width, height] of [["handy", 390, 844], ["pc", 1440, 900]]) {
  test.describe(`${label} (${width} px)`, () => {
    test.beforeEach(async ({ page, isMobile }) => {
      test.skip(Boolean(isMobile) && width > 768, "das Handy-Projekt prüft die Handy-Breite");
      await page.setViewportSize({ width, height });
    });

    test("Anmeldung mit Begleitung: Namen, Hinweis, danach persönlicher Link", async ({ page }) => {
      const posts = [];
      const links = [];
      let own = null;
      await consent(page);
      await page.route("**/api/**", async (route) => {
        const request = route.request();
        const path = new URL(request.url()).pathname;
        if (path === "/api/auth/me") return route.fulfill(json(USER));
        if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
        if (path === "/api/events/silvesterparty") return route.fulfill(json({ ...EVENT, own_registration: own }));
        if (path === "/api/events/silvesterparty/friends") return route.fulfill(json({ sharing: true, hint: false, friends: [] }));
        if (path === "/api/events/e-silvester/registrations" && request.method() === "POST") {
          const body = request.postDataJSON();
          posts.push(body);
          own = { id: "r1", status: "registered", seat_count: 1 + body.companions.length, companion_count: body.companions.length, can_cancel: true, can_edit: true,
            companions: body.companions.map((item, index) => ({ id: `c${index + 1}`, name: item.name, email: item.email || null, has_link: false, account_linked: false, invited_at: null })) };
          return route.fulfill(json(own));
        }
        const link = path.match(/^\/api\/events\/e-silvester\/registrations\/me\/companions\/(c\d)\/link$/);
        if (link && request.method() === "POST") {
          links.push({ id: link[1], ...request.postDataJSON() });
          own = { ...own, companions: own.companions.map((item) => (item.id === link[1] ? { ...item, has_link: true } : item)) };
          return route.fulfill(json({ companion_id: link[1], url: "/events/silvesterparty?access=nur-ein-beispiel", absolute_url: "https://lionsquad.at/events/silvesterparty?access=nur-ein-beispiel" }));
        }
        if (path.startsWith("/api/notifications") || path.startsWith("/api/calendar")) return route.fulfill(json({}));
        return route.abort();
      });
      await page.goto("/events/silvesterparty");
      const form = page.getByTestId("event-register-form");
      await expect(form).toBeVisible();
      await form.getByTestId("event-register-companions-add").click();
      await form.getByTestId("event-register-companions-name-0").fill("Gast Anna");
      await form.getByTestId("event-register-companions-email-0").fill("anna@gast-test.at");
      await form.getByTestId("event-register-companions-add").click();
      await expect(form.getByTestId("event-register-companions-add")).toBeDisabled();
      await expect(form.getByTestId("event-register-companions-privacy")).toContainText("Daten anderer Personen");
      // Ein leerer Name hält das Formular auf - nichts geht an den Server.
      await form.getByTestId("event-register-submit").click();
      await expect(page.getByText("Begleitperson 2: Bitte einen Namen eingeben.")).toBeVisible();
      expect(posts).toHaveLength(0);
      await form.getByTestId("event-register-companions-name-1").fill("Gast Ben");
      await noSideScroll(page);
      await shot(form, `anmeldung-mit-begleitung-${width}`);
      await form.getByTestId("event-register-submit").click();
      await expect.poll(() => posts.length).toBe(1);
      expect(posts[0].companion_count).toBe(2);
      expect(posts[0].companions).toEqual([{ name: "Gast Anna", email: "anna@gast-test.at" }, { name: "Gast Ben" }]);

      const mine = page.getByTestId("event-companions-own");
      await expect(mine).toContainText("Gast Anna");
      await expect(page.getByTestId("event-companion-c1-state")).toHaveText("Noch kein Link");
      await expect(page.getByTestId("event-companion-c2-mail")).toHaveCount(0);
      await page.getByTestId("event-companion-c1-link").click();
      await expect(page.getByTestId("event-companion-c1-url")).toHaveValue("https://lionsquad.at/events/silvesterparty?access=nur-ein-beispiel");
      expect(links).toEqual([{ id: "c1", send_mail: false }]);
      await page.mouse.move(0, 0);
      await noSideScroll(page);
      await shot(page.getByTestId("event-own-registration"), `deine-begleitung-${width}`);
    });

    test("Sicht der Begleitung: über den Link sehen, abstimmen nur mit verknüpftem Konto", async ({ page }) => {
      const votes = [];
      let signedIn = false;
      await consent(page);
      await page.route("**/api/**", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.pathname === "/api/auth/me") {
          return signedIn ? route.fulfill(json({ id: "u-anna", username: "anna", display_name: "Anna", role: "player", roles: ["player"], areas: [] }))
            : route.fulfill(json({ detail: "Bitte melde dich an." }, 401));
        }
        if (url.pathname === "/api/auth/refresh") return route.fulfill(json({ detail: "Bitte melde dich an." }, 401));
        if (url.pathname === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
        if (url.pathname === "/api/events/silvesterparty") {
          if (!signedIn && url.searchParams.get("access") !== "nur-ein-beispiel") return route.fulfill(json({ detail: "Event ist nicht sichtbar." }, 403));
          const linked = signedIn;
          return route.fulfill(json({ ...EVENT, own_registration: null, access_link: { id: "l1", target_type: "event", target_id: "e-silvester", grants: ["view"] },
            companion_access: { name: "Gast Anna", registrant_name: "Testperson", status: "registered", account_linked: linked, is_you: linked, can_vote: linked, can_link_account: false },
            polls: [linked ? POLL : { ...POLL, rights: [], can_vote: false, reason: "companion_needs_account",
              reason_text: "Zum Abstimmen melde dich an und verknüpfe deinen Link mit deinem Konto." }] }));
        }
        if (url.pathname === "/api/events/e-silvester/polls/p-feier/vote" && request.method() === "PUT") {
          votes.push({ body: request.postDataJSON(), access: url.searchParams.get("access") });
          return route.fulfill(json({ ...POLL, rights: [{ ...POLL.rights[0], state: "used", choices: ["o1"] }],
            result: { ...POLL.result, valid: 6, counts: [{ code: "o1", label: "Garage", count: 3 }, { code: "o2", label: "Garten", count: 3 }], outcome: "tie", winner: "" } }));
        }
        if (url.pathname.endsWith("/notices")) return route.fulfill(json({ items: [] }));
        return route.abort();
      });
      await page.goto("/events/silvesterparty?access=nur-ein-beispiel");
      const access = page.getByTestId("event-companion-access");
      await expect(access).toContainText("Du bist als Begleitung dabei");
      await expect(page.getByTestId("event-companion-name")).toContainText("Gast Anna · mit Testperson");
      await expect(page.getByTestId("event-companion-vote-hint")).toContainText("Zum Abstimmen melde dich an und verknüpfe deinen Link mit deinem Konto.");
      await expect(page.getByTestId("event-register-form")).toHaveCount(0);
      // Das Token verlässt die Adresszeile (Review 9).
      await expect.poll(() => new URL(page.url()).searchParams.has("access")).toBe(false);
      const poll = page.getByTestId("event-poll-p-feier");
      await expect(poll.getByTestId("event-poll-p-feier-reason")).toContainText("verknüpfe deinen Link");
      await expect(poll.getByTestId("event-poll-p-feier-submit")).toHaveCount(0);
      await noSideScroll(page);
      await shot(access, `eventseite-als-begleitung-${width}`);
      await shot(poll, `abstimmung-nur-mit-konto-${width}`);

      // Mit verknüpftem Konto: abstimmen ohne Link.
      signedIn = true;
      await page.goto("/events/silvesterparty");
      await expect(page.getByTestId("event-companion-access")).toContainText("Dein Konto ist verknüpft");
      await expect(poll.getByTestId("event-poll-p-feier-rule")).toContainText("Auch Begleitpersonen stimmen ab");
      await poll.getByTestId("ballot-option-companion:c1-o1").click();
      await poll.getByTestId("event-poll-p-feier-submit").click();
      await expect.poll(() => votes.length).toBe(1);
      expect(votes[0].body).toEqual({ choices: ["o1"] });
      await expect(poll.getByTestId("event-poll-p-feier-own")).toContainText("Deine Stimme: Garage");
      await page.mouse.move(0, 0);
      await noSideScroll(page);
      await shot(poll, `abstimmung-als-begleitung-${width}`);
    });

    test("Verwaltung: Einlass mit Namen der Begleitung, einzeln entfernen", async ({ page }) => {
      const removed = [];
      const added = [];
      let rows = [
        { id: "r1", display_name: "Testperson", status: "registered", companion_count: 2, seat_count: 3, email_masked: "t***@example.test",
          companions: [{ id: "c1", name: "Gast Anna" }, { id: "c2", name: "Gast Ben" }], created_at: "2026-12-01T16:00:00+00:00" },
        { id: "r2", display_name: "Max Mustermann", status: "checked_in", companion_count: 0, seat_count: 1, email_masked: "m***@example.test", created_at: "2026-12-02T16:00:00+00:00" },
      ];
      await consent(page);
      await page.route("**/api/**", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.pathname === "/api/auth/me") return route.fulfill(json({ id: "s1", username: "leitung", display_name: "Turnierleitung", role: "tournament_admin", areas: [] }));
        if (url.pathname === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
        if (url.pathname === "/api/events/silvesterparty/lead") {
          return route.fulfill(json({ event: { id: "e-silvester", slug: "silvesterparty", name: "Silvesterparty 2026", start_date: EVENT.start_date, max_participants: 40,
            allow_companions: true, max_companions_per_registration: 2 }, counts: {}, registrations: rows, can_message: true, can_add_walk_in: true, message_recipients: 2, messages: [] }));
        }
        if (url.pathname === "/api/events/e-silvester/registrations/r2/companions" && request.method() === "POST") {
          added.push(request.postDataJSON());
          rows = rows.map((row) => (row.id === "r2" ? { ...row, companion_count: 1, seat_count: 2, companions: [{ id: "c9", name: request.postDataJSON().name }] } : row));
          return route.fulfill(json({ ok: true }));
        }
        const remove = url.pathname.match(/^\/api\/events\/e-silvester\/registrations\/(r\d)\/companions\/(c\d)$/);
        if (remove && request.method() === "DELETE") {
          removed.push(remove.slice(1));
          rows = rows.map((row) => (row.id === remove[1] ? { ...row, companion_count: row.companion_count - 1, seat_count: row.seat_count - 1,
            companions: row.companions.filter((item) => item.id !== remove[2]) } : row));
          return route.fulfill(json({ ok: true }));
        }
        return route.fulfill(json([]));
      });
      await page.goto("/events/silvesterparty/leitung");
      await page.getByTestId("event-lead-filter-all").click().catch(() => {});
      const row = page.getByTestId("event-lead-name-r1");
      await expect(row).toContainText("+2 Begleitpersonen: Gast Anna, Gast Ben");
      await row.click();
      // Am PC stehen die Details rechts, am Handy unter der Zeile - es gilt die sichtbare.
      const details = page.locator("[data-testid='event-lead-details']:visible").first();
      await expect(details.getByTestId("event-lead-companion-list")).toContainText("Gast Ben");
      await expect(details.getByTestId("event-lead-companions-plus")).toHaveCount(0);
      await noSideScroll(page);
      await shot(page.locator("main"), `verwaltung-begleitung-${width}`);
      await details.getByTestId("event-lead-companion-remove-c2").click();
      await page.getByRole("dialog").getByTestId("confirm-dialog-confirm").click();
      await expect.poll(() => removed.length).toBe(1);
      expect(removed[0]).toEqual(["r1", "c2"]);
      await expect(page.getByTestId("event-lead-name-r1")).toContainText("+1 Begleitperson: Gast Anna");

      // An der Tür eine Person mehr (Review 11): Max bringt jemanden mit.
      await page.getByTestId("event-lead-name-r2").click();
      const maxDetails = page.locator("[data-testid='event-lead-details']:visible").first();
      await maxDetails.getByTestId("event-lead-companion-add-name").fill("Gast Tür");
      await maxDetails.getByTestId("event-lead-companion-add-save").click();
      await expect.poll(() => added.length).toBe(1);
      expect(added[0]).toEqual({ name: "Gast Tür" });
      await expect(page.getByTestId("event-lead-name-r2")).toContainText("+1 Begleitperson: Gast Tür");
      await page.mouse.move(0, 0);
      await noSideScroll(page);
      await shot(page.locator("main"), `verwaltung-begleitung-tuer-${width}`);
    });
  });
}

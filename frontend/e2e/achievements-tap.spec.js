const { test, expect } = require("@playwright/test");

// Angeheftete Medaille antippen (#2763) bei 390 und 1440 px: Im öffentlichen Profil („Lieblingserfolge“), im eigenen
// Panel „Angeheftet“ und in der Dashboard-Kachel spielt das Antippen die Animation in einer festen Ebene über der Seite
// (nichts wird abgeschnitten), Legendär reicht doppelt so weit und ist als Karte hervorgehoben. Tastatur geht, Ziehen
// zum Sortieren feiert nicht, Sortieren per Tastatur (#2767) geht, „Bewegung reduzieren“ lässt nur kurz aufleuchten. Server nachgestellt, Daten erfunden.
// Mit SHOTS_2763=<Ordner> legt der Lauf Bilder für die Abnahme ab.

const SHOTS = process.env.SHOTS_2763 || "";
const ME = { id: "u-stern", username: "sternfalke", display_name: "Sternfalke", role: "player", is_club_member: true };
const PROFILE = {
  ...ME, privacy_public_profile: true, created_at: "2023-03-01T10:00:00Z",
  stats: { points: 900, wins: 1, top3: 2, tournaments: 3, fast_laps: 0 },
  achievement_level: { level: 9, points: 900, next_level_points: 1000, progress: 40 },
  teams: [], awards: [], honours: [], tournaments: [], f1_bests: [], references: { items: [], stats: {} },
};
const award = (code, name, material, materialName, rank, earnedAt, extra = {}) => ({
  code, award_id: `aw-${code}`, name, group_code: code.replace(/_\d+$/, ""), group_name: name.replace(/ [IVX]+$/, ""), material, material_name: materialName,
  rank, level: rank >= 8 ? 5 : 3, points: 40, icon: "swords", earned_at: earnedAt, ...extra,
});
const LEGEND = award("club_founder", "Gründungsmitglied", "legendary", "Legendär", 8, "2026-03-01T10:00:00Z", { icon: "crown", art: "founding-flag" });
const GOLD = award("matches_played_5", "Spielmacher V", "gold", "Gold", 5, "2026-11-20T10:00:00Z", { art: "gamepad" });
const DIAMOND = award("wins_7", "Siegesserie VII", "diamond", "Diamant", 7, "2026-10-02T10:00:00Z", { icon: "trophy", art: "star" });
const AWARDS = [GOLD, DIAMOND, LEGEND];
const PINNED = [LEGEND, GOLD, DIAMOND];
const SUMMARY = {
  level: { level: 9, xp: 900, next_level_xp: 1000, progress: 40, title: "Jäger", prestige: 0 },
  next_up: { code: "matches_played_6", name: "Spielmacher VI", current: 410, target: 500, group_accent: "#23AAE1" },
  last_award: GOLD, count: 3, points: 120, hidden: { total: 13, earned: 0 },
};

const ACHIEVEMENT_NOTE = {
  id: "note-ach-1", title: "Neuer Erfolg: Spielmacher V", body: "Gold · +40 Punkte", url: "/u/me?tab=achievements", kind: "achievement",
  meta: { top: { name: "Spielmacher V", material: "gold", level: 3, rank: 5, art: "gamepad", icon: "swords" } }, read: false,
  created_at: "2026-12-01T18:00:00Z",
};

async function mockServer(page, { user = null, notifications = [] } = {}) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  const saved = [];
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return user ? json(user) : json({ detail: "Bitte melde dich an." }, 401);
    if (path === "/achievements/evaluate") return json({ newly_awarded: 0 });
    if (path === "/achievements/me/pins") {
      const codes = request.postDataJSON()?.tier_codes || [];
      saved.push(codes);
      return json({ pinned_codes: codes, pinned: codes.map((code) => AWARDS.find((a) => a.code === code)).filter(Boolean) });
    }
    if (request.method() !== "GET") return json({ ok: true });
    if (path === "/users/public/sternfalke") return json({ ...PROFILE, relationship: { status: user ? "self" : "none" } });
    if (path === "/achievements/user/u-stern") return json({ groups: [], awards: AWARDS, pinned: PINNED, hidden: { total: 0, earned: 0 }, achievements_hidden: false });
    if (path === "/achievements/me") return json({ level: SUMMARY.level, groups: [], awards: AWARDS, pinned_codes: PINNED.map((a) => a.code), pinned: PINNED, next_up: [] });
    if (path === "/achievements/me/summary") return json(SUMMARY);
    if (path === "/notifications/me" || path === "/admin/notifications") return json(notifications);
    if (path === "/users/me/profile-completeness") return json({ score: 80, missing: [] });
    if (path === "/users/me/level") return json(SUMMARY.level);
    if (path === "/seasonal/active") return json({ now: "2026-12-01T12:00:00+01:00", enabled: true, preview: false, weather: null, seasons: [] });
    if (path === "/friends") return json({ incoming: [], friends: [], outgoing: [] });
    if (path === "/mobile/dashboard") return json({ me: { tournaments: [], events: [], matches: [], staff_matches: [], actions: [] }, season: null, stats: {} });
    const objects = ["/settings/public", "/home/about", "/users/me/notification-preferences", "/chats/unread", "/prizes/me/open-count"];
    return json(objects.includes(path) ? {} : []);
  });
  return { saved };
}

const bursts = (page) => page.locator("body > .tls-medal-burst");
const noSidewaysScroll = (page) => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
async function shot(page, name, target = null) {
  if (!SHOTS) return;
  const options = { path: `${SHOTS}/${name}.png`, animations: "allow" };
  if (target) await target.screenshot(options);
  else await page.screenshot(options);
}

for (const [width, height] of [[390, 844], [1440, 900]]) {
  test.describe(`${width} px`, () => {
    test.skip(({ isMobile }) => Boolean(isMobile), "die Breiten stehen hier ausdrücklich");
    test.use({ viewport: { width, height } });

    test("angeheftete Medaille antippen: Lieblingserfolge im öffentlichen Profil", async ({ page }) => {
      await mockServer(page);
      await page.goto("/u/sternfalke");
      const section = page.getByTestId("profile-pinned-awards");
      await expect(section).toBeVisible();
      const legend = page.getByTestId("profile-pinned-club_founder");
      await expect(legend).toHaveClass(/tls-pinned--legendary/);
      // Stufe ohne Zahl, kein Schriftzug „Legendär“ (Fabian, 02.12.2026).
      await expect(page.getByTestId("profile-pinned-matches_played_5-stage")).toHaveText("Gold");
      await expect(legend).not.toContainText("Legendär");
      await expect(page.getByTestId("profile-pinned-matches_played_5-date")).toContainText("November");
      expect(await noSidewaysScroll(page)).toBe(true);
      await section.scrollIntoViewIfNeeded();
      // Der Rahmen dreht sich (nur transform), solange die Karte zu sehen ist - der Lichtpunkt läuft um.
      await expect(legend).toHaveClass(/is-live/);
      const spin = await legend.evaluate((el) => {
        const style = getComputedStyle(el, "::before");
        return { name: style.animationName, transform: style.transform };
      });
      expect(spin.name).toBe("tls-pinned-spin");
      await shot(page, `profil-lieblingserfolge-${width}`, section);
      await page.waitForTimeout(2300);
      const turned = await legend.evaluate((el) => getComputedStyle(el, "::before").transform);
      expect(turned).not.toBe("none");
      await shot(page, `profil-lieblingserfolge-rahmen-dreht-${width}`, section);

      // Antipp-Fläche mindestens 44 px, als Button mit „… feiern“.
      const goldMedal = page.getByTestId("profile-pinned-matches_played_5-medal");
      await expect(goldMedal).toHaveAccessibleName("Spielmacher V feiern");
      const box = await goldMedal.boundingBox();
      expect(box.width).toBeGreaterThanOrEqual(44);
      expect(box.height).toBeGreaterThanOrEqual(44);

      // Antippen: die Ebene hängt direkt unter <body> (fest über der Seite) - von keiner Karte abgeschnitten.
      await goldMedal.click();
      await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");

      // Legendär per Tastatur: doppelt so weit, ein Bild mitten in der Animation.
      const legendMedal = page.getByTestId("profile-pinned-club_founder-medal");
      await legendMedal.focus();
      await page.keyboard.press("Enter");
      const layer = page.locator("body > .tls-medal-burst[data-material='legendary']");
      await expect(layer).toHaveAttribute("data-reach", "2");
      await page.waitForTimeout(320);
      await shot(page, `profil-legendaer-antippen-${width}`);
    });

    test("angeheftete Medaille antippen: eigenes Panel, Ziehen feiert nicht", async ({ page }) => {
      const { saved } = await mockServer(page, { user: ME });
      await page.goto("/u/sternfalke?tab=achievements");
      const panel = page.getByTestId("achievement-pinned");
      await expect(panel).toBeVisible();
      await expect(page.getByTestId("pinned-award-club_founder")).toHaveClass(/tls-pinned--legendary/);
      await expect(page.getByTestId("pinned-award-matches_played_5-stage")).toHaveText("Gold");
      // Der Name bricht nicht mitten im Wort: „Gründungsmitglied“ steht in einer Zeile.
      const name = page.getByTestId("pinned-award-club_founder").getByText("Gründungsmitglied");
      const nameBox = await name.boundingBox();
      const lineHeight = await name.evaluate((el) => parseFloat(getComputedStyle(el).lineHeight));
      expect(nameBox.height).toBeLessThan(lineHeight * 1.5);
      await panel.scrollIntoViewIfNeeded();
      await shot(page, `panel-angeheftet-${width}`, panel);

      // Ziehen an der Medaille: die Karte wandert, gefeiert wird nicht.
      const medal = page.getByTestId("pinned-award-matches_played_5-medal");
      const from = await medal.boundingBox();
      await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
      await page.mouse.down();
      for (let step = 1; step <= 8; step += 1) await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2 - step * 14);
      await page.mouse.up();
      await page.waitForTimeout(400);
      await expect(bursts(page)).toHaveCount(0);

      // Die neue Reihenfolge wird gespeichert (falls die Karte einen Platz gewandert ist), die Karten bleiben stehen.
      await page.waitForTimeout(800);
      for (const codes of saved) expect(codes.slice().sort()).toEqual(PINNED.map((a) => a.code).sort());
      await expect(page.getByTestId("pinned-award-matches_played_5")).toBeVisible();

      // Antippen feiert.
      await medal.click();
      await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");
    });

    // Sortieren per Tastatur (#2767): Tab zum Griff, Pfeil hoch/runter, Alt+Pfeil aus der Karte; Ansage und gesammeltes Speichern.
    test("eigenes Panel: Angeheftete per Tastatur sortieren", async ({ page }) => {
      const { saved } = await mockServer(page, { user: ME });
      await page.goto("/u/sternfalke?tab=achievements");
      const panel = page.getByTestId("achievement-pinned");
      await expect(panel).toBeVisible();
      const order = () => panel.locator("[data-testid^='pinned-award-'][data-material]").evaluateAll((cards) => cards.map((card) => card.dataset.testid.replace("pinned-award-", "")));
      expect(await order()).toEqual(["club_founder", "matches_played_5", "wins_7"]);
      const live = page.getByTestId("achievement-pinned-live");

      // Mit Tab vom Lösen-Knopf der ersten Karte zum Griff der zweiten - der Griff ist ein echter Knopf in der Tab-Folge.
      await page.getByTestId("pinned-remove-club_founder").focus();
      await page.keyboard.press("Tab");
      const grip = page.getByTestId("pinned-move-matches_played_5");
      await expect(grip).toBeFocused();
      await expect(grip).toHaveAccessibleName("Spielmacher V verschieben");
      await page.keyboard.press("ArrowDown");
      await expect(live).toHaveText("Spielmacher V auf Platz 3 von 3");
      await expect(grip).toBeFocused();
      expect(await order()).toEqual(["club_founder", "wins_7", "matches_played_5"]);
      await page.keyboard.press("ArrowDown");
      await expect(live).toHaveText("Spielmacher V ist schon auf Platz 3 von 3");

      // Alt+Pfeil an der Medaille der Legende: eine Stelle nach unten, die Medaille feiert dabei nicht.
      await page.getByTestId("pinned-award-club_founder-medal").focus();
      await page.keyboard.press("Alt+ArrowDown");
      await expect(live).toHaveText("Gründungsmitglied auf Platz 2 von 3");
      expect(await order()).toEqual(["wins_7", "club_founder", "matches_played_5"]);
      await expect(bursts(page)).toHaveCount(0);
      expect(await noSidewaysScroll(page)).toBe(true);
      await shot(page, `panel-angeheftet-tastatur-${width}`, panel);

      // Gespeichert wird gesammelt (wie beim Ziehen): zuletzt die Endreihenfolge, nie ein Zwischenstand je Tastendruck.
      await expect.poll(() => saved.at(-1)).toEqual(["wins_7", "club_founder", "matches_played_5"]);
      expect(saved.length).toBeLessThanOrEqual(2);
      await expect(grip).toBeVisible();
    });

    test("Dashboard-Kachel: die letzte Medaille feiert, die Kachel führt weiter zu den Erfolgen", async ({ page }) => {
      await mockServer(page, { user: ME });
      await page.goto("/dashboard");
      const tile = page.getByTestId("dashboard-achievements");
      await expect(tile).toBeVisible();
      await expect(page.getByTestId("dashboard-achievements-last-stage")).toHaveText("Gold");
      await tile.scrollIntoViewIfNeeded();
      await shot(page, `dashboard-kachel-${width}`, tile);
      await page.getByTestId("dashboard-achievements-last-medal").click();
      await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");
      await expect(page).toHaveURL(/\/dashboard$/);
      // Ein Klick irgendwo sonst auf der Kachel - auch mitten auf den XP-Balken - trifft den überspannenden Link.
      const bar = await page.getByTestId("dashboard-achievements-xp").boundingBox();
      const hit = await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.closest("a")?.dataset.testid || null, { x: bar.x + bar.width / 2, y: bar.y + 4 });
      expect(hit).toBe("dashboard-achievements-open");
      await page.mouse.click(bar.x + bar.width / 2, bar.y + 4);
      await expect(page).toHaveURL(/\/u\/me\?tab=achievements|\/u\/sternfalke/);
    });

    test("Glocke: die Medaille eines Erfolgs-Pakets feiert, die Zeile öffnet weiter die Meldung", async ({ page }) => {
      await mockServer(page, { user: ME, notifications: [ACHIEVEMENT_NOTE] });
      await page.goto("/dashboard");
      await page.getByTestId("notification-bell").click();
      const panel = page.getByTestId("notification-panel");
      await expect(panel).toBeVisible();
      const medal = panel.getByRole("button", { name: "Spielmacher V feiern" });
      await expect(medal).toBeVisible();
      // Layout-Maße (die Zeile gleitet beim Öffnen herein, ihr Skalieren zählt nicht): Tippfläche 44 px.
      const [w, h] = await medal.evaluate((el) => [el.offsetWidth, el.offsetHeight]);
      expect(w).toBeGreaterThanOrEqual(44);
      expect(h).toBeGreaterThanOrEqual(44);
      await page.waitForTimeout(600);
      await shot(page, `glocke-medaille-${width}`, panel);
      await medal.click();
      await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");
      await expect(page).toHaveURL(/\/dashboard$/);
      await panel.getByRole("link", { name: "Neuer Erfolg: Spielmacher V" }).click();
      await expect(page).toHaveURL(/tab=achievements/);
    });

    test("„Bewegung reduzieren“: nur ein kurzes Aufleuchten, keine Ebene", async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await mockServer(page);
      await page.goto("/u/sternfalke");
      await page.getByTestId("profile-pinned-club_founder-medal").click();
      await page.waitForTimeout(200);
      await expect(bursts(page)).toHaveCount(0);
      // Auch der Rahmen steht still.
      const spin = await page.getByTestId("profile-pinned-club_founder").evaluate((el) => getComputedStyle(el, "::before").animationName);
      expect(spin).toBe("none");
    });
  });
}

// Am Handy (Projekt „mobile“, Touch): Ziehen per Finger an der Medaille sortiert, feiert aber nicht; Antippen feiert.
test.describe("Touch", () => {
  test.skip(({ isMobile }) => !isMobile, "nur im Projekt mit Touch");

  test("Ziehen per Finger im Panel „Angeheftet“ feiert nicht, Antippen schon", async ({ page }) => {
    const { saved } = await mockServer(page, { user: ME });
    await page.goto("/u/sternfalke?tab=achievements");
    const medal = page.getByTestId("pinned-award-matches_played_5-medal");
    await expect(medal).toBeVisible();
    await medal.scrollIntoViewIfNeeded();
    // Antippen per Finger feiert ...
    await medal.tap();
    await expect(bursts(page).first()).toHaveAttribute("data-material", "gold");
    await expect(bursts(page)).toHaveCount(0, { timeout: 8000 });
    // ... Ziehen per Finger sortiert und feiert nicht.
    const box = await medal.boundingBox();
    const x = box.x + box.width / 2;
    const y = box.y + box.height / 2;
    // Ein Finger: down, ziehen, up - über CDP, wie es das Gerät schickt.
    const cdp = await page.context().newCDPSession(page);
    const touch = (type, points) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: points });
    await touch("touchStart", [{ x, y }]);
    for (let step = 1; step <= 8; step += 1) await touch("touchMove", [{ x, y: y - step * 14 }]);
    await touch("touchEnd", []);
    await page.waitForTimeout(1200);
    await expect(bursts(page)).toHaveCount(0);
    expect(saved.length).toBeGreaterThan(0);
  });
});

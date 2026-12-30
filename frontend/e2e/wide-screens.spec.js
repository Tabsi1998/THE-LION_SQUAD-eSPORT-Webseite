const { test, expect } = require("@playwright/test");

// Breitbild (#1247): auf großen Bildschirmen wachsen Turnierbaum und Galerie mit, alles andere bleibt schmal.
// - 1440 px: unverändert (Spalten 232 px, Album vier Fotos je Reihe).
// - 1920 px: das Album zeigt sechs Fotos je Reihe.
// - 2560 px: ein Baum mit vier Runden füllt mindestens 70 % der Breite.
// Alle Antworten kommen aus dem Test (page.route), alle Namen sind erfunden. Bildschirmfotos hängen am Bericht.

const STAGE = "stage-wide";
const NAMES = ["NeonFalke", "Sturmlicht", "Pixelwolf", "Kometa", "Nachtfuchs", "Glutherz", "Eisblitz", "Funkenflug",
  "Schattenluchs", "Donnerhall", "Silberpfeil", "Feuervogel", "Mondkralle", "Wirbelsturm", "Sternjäger", "Nordwind"];

/** K.-o. mit 16 Plätzen, vier Runden (8, 4, 2, 1 Spiele), Runde 1 schon belegt. */
function singleElimination16() {
  const registrations = NAMES.map((name, index) => ({ id: `r${index + 1}`, status: "checked_in", display_name: name, ingame_name: name, seed: index + 1 }));
  const counts = [8, 4, 2, 1];
  const labels = ["Achtelfinale", "Viertelfinale", "Halbfinale", "Finale"];
  const matches = [];
  let order = 0;
  counts.forEach((count, roundIndex) => {
    for (let i = 0; i < count; i += 1) {
      order += 1;
      const round = roundIndex + 1;
      const id = `m${round}-${i + 1}`;
      const next = roundIndex + 1 < counts.length ? `m${round + 1}-${Math.floor(i / 2) + 1}` : null;
      const slots = [1, 2].map((slot) => (round === 1
        ? { slot, source: { type: "seed", seed: i * 2 + slot }, registration_id: `r${i * 2 + slot}`, seed: i * 2 + slot, status: "filled" }
        : { slot, source: { type: "rank", flow: "W", match_key: `m${round - 1}-${i * 2 + slot}`, rank: 1 }, registration_id: null, seed: null, status: "pending" }));
      matches.push({
        id, stage_id: STAGE, stage_number: 1, stage_type: "single_elimination", match_type: "duel", match_key: id,
        section: "WB", round, round_name: `Runde ${round}`, round_label: labels[roundIndex], order, slots, results: [],
        advancement: next ? [{ flow: "W", rank: 1, to_match_key: next, to_match_id: next, to_slot: (i % 2) + 1 }] : [],
        settings: { min_players: 2, match_size: 2, qualifiers_per_match: 1, score_type: "points" },
        status: round === 1 ? "ready" : "pending", scheduled_at: null, station_id: null,
      });
    }
  });
  const tournament = { id: "t-wide", slug: "breitbild-cup", title: "Breitbild-Cup", format: "single_elim", status: "live", visibility: "public", max_participants: 16, team_mode: "solo", best_of: 1 };
  return { tournament, registrations, stages: [{ id: STAGE, number: 1, status: "ready", stage_type: "single_elimination", match_type: "duel", name: "Turnierbaum" }], matches_v2: matches };
}

const TINY_WEBP = Buffer.from("UklGRjIAAABXRUJQVlA4ICYAAACyAgCdASoBAAEALmk0mk0iIiIiIgBoSygABc6zbAAA/vuUAAAAAA==", "base64");
const ALBUM = {
  id: "a-wide", slug: "breitbild-album", title: "Breitbild-Album", description: "", published: true, visibility: "public", sections: [],
  photos: Array.from({ length: 18 }, (_, index) => ({
    id: `p${index + 1}`, media_type: "image", source_type: "upload", image_url: `/api/static/uploads/foto-${index + 1}.webp`,
    thumbnail_url: `/api/static/uploads/foto-${index + 1}.webp`, caption: "", order_index: index + 1, width: 1600, height: 1000,
  })),
};

async function mockApi(page) {
  const data = singleElimination16();
  const json = (body, status = 200) => (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  // Alles andere scheitert wie ohne Backend (wie layout-widths.spec.js) - ein pauschales „[]“ ließe Aufrufe
  // stolpern, die ein Objekt erwarten.
  await page.route("**/api/**", (route) => route.abort());
  await page.route("**/api/auth/me", json({}, 401));
  await page.route("**/api/settings/public", json({ club_name: "THE LION SQUAD" }));
  await page.route(`**/api/tournaments/${data.tournament.slug}`, json(data.tournament));
  await page.route(`**/api/tournaments/${data.tournament.id}/bracket**`, json(data));
  await page.route(`**/api/gallery/${ALBUM.slug}`, json(ALBUM));
  await page.route("**/api/static/uploads/**", (route) => route.fulfill({ contentType: "image/webp", body: TINY_WEBP }));
  return data.tournament;
}

test.describe("Breitbild: Turnierbaum und Galerie wachsen mit", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "Breiten werden hier selbst gesetzt");
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
  });

  for (const width of [1440, 1920, 2560]) {
    test(`Turnierbaum mit vier Runden bei ${width} px`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: 1200 });
      await page.goto("/tournaments/breitbild-cup/bracket");
      const tree = page.getByTestId("bracket-tree");
      await expect(tree).toBeVisible();
      await expect(page.locator("[data-testid='bracket-round-title']")).toHaveCount(4);
      const columns = await page.locator("[data-testid='bracket-round-title']").evaluateAll((nodes) => nodes.map((node) => node.parentElement.getBoundingClientRect().width));
      const content = await tree.locator("[data-bracket-cols]").boundingBox();
      if (width === 1440) {
        // Bei 1440 px ändert sich nichts: 4 × 232 px + 3 × 48 px Gasse.
        for (const column of columns) expect(Math.round(column)).toBe(232);
        expect(Math.round(content.width)).toBe(4 * 232 + 3 * 48);
      } else {
        for (const column of columns) {
          expect(column).toBeGreaterThan(232);
          expect(column).toBeLessThanOrEqual(420.5);
        }
      }
      if (width === 2560) expect(content.width, "der Baum füllt mindestens 70 % der Breite").toBeGreaterThanOrEqual(0.7 * width);
      // Er wächst nur so weit, wie Platz ist: kein Hinweis zum Scrollen, kein seitliches Scrollen der Seite.
      await expect(page.getByTestId("bracket-scroll-hint")).toHaveCount(0);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow).toBeLessThanOrEqual(2);
      await testInfo.attach(`turnierbaum-${width}.png`, { body: await page.screenshot({ fullPage: false }), contentType: "image/png" });
    });

    test(`Album bei ${width} px`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: 1200 });
      await page.goto(`/galerie/${ALBUM.slug}`);
      await expect(page.getByRole("heading", { name: ALBUM.title })).toBeVisible();
      await expect(page.getByTestId("gallery-photo-17")).toBeAttached();
      // Fotos je Reihe = Spalten des Rasters (CSS-Spalten: so viele verschiedene linke Kanten).
      const lefts = await page.locator("[data-testid^='gallery-photo-']").evaluateAll((nodes) => [...new Set(nodes.map((node) => Math.round(node.getBoundingClientRect().left)))]);
      expect(lefts.length).toBe(width >= 1920 ? 6 : 4);
      await testInfo.attach(`album-${width}.png`, { body: await page.screenshot({ fullPage: false }), contentType: "image/png" });
    });
  }
});

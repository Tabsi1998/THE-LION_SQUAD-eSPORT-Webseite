const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer } = require("./dokuBild");

// Doku-Bilder (#2733) der öffentlichen Referenzen (docs/handbuch/inhalte.md): die Übersicht „Erfolge & Referenzen“
// am PC und am Handy sowie die Vereinsplatzierungen im Mitgliederprofil. Die API ist nachgestellt, die Uhr steht auf
// Dienstag, 20. Oktober 2026 (Wiener Mittag). Nur erfundene Namen.

const NOW = new Date("2026-10-20T10:00:00Z");
const KRALLE = { profile_id: "p1", display_name: "Kralle", profile_url: "/members/kralle" };
const PIA = { profile_id: "p2", display_name: "PiaFunkel", profile_url: "/members/piafunkel" };
const KAI = { profile_id: "p3", display_name: "KaiFunke" };
const JON = { profile_id: "p4", display_name: "JonWirbel" };
const TOM = { profile_id: "p5", display_name: "TomSeiler" };

// ---------------------------------------------------------------- Übersicht

const RUNNING = {
  today: "2026-10-20",
  items: [
    {
      lineage: { title: "Probe Masters Serie", slug: "probe-masters", kind: "series", label: null, game_name: "TFT" }, game: { name: "TFT", short_name: "TFT" },
      series: { season: "Saison 3", tier: null, title: null, season_slug: "saison-3" }, progress: { total: 5, scored: 2 },
      next: { code: "R3", title: null, club_day: "2026-10-20", time: "20:00", state: "today" }, today: true, club: { rank: 5, of: 12 },
    },
    {
      lineage: { title: "Probe Liga Call of Duty", slug: "probe-liga-cod", kind: "team_league", label: "4vs4", game_name: "COD" }, game: { name: "COD", short_name: "COD" },
      series: { season: "2026", tier: "Division 2", title: null, season_slug: "2026-division-2" }, progress: { total: 7, scored: 3 },
      next: { code: "ST4", title: null, club_day: "2026-10-22", time: null, state: "planned" }, today: false, club: { rank: 3, of: 8 },
    },
    {
      lineage: { title: "Probe Racing F1", slug: "probe-racing", kind: "racing", label: "F1", game_name: "F1 25" }, game: { name: "F1 25", short_name: "F1" },
      series: { season: "2026", tier: "Liga 1", title: null, season_slug: "2026-liga-1" }, progress: { total: 10, scored: 6 },
      next: { code: "R7", title: null, club_day: "2026-10-23", time: "20:00", state: "planned" }, today: false, club: { rank: 2, of: 8 },
    },
  ],
};

const LINEAGES = {
  items: [
    {
      lineage: { title: "Probe Racing F1", slug: "probe-racing", kind: "racing", label: "F1", organizer: "Probe Racing", game_name: "F1 25" }, game: null,
      seasons: [
        { season: "2024", tier: "Liga 2", season_slug: "2024-liga-2", status: "completed", club: { rank: 4, of: 6 }, reference_ids: [] },
        { season: "2025", tier: "Liga 2", season_slug: "2025-liga-2", status: "completed", season_result: "promoted", club: { rank: 1, of: 6 }, reference_ids: ["r-champion"] },
        { season: "2026", tier: "Liga 1", season_slug: "2026-liga-1", status: "active", club: { rank: 2, of: 8 }, reference_ids: [] },
      ],
    },
    {
      lineage: { title: "Probe Masters Serie", slug: "probe-masters", kind: "series", organizer: "Probe Masters", game_name: "TFT" }, game: null,
      seasons: [
        { season: "Saison 1", tier: null, season_slug: "saison-1", status: "completed", club: { rank: 9, of: 12 }, reference_ids: [] },
        { season: "Saison 2", tier: null, season_slug: "saison-2", status: "completed", club: { rank: 5, of: 12 }, reference_ids: [] },
        { season: "Saison 3", tier: null, season_slug: "saison-3", status: "active", club: { rank: 5, of: 12 }, reference_ids: [] },
      ],
    },
    {
      lineage: { title: "Probe Liga Call of Duty", slug: "probe-liga-cod", kind: "team_league", label: "4vs4", organizer: "Probe Verband", game_name: "COD" }, game: null,
      seasons: [
        { season: "2025", tier: "Division 3", season_slug: "2025-division-3", status: "completed", season_result: "promoted", club: { rank: 2, of: 8 }, reference_ids: [] },
        { season: "2026", tier: "Division 2", season_slug: "2026-division-2", status: "active", club: { rank: 3, of: 8 }, reference_ids: [] },
      ],
    },
  ],
};

const solo = (person, placement, extra = {}) => ({ id: `e-${person.profile_id}-${placement}`, kind: "solo", placement, lineup_members: [person], lineup: [], member_profile_ids: [person.profile_id], ...extra });
const team = (name, people, placement, extra = {}) => ({ id: `e-${name}-${placement}`, kind: "team", team_name: name, placement, lineup_members: people, lineup: [], member_profile_ids: people.map((p) => p.profile_id), ...extra });
const ref = (id, title, game, start, entries, extra = {}) => {
  const best = Math.min(...entries.map((entry) => entry.placement || 99));
  return {
    id, title, display_title: title, game_name: game, game: { id: `g-${game}`, name: game }, start_date: start, status: "completed", visibility: "public",
    best_placement: best < 99 ? best : null, medal: best === 1 ? "gold" : best === 2 ? "silver" : best === 3 ? "bronze" : null, entries, ...extra,
  };
};

const REFERENCES = {
  items: [
    ref("r-spring", "Frühjahrs-Cup", "Mario Kart 8", "2026-03-14", [solo(PIA, 1, { participant_count: 32 }), solo(KRALLE, 4, { participant_count: 32 })]),
    ref("r-clash", "Winter Clash Finale", "Rocket League", "2026-02-07", [team("Lions Rocket", [KRALLE, JON], 2, { team_count: 16 })], { format: "Team 3v3" }),
    ref("r-champion", "Probe Racing F1 · Liga 2", "F1 25", "2025-12-05", [solo(KRALLE, 1, { participant_count: 6 })], { season: "2025", league: "Liga 2", organizer: "Probe Racing" }),
    ref("r-autumn", "Autumn Cup", "Mario Kart 8", "2025-10-11", [solo(PIA, 1), team("Lions Kart", [PIA, KRALLE], 5)]),
    ref("r-summer", "Sommer-Liga", "Mario Kart 8", "2025-06-07", [solo(KRALLE, 3)]),
    ref("r-showdown", "Spring Showdown", "Rocket League", "2025-04-05", [team("Lions Rocket", [KRALLE, JON, TOM], 7)], { format: "Team 3v3" }),
    ref("r-herbst", "Herbst-Turnier", "Mario Kart 8", "2024-11-09", [solo(KRALLE, 3)]),
    ref("r-community", "Community Cup", "Valorant", "2024-09-14", [team("Lions Five", [PIA, KAI, JON, TOM, KRALLE], 9)], { format: "Team 5v5" }),
    ref("r-founding", "Gründungsturnier der Lions Esports Akademie mit einem außergewöhnlich langen Namen", "Mario Kart 8", "2023-12-02",
      [team("Lions Duo", [PIA, KRALLE], 2)], { format: "Team 2v2" }),
  ],
  summary: { total: 9, entries: 11, podiums: 7, gold: 3, silver: 2, bronze: 2, games: 4 },
  showcase: { mode: "pinned", reference_id: "r-champion" },
};

async function uebersichtServer(page) {
  const json = await grundServer(page);
  await page.route("**/api/references", json(REFERENCES));
  await page.route("**/api/reference-series/public/running", json(RUNNING));
  await page.route("**/api/reference-series/public/lineages", json(LINEAGES));
}

/** Feste Leisten (Kopf beim Scrollen, Navigation unten am Handy) gehören nicht in den Ausschnitt. */
async function festeLeistenAus(page) {
  await page.evaluate(() => {
    for (const element of document.querySelectorAll("body *")) {
      const style = getComputedStyle(element);
      if (style.position === "fixed" || style.position === "sticky") element.style.visibility = "hidden";
    }
  });
}

test.describe("Doku-Bilder Referenzen: Übersicht", () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.clock.setFixedTime(NOW);
    // Mit fester Uhr bleibt das Hochzählen stehen - „Bewegung reduzieren“ zeigt sofort die Endwerte.
    await page.emulateMedia({ reducedMotion: "reduce" });
    await uebersichtServer(page);
  });

  test("Übersicht am PC: Ehrentafel, Läuft gerade, Vitrine mit Hauptkarte", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/references");
    await expect(page.getByTestId("references-honor")).toContainText("3");
    const today = page.getByTestId("running-card-probe-masters-saison-3");
    await expect(today.getByTestId("running-today-badge")).toBeVisible();
    await expect(page.getByTestId("running-card-probe-racing-2026-liga-1").getByTestId("running-progress-text")).toHaveText("6 von 10 Rennen gewertet");
    const showcase = page.getByTestId("references-showcase");
    await expect(showcase).toHaveAttribute("data-reference-id", "r-champion");
    await expect(showcase).toContainText("im Feld");
    await expect(page.getByTestId("references-series")).toBeVisible();
    await page.waitForTimeout(1200); // Einblenden und Balken fertig
    await festeLeistenAus(page);
    await page.setViewportSize({ width: 1440, height: 1750 });
    await page.evaluate(() => window.scrollTo(0, 0));
    await dokuBild(page, "docs/assets/referenzen/referenzen-uebersicht-breit.png");
  });

  test("Übersicht am Handy: dieselben Abschnitte untereinander", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    await page.goto("/references");
    await expect(page.getByTestId("references-honor")).toBeVisible();
    await expect(page.getByTestId("running-card-probe-masters-saison-3").getByTestId("running-today-badge")).toBeVisible();
    await expect(page.getByTestId("references-showcase")).toHaveAttribute("data-reference-id", "r-champion");
    await page.waitForTimeout(1200);
    await festeLeistenAus(page);
    await page.setViewportSize({ width: 360, height: 1500 });
    await page.evaluate(() => window.scrollTo(0, 0));
    await dokuBild(page, "docs/assets/referenzen/referenzen-uebersicht-handy.png");
  });
});

// ---------------------------------------------------------------- Mitgliederprofil

const own = (item, profileId) => ({ ...item, member_entry: item.entries.find((entry) => entry.member_profile_ids.includes(profileId)) });
const lineup = [PIA, KAI, JON, TOM];

const PROFIL_REFS = [
  ref("m-lan", "LAN-Cup Innsbruck Herbst 2026 – S&D 4vs4", "Call of Duty: Black Ops 7", "2026-04-11", [team("THE LION SQUAD – eSPORTS", lineup, 1, { team_count: 16 })],
    { format: "S&D 4vs4", platforms: ["Alle Plattformen"], mode: "offline", external_url: "https://cup.example/lan-herbst" }),
  ref("m-racing-26", "Lion Racing Cup · Division 1 · 2026", "F1 25", "2026-02-01", [solo(PIA, 3, { participant_count: 18 })], { season: "2026", league: "Division 1" }),
  ref("m-kart", "Kartwerk Sommer-Liga", "Mario Kart 8 Deluxe", "2025-06-01", [solo(PIA, 2, { participant_count: 14 })]),
  ref("m-racing-25", "Lion Racing Cup · Division 2 · 2025", "F1 25", "2025-02-02", [solo(PIA, 3, { participant_count: 20 })], { season: "2025", league: "Division 2" }),
  ref("m-open", "Probe Open Cup #11 – 4vs4", "Call of Duty: Black Ops 6", "2024-11-09", [team("THE LION SQUAD – eSPORTS", lineup, 5, { team_count: 24 })]),
  ref("m-ranked", "Ranked Night #2", "Call of Duty: Black Ops 6", "2024-09-20", [team("THE LION SQUAD – eSPORTS", lineup, 7, { team_count: 12 })]),
];

const PROFIL = {
  id: "p2", slug: "piafunkel", display_name: "PiaFunkel", gamertag: "PiaFunkel", bio: "",
  references: PROFIL_REFS.map((item) => own(item, "p2")),
  reference_stats: { total: 6, gold: 1, silver: 1, bronze: 2, podiums: 4, solo: 3, team: 3 },
};

const PROFIL_LINEAGES = {
  items: [{
    lineage: { title: "Lion Racing Cup", slug: "lion-racing-cup", kind: "racing", organizer: "Probe Racing", tier_order: ["Division 1", "Division 2"] }, game: null,
    seasons: [
      { season: "2025", tier: "Division 2", season_slug: "2025-division-2", status: "completed", season_result: "promoted", club: { rank: 3, of: 20 }, reference_ids: ["m-racing-25"] },
      { season: "2026", tier: "Division 1", season_slug: "2026-division-1", status: "active", club: { rank: 3, of: 18 }, reference_ids: ["m-racing-26"] },
    ],
  }],
};

test.describe("Doku-Bilder Referenzen: Mitgliederprofil", () => {
  for (const [name, width] of [["breit", 1440], ["handy", 390]]) {
    test(`Vereinsplatzierungen im Profil (${name})`, async ({ page }, testInfo) => {
      test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
      await page.clock.setFixedTime(NOW);
      await page.emulateMedia({ reducedMotion: "reduce" });
      const json = await grundServer(page);
      await page.route("**/api/membership/profiles/piafunkel", json(PROFIL));
      await page.route("**/api/reference-series/public/lineages", json(PROFIL_LINEAGES));
      await page.route("**/api/references", json({ items: PROFIL_REFS, summary: {} }));
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/members/piafunkel");
      const section = page.getByTestId("member-references");
      await section.scrollIntoViewIfNeeded();
      await expect(section).toContainText("Vereinsplatzierungen");
      await expect(page.getByTestId("member-reference-medal-gold")).toContainText("1");
      await expect(page.getByTestId("member-path-lion-racing-cup").getByTestId("member-path-step")).toHaveCount(2);
      await expect(page.getByTestId("member-reference-row-m-lan")).toHaveAttribute("aria-expanded", "true");
      await expect(page.getByTestId("member-references-year-2024")).toContainText("2 Teilnahmen");
      await page.waitForTimeout(800);
      await festeLeistenAus(page);
      await dokuBild(section, `docs/assets/referenzen/referenzen-mitgliederprofil-${name}.png`);
    });
  }
});

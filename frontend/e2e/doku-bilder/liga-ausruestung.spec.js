const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const { test, expect } = require("@playwright/test");
const { dokuBild, grundServer, handyLayoutFehler } = require("./dokuBild");

// Doku-Bilder Ausrüstung und Sperrliste (#2733) für docs/handbuch/liga.md: Bibliothek eines Spiels (PC, Handy, mit Unterkategorien),
// Sperrliste der Season (Klassen, Aufsätze je Waffe, Handy), Sperrliste auf der Ligaseite und die Tabelle der erlaubten Ausrüstung im
// Regelwerk. Daten wie in e2e/ausruestung-*.spec.js, nur erfundene Namen. Nicht hier: das PDF des Regelwerks und das Rankingbanner -
// beide zeichnet der Server.

const ADMIN = { id: "admin-1", username: "leitung", display_name: "Leitung", role: "superadmin", areas: ["tournaments", "leagues"], mfa_enabled: true, auth_mfa_verified: true };
const LONG = "mit einem wirklich sehr langen Namen, der nirgends hineinpasst";
const IMG = (name) => `/api/static/uploads/${name}.png`;
const fixture = (name) => JSON.parse(fs.readFileSync(path.join(__dirname, "..", "fixtures", name), "utf8"));
const SEASON = {
  id: "s1", league_id: "l1", number: 1, name: "Season 1", slug: "season-1", start_date: "2026-11-09T23:00:00+00:00", weeks_total: 10,
  matchday_days: 7, default_match_weekday: 6, default_match_time: "20:00", round_robin_legs: 1, max_staffel_size: 8, best_of: 3,
  team_size: 4, min_squad_size: 3, game_mode_order: [], scoring_rules: { match_points: { win: 3, draw: 1, loss: 0 }, table_tiebreakers: [] },
  result_confirm_hours: 48, lineup_amend_hours: 48, rules_text: "", visibility: "members", status: "active", blocked_periods: [],
};
const seasonPage = (game) => ({
  capabilities: ["manage", "season", "rules"], league: { id: "l1", name: "Probe-Liga", slug: "probe-liga" }, season: SEASON, game,
  calendar: { weeks: [], blocked_weeks: [], active_weeks: 10, max_teams_per_staffel: 8, rounds_needed: 7, end_date: "2027-01-18T22:59:59+00:00" },
  library: [], map_pool: null, divisions: [],
});
const publicSeason = (extra) => ({
  league: { id: "l1", slug: "probe-liga", name: "Probe-Liga", game: { name: "Probe Shooter" } },
  season: { id: "s1", name: "Season 1", slug: "season-1", start_date: "2026-11-09T23:00:00+00:00", end_date: "2027-01-18T22:59:59+00:00", matchday_days: 7,
    default_match_weekday: 6, default_match_time: "20:00", best_of: 3, team_size: 4, match_points: { win: 3, draw: 1, loss: 0 }, blocked_periods: [] },
  look: {}, prizes: [], map_pool: null, divisions: [], rules: null, application: null, loadout_bans: null, ...extra,
});

// --- Bibliothek mit vielen Einträgen (wie ausruestung-sperrliste.spec.js) ---
const MODES = [{ mode: "stellung", label: "Stellung", status: "active" }, { mode: "suchen", label: "Suchen & Zerstören", status: "active" }];
const GAME = { id: "g1", name: "Probe Shooter", slug: "probe-shooter", kind: "standalone", match_modes: MODES, player_id_fields: [] };
const VIEL_CATEGORIES = [
  { key: "waffen", label: "Waffen", role: "weapon", count: 24 },
  { key: "aufsaetze", label: "Aufsätze", role: "attachment", count: 30 },
  { key: "perks", label: "Perks und Ausrüstung mit langem Kategorienamen", role: "item", count: 12 },
];
const VIEL_ITEMS = [
  ...Array.from({ length: 24 }, (_, index) => ({ id: `w${index}`, category: "waffen", name: index === 3 ? `Blitz ${LONG}` : `Waffe ${index + 1}`,
    image_url: null, status: index === 5 ? "inactive" : "active", in_lists: index < 2 ? 1 : 0, weapon_ids: [] })),
  ...Array.from({ length: 30 }, (_, index) => ({ id: `a${index}`, category: "aufsaetze", name: index === 0 ? `Rotpunkt ${LONG}` : `Aufsatz ${index + 1}`,
    image_url: null, status: "active", in_lists: 0, weapon_ids: index === 29 ? [] : [...new Set([`w${index % 4}`, "w1"])] })),
  ...Array.from({ length: 12 }, (_, index) => ({ id: `p${index}`, category: "perks", name: `Perk ${index + 1}`, image_url: null,
    status: index === 11 ? "archived" : "active", in_lists: 0, weapon_ids: [] })),
];
const VIEL_LIBRARY = { game: { id: "g1", name: "Probe Shooter", slug: "probe-shooter", modes: MODES }, categories: VIEL_CATEGORIES, items: VIEL_ITEMS, limit: 1000,
  categories_limit: 20, suggested_categories: [], attachments_without_weapon: [{ id: "a29", name: "Aufsatz 30" }] };
const VIEL_LIST = {
  id: "v1", version: 1, saved_at: "2026-11-01T10:00:00+00:00", stale: false, outdated_item_ids: [], origin: "league_season",
  entries: [
    { kind: "item", item_id: "w3", name: `Blitz ${LONG}`, category: "waffen", category_label: "Waffen", role: "weapon", image_url: null, modes: [], mode_labels: [], attachments: [] },
    { kind: "item", item_id: "p0", name: "Perk 1", category: "perks", category_label: VIEL_CATEGORIES[2].label, role: "item", image_url: null, modes: ["suchen"],
      mode_labels: ["Suchen & Zerstören"], attachments: [] },
    { kind: "attachments", item_id: "w1", name: "Waffe 2", category: "waffen", category_label: "Waffen", role: "weapon", image_url: null, modes: [], mode_labels: [],
      attachments: [{ item_id: "a0", name: `Rotpunkt ${LONG}`, image_url: null }, { item_id: "a3", name: "Aufsatz 4", image_url: null }] },
  ],
};
const VIEL = {
  "/games/g1/equipment": VIEL_LIBRARY,
  "/admin/leagues/seasons/s1": seasonPage(VIEL_LIBRARY.game),
  "/admin/leagues/seasons/s1/loadout-bans": {
    capabilities: ["season"], game: VIEL_LIBRARY.game, categories: VIEL_CATEGORIES,
    library: VIEL_ITEMS.filter((row) => row.status !== "archived").map(({ id, category, name, image_url, weapon_ids, status }) => ({ id, category, name, image_url, weapon_ids, status })),
    list: VIEL_LIST, versions: [{ id: "v1", version: 1, entries: 3, cleared: false, saved_at: "2026-11-01T10:00:00+00:00" }],
    rules: { uses_block: true, outdated: true, version: 2, admin_url: "/admin/leagues/rules/league_season/s1" }, staffeln: 2,
  },
  "/leagues/probe-liga/season-1": publicSeason({ loadout_bans: VIEL_LIST }),
};

// --- Unterkategorien (wie ausruestung-unterkategorien.spec.js) ---
const SUBS = [
  { key: "sturm", label: "Sturmgewehr", icon_url: IMG("klasse-sturm") },
  { key: "schrot", label: "Schrotflinte", icon_url: IMG("klasse-schrot") },
  { key: "pistole", label: `Pistole ${LONG}`, icon_url: null },
  { key: "werfer", label: "Raketenwerfer", icon_url: null },
];
const UK_CATEGORIES = [
  { key: "waffen", label: "Waffen", role: "weapon", count: 9, subcategories: SUBS },
  { key: "aufsaetze", label: "Aufsätze", role: "attachment", count: 3, subcategories: [{ key: "optik", label: "Optik", icon_url: null }] },
  { key: "perks", label: "Perks", role: "item", count: 2, subcategories: [] },
];
const item = (id, category, name, extra = {}) => ({ id, category, name, image_url: IMG(`bild-${id}`), status: "active", in_lists: 0, weapon_ids: [],
  weapon_class_ids: [], subcategory: null, ...extra });
const UK_ITEMS = [
  item("w1", "waffen", "Blitz 9", { subcategory: "sturm", in_lists: 1 }), item("w2", "waffen", "Donner 4", { subcategory: "sturm" }),
  item("w3", "waffen", `Kar ${LONG}`, { subcategory: "sturm", image_url: null }),
  item("s1", "waffen", "Hagel", { subcategory: "schrot" }), item("s2", "waffen", "Bö", { subcategory: "schrot" }), item("s3", "waffen", "Sturm 12", { subcategory: "schrot" }),
  item("p1", "waffen", "Funke", { subcategory: "pistole" }), item("o1", "waffen", "Ohne Klasse"), item("o2", "waffen", "Noch eine ohne"),
  item("a1", "aufsaetze", "Rotpunkt", { subcategory: "optik", weapon_class_ids: ["sturm"] }), item("a2", "aufsaetze", "Griff", { weapon_ids: ["w1"] }),
  item("a3", "aufsaetze", "Kompensator"), item("k1", "perks", "Leise Sohlen"), item("k2", "perks", "Kaltblut"),
];
const UK_LIBRARY = { game: { id: "g1", name: "Probe Shooter", slug: "probe-shooter", modes: MODES }, categories: UK_CATEGORIES, items: UK_ITEMS, limit: 1000,
  categories_limit: 20, subcategories_limit: 30, subcategory_counts: { sturm: 3, schrot: 3, pistole: 1, optik: 1 }, suggested_categories: [],
  suggested_subcategories: { weapon: ["Sturmgewehr", "Schrotflinte", "Pistole", "Raketenwerfer"], attachment: ["Optik"], item: [] },
  attachments_without_weapon: [{ id: "a3", name: "Kompensator" }] };
const ukById = (id) => UK_ITEMS.find((row) => row.id === id);
const ukSnap = (row, extra = {}) => ({ kind: "item", item_id: row.id, name: row.name, category: row.category, category_label: "Waffen", role: "weapon",
  image_url: row.image_url, subcategory: row.subcategory, subcategory_label: SUBS.find((s) => s.key === row.subcategory)?.label || null,
  subcategory_icon_url: SUBS.find((s) => s.key === row.subcategory)?.icon_url || null, modes: [], mode_labels: [], attachments: [], ...extra });
const UK_LIST = {
  id: "v3", version: 3, saved_at: "2026-11-04T10:00:00+00:00", stale: false, outdated_item_ids: [], origin: "league_season",
  class_new_items: [{ subcategory: "schrot", label: "Schrotflinte", names: ["Sturm 12"] }],
  entries: [
    ukSnap(ukById("o1"), { mode_labels: ["Suchen & Zerstören"], modes: ["suchen"] }),
    { kind: "class", item_id: null, name: "Schrotflinte", category: "waffen", category_label: "Waffen", role: "weapon", subcategory: "schrot", subcategory_label: "Schrotflinte",
      subcategory_icon_url: null, image_url: IMG("klasse-schrot"), modes: [], mode_labels: [], attachments: [],
      items: ["s2", "s1", "s3"].map((id) => ({ item_id: id, name: ukById(id).name, image_url: ukById(id).image_url })) },
    ukSnap(ukById("w1")),
    ukSnap(ukById("w3"), { modes: ["suchen"], mode_labels: ["Suchen & Zerstören"] }),
    { ...ukSnap(ukById("w2")), kind: "attachments", attachments: [{ item_id: "a1", name: "Rotpunkt", image_url: null }] },
  ],
};
const UNTERKATEGORIEN = {
  "/games/g1/equipment": UK_LIBRARY,
  "/admin/leagues/seasons/s1": seasonPage(UK_LIBRARY.game),
  "/admin/leagues/seasons/s1/loadout-bans": {
    capabilities: ["season"], game: UK_LIBRARY.game, categories: UK_CATEGORIES.map(({ count, ...row }) => row),
    library: UK_ITEMS.map(({ id, category, subcategory, name, image_url, weapon_ids, weapon_class_ids, status }) => ({ id, category, subcategory, name, image_url,
      weapon_ids, weapon_class_ids, status })),
    list: UK_LIST, versions: [{ id: "v3", version: 3, entries: 5, cleared: false, saved_at: "2026-11-04T10:00:00+00:00" }],
    rules: { uses_block: true, outdated: false, version: 2, admin_url: "/admin/leagues/rules/league_season/s1" }, staffeln: 1,
  },
};

// --- Aufsätze je Waffe (wie ausruestung-je-waffe.spec.js) ---
const MODES3 = [...MODES, { mode: "kapern", label: "Kapern", status: "active" }];
const JW_CATEGORIES = [
  { key: "waffen", label: "Waffen", role: "weapon", subcategories: [{ key: "sturm", label: "Sturmgewehr", icon_url: IMG("klasse-sturm") },
    { key: "schrot", label: "Schrotflinte", icon_url: IMG("klasse-schrot") }, { key: "pistole", label: `Pistole ${LONG}`, icon_url: null }] },
  { key: "aufsaetze", label: "Aufsätze", role: "attachment", subcategories: [{ key: "muendung", label: "Mündung", icon_url: IMG("klasse-muendung") },
    { key: "optik", label: "Optik", icon_url: IMG("klasse-optik") }] },
  { key: "perks", label: "Perks", role: "item", subcategories: [] },
];
const JW_LIBRARY = [
  item("w1", "waffen", "Blitz 9", { subcategory: "sturm" }),
  item("w2", "waffen", "Donner 4", { subcategory: "sturm", note: "Nur in Ranked-Spielen erlaubt, Ausnahmen klärt die Liga-Leitung" }),
  item("w3", "waffen", `Kar ${LONG}`, { subcategory: "sturm", image_url: null }),
  item("s1", "waffen", "Hagel", { subcategory: "schrot" }), item("s2", "waffen", "Bö", { subcategory: "schrot" }),
  item("p1", "waffen", "Funke", { subcategory: "pistole" }), item("o1", "waffen", "Ohne Klasse"),
  item("a1", "aufsaetze", "Rotpunkt", { subcategory: "optik", weapon_class_ids: ["sturm"], note: `Erst ab Season 2 ${LONG} und ohne Leerzeichen-Lücken` }),
  item("a4", "aufsaetze", "Holo", { subcategory: "optik", weapon_class_ids: ["sturm"] }),
  item("a5", "aufsaetze", "Schalldämpfer", { subcategory: "muendung", weapon_class_ids: ["sturm"], weapon_ids: ["p1"] }),
  item("a6", "aufsaetze", "Kompensator", { subcategory: "muendung", weapon_class_ids: ["sturm"] }),
  item("a2", "aufsaetze", "Griff", { weapon_ids: ["w1"] }), item("k1", "perks", "Leise Sohlen"), item("k2", "perks", "Kaltblut"),
];
const jwById = (id) => JW_LIBRARY.find((row) => row.id === id);
const jwSnap = (id, modes = [], extra = {}) => ({ kind: "item", item_id: id, name: jwById(id).name, category: jwById(id).category, image_url: jwById(id).image_url,
  subcategory: jwById(id).subcategory, modes, mode_labels: modes.map((key) => MODES3.find((mode) => mode.mode === key).label), attachments: [], ...extra });
const JW_LIST = {
  id: "v2", version: 2, saved_at: "2026-11-04T10:00:00+00:00", stale: false, outdated_item_ids: [], origin: "league_season", class_new_items: [],
  entries: [
    { kind: "class", item_id: null, name: "Schrotflinte", category: "waffen", subcategory: "schrot", subcategory_label: "Schrotflinte", image_url: IMG("klasse-schrot"),
      modes: [], mode_labels: [], attachments: [], items: [{ item_id: "s2", name: "Bö", image_url: null }, { item_id: "s1", name: "Hagel", image_url: null }] },
    jwSnap("w3", ["stellung", "kapern"]), jwSnap("o1", ["suchen"]), jwSnap("a6"),
    jwSnap("w2", [], { kind: "attachments", attachments: [{ item_id: "a1", name: "Rotpunkt", image_url: null },
      { item_id: "a4", name: "Holo", image_url: null, modes: ["stellung", "kapern"], mode_labels: ["Stellung", "Kapern"] }] }),
  ],
};
const JW_GAME = { id: "g1", name: "Probe Shooter", slug: "probe-shooter", modes: MODES3 };
const JE_WAFFE = {
  "/admin/leagues/seasons/s1": seasonPage(JW_GAME),
  "/admin/leagues/seasons/s1/loadout-bans": {
    capabilities: ["season"], game: JW_GAME, categories: JW_CATEGORIES, library: JW_LIBRARY, list: JW_LIST,
    versions: [{ id: "v2", version: 2, entries: 5, cleared: false, saved_at: "2026-11-04T10:00:00+00:00" }],
    rules: { uses_block: true, outdated: false, version: 2, admin_url: "/admin/leagues/rules/league_season/s1" }, staffeln: 1,
  },
};

// --- Regelwerk mit Tabelle je Kategorie (wie ausruestung-tabelle.spec.js) ---
const TABELLE = fixture("allowed-tabelle.json");
const V3 = { id: "r3", scope: "league_season", version: 3, label: "Version 3", title: "Regelwerk", valid_from: "2026-11-05", published_at: "2026-11-05T10:00:00+00:00",
  change_reason: "Tabelle je Kategorie", is_current: true, pdf_url: "/api/league-rules/seasons/probe-liga/season-1/versions/r3/pdf" };
const REGELWERK = {
  "/leagues/probe-liga/season-1": publicSeason({ allowed_equipment: TABELLE.allowed }),
  "/league-rules/seasons/probe-liga/season-1": {
    league: { slug: "probe-liga", name: "Probe-Liga" }, season: { id: "s1", slug: "season-1", name: "Season 1", number: 1, status: "active" }, look: {}, public: true,
    source: "rules", version: V3, versions: [V3], upcoming: null, seasons: [], fallback_text: null, consent: null, changes: null,
    sections: [
      { anchor: "einleitung", title: null, level: 0, kind: "main", body_md: "Vorwort der Probe-Liga.", mark: null },
      { anchor: "anlage-a", title: "Anlage A: Erlaubte Ausrüstung", level: 1, kind: "annex", body_md: TABELLE.block_md, mark: null },
    ],
  },
};

/** Ein erfundenes Bild als echtes PNG (zwei Farbflächen) - damit Karten und Symbole etwas zeigen. */
function png(width, height, color) {
  const rows = [];
  for (let y = 0; y < height; y += 1) {
    const row = Buffer.alloc(1 + width * 3);
    for (let x = 0; x < width; x += 1) row.set(x < width * 0.6 ? color : [24, 24, 28], 1 + x * 3);
    rows.push(row);
  }
  const chunk = (type, data) => {
    const length = Buffer.alloc(4);
    length.writeUInt32BE(data.length);
    const typed = Buffer.concat([Buffer.from(type), data]);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(zlib.crc32(typed));
    return Buffer.concat([length, typed, crc]);
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header.set([8, 2, 0, 0, 0], 8);
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", header), chunk("IDAT", zlib.deflateSync(Buffer.concat(rows))), chunk("IEND", Buffer.alloc(0))]);
}
const PICTURE = png(160, 90, [35, 170, 225]);
const SMALL = png(160, 90, [126, 226, 168]);
const ICON = png(32, 32, [255, 159, 10]);

/** Grundserver plus die Antworten einer Szene (`answers`: Pfad ohne /api → JSON), Bilder als erfundene PNGs. */
async function server(page, answers, user = ADMIN) {
  await grundServer(page, user);
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (url.startsWith("/static/uploads/")) {
      return route.fulfill({ status: 200, contentType: "image/png", body: url.includes("klasse") ? ICON : url.includes("bild-a") ? SMALL : PICTURE });
    }
    if (url.startsWith("/changes")) return route.abort();
    if (url === "/auth/me") return user ? json(user) : route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Nicht angemeldet" }) });
    if (request.method() !== "GET") return json({ ok: true });
    if (url === "/games/g1") return json(GAME);
    if (url === "/games") return json([GAME]);
    if (url === "/games/g1/usage") return json({ total: 0, text: "", counts: {}, modes: {} });
    if (url.startsWith("/league-rules/seasons/probe-liga/season-1") && answers["/league-rules/seasons/probe-liga/season-1"]) {
      return json(answers["/league-rules/seasons/probe-liga/season-1"]);
    }
    if (answers[url]) return json(answers[url]);
    const objects = ["/settings/public", "/home/about", "/chats/unread", "/seasonal/active", "/friends"];
    return json(objects.includes(url) ? {} : []);
  });
}

/** Feste Leisten (Kopf, Navigation am Handy) liegen sonst über einem Ausschnitt. */
async function festeLeistenAus(page) {
  await page.evaluate(() => {
    for (const node of document.querySelectorAll("body *")) {
      if (["fixed", "sticky"].includes(getComputedStyle(node).position)) node.style.visibility = "hidden";
    }
  });
}

test.describe("Doku-Bilder: Ausrüstung und Sperrliste", () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "chromium", "Bilder nur einmal");
    await page.emulateMedia({ reducedMotion: "reduce" });
  });

  for (const [width, height, datei] of [[1440, 900, "ausruestung-bibliothek"], [390, 844, "ausruestung-bibliothek-handy"]]) {
    test(`Bibliothek zugeklappt (${width} px)`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await server(page, VIEL);
      await page.goto("/admin/games/g1#ausruestung");
      await expect(page.getByTestId("game-page-title")).toHaveText("Probe Shooter");
      await expect(page.getByTestId("equipment-fold-waffen")).toHaveAttribute("aria-expanded", "false");
      await expect(page.getByTestId("equipment-count-waffen")).toHaveText("Waffe · 24 Einträge");
      await expect(page.getByTestId("equipment-without-weapon")).toContainText("Aufsatz 30");
      await dokuBild(page, `docs/assets/liga/${datei}.png`);
    });
  }

  test("Bibliothek mit Unterkategorien aufgeklappt (1440 px)", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await server(page, UNTERKATEGORIEN);
    await page.goto("/admin/games/g1#ausruestung");
    await page.getByTestId("equipment-open-all").click();
    const weapons = page.getByTestId("equipment-group-waffen");
    await expect(weapons.getByTestId("equipment-sub-ohne")).toContainText("Ohne Unterkategorie");
    await expect(weapons.getByTestId("equipment-sub-sturm").getByTestId("equipment-sub-count")).toHaveText("3");
    await expect(page.getByTestId("equipment-row-o1")).toBeVisible();
    await dokuBild(page, "docs/assets/liga/ausruestung-unterkategorien.png");
  });

  test("Sperrliste der Season: Klassen aufgeklappt, Schrotflinte ganz gesperrt (1440 px)", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await server(page, UNTERKATEGORIEN);
    await page.goto("/admin/leagues/seasons/s1#sperrliste");
    const panel = page.getByTestId("season-bans");
    await panel.getByTestId("season-bans-fold-waffen").click();
    await panel.getByTestId("season-bans-open-all").click();
    await expect(panel.getByTestId("season-bans-class-schrot-toggle")).toBeChecked();
    await expect(panel.getByTestId("season-bans-via-class-s1")).toHaveText("Mit der ganzen Klasse gesperrt");
    await panel.getByTestId("season-bans-group-waffen").evaluate((node) => node.scrollIntoView({ block: "start" }));
    await dokuBild(page, "docs/assets/liga/sperrliste-klassen.png");
  });

  test("Sperrliste der Season: Aufsätze an einer Waffe (1440 px)", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await server(page, JE_WAFFE);
    await page.goto("/admin/leagues/seasons/s1#sperrliste");
    const panel = page.getByTestId("season-bans");
    await panel.getByTestId("season-bans-fold-waffen").click();
    await panel.getByTestId("season-bans-class-sturm-fold").click();
    await expect(panel.getByTestId("season-bans-open-w2")).toHaveText("4 Aufsätze · 3 gesperrt");
    await panel.getByTestId("season-bans-open-w2").click();
    const weapon = panel.getByTestId("season-bans-attachments-w2");
    await weapon.getByTestId("season-bans-slot-toggle-w2-aufsaetze:muendung").click();
    await weapon.getByTestId("season-bans-slot-toggle-w2-aufsaetze:optik").click();
    await expect(panel.getByTestId("season-bans-attachment-w2-a4").getByRole("checkbox", { name: "Kapern" })).toBeChecked();
    await expect(weapon.getByTestId("season-bans-copy-class-w2")).toBeVisible();
    const ziel = panel.getByTestId("season-bans-item-w2");
    await ziel.scrollIntoViewIfNeeded();
    await festeLeistenAus(page);
    await dokuBild(ziel, "docs/assets/liga/sperrliste-aufsaetze-je-waffe.png");
  });

  test("Sperrliste der Season am Handy, zugeklappt (390 px)", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await server(page, VIEL);
    await page.goto("/admin/leagues/seasons/s1#sperrliste");
    const panel = page.getByTestId("season-bans");
    await expect(panel.getByTestId("season-bans-head")).toContainText("Version 1 · 3 Zeilen");
    await expect(panel.getByTestId("season-bans-rules-outdated")).toContainText("Version 2");
    await expect(panel.getByTestId("season-bans-count-perks")).toHaveText("11 Einträge · 1 gesperrt");
    // Unter dem festen Kopf (64 px) bleibt die Überschrift „Sperrliste“ sichtbar.
    // Erst wenn nichts mehr nachlädt, scrollen - und so lange, bis die Überschrift ruhig 96 px unter dem Rand steht.
    await page.waitForLoadState("networkidle");
    const head = panel.getByTestId("season-bans-head");
    await expect.poll(() => head.evaluate((node) => {
      window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 96);
      return Math.round(node.getBoundingClientRect().top);
    })).toBe(96);
    // #3192: „Alle zuklappen“ ragte über den Rand des Kastens.
    expect(await handyLayoutFehler(panel)).toEqual([]);
    await dokuBild(page, "docs/assets/liga/sperrliste-season-handy.png");
  });

  test("Ligaseite am Handy: Sperrliste aufgeklappt (390 px)", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await server(page, VIEL, null);
    await page.goto("/liga/probe-liga/season-1");
    const section = page.getByTestId("season-bans");
    await section.getByTestId("season-bans-toggle").click();
    const liste = section.getByTestId("league-loadout-bans");
    await expect(liste).toContainText("Perk 1");
    await expect(liste).toContainText("Waffe 2");
    await section.scrollIntoViewIfNeeded();
    await festeLeistenAus(page);
    await dokuBild(section, "docs/assets/liga/sperrliste-ligaseite-handy.png");
  });

  test("Regelwerk im Web: erlaubte Ausrüstung als Tabelle (1440 px)", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await server(page, REGELWERK, null);
    await page.goto("/liga/probe-liga/season-1/regeln");
    const table = page.locator("[id='anlage-a'] .prose-cms-table[data-gear-table]");
    await expect(table).toHaveCount(1);
    await expect(table.locator("tr").filter({ hasText: "Blitz 9" }).locator("td").nth(2)).toHaveText("alle passenden Aufsätze erlaubt");
    await expect(table.locator("tr").filter({ hasText: "Schrotflinte" })).toContainText("nicht erlaubt (Bö, Hagel)");
    await table.scrollIntoViewIfNeeded();
    await festeLeistenAus(page);
    await dokuBild(table, "docs/assets/liga/regelwerk-erlaubte-ausruestung.png");
  });
});

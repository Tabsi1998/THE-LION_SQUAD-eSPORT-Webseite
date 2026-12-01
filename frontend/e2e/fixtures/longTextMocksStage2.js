// Worst-Case-Daten für „Nichts Wichtiges mit …“, Stufe 2 (#1314): Turnierbaum, Spielplan, Spielseite, Teams, Erfolge,
// Mitglieder, Spieler, Partner, Server und Nachrichten. Lange, aber echte Namen, ein Wort, das allein breiter ist als die
// Spalte („Weltmeisterschaftsqualifikant“), ein Spielername mit Unterstrich und Emoji - gemischt mit kurzen Werten.
// Baut auf mockLongApi (longTextMocks.js) auf: eine zweite Route beantwortet nur die Pfade dieser Seiten, alles andere
// fällt an die erste zurück. Es geht nie ins Netz.

const { mockLongApi, LONG, PLAYER, NOW } = require("./longTextMocks");
const CASES = require("./bracketLines.json");

const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const WORD = "Weltmeisterschaftsqualifikant";
const TEAM_LONG = "Die unaufhaltsamen Nebelwölfe aus Großweikersdorf";
const STATION_LONG = "Station Switch 3 im großen Saal hinten links · Switch 2";

// --- Turnierbaum und Spielplan (de8_fixed aus dem echten Generator, Namen ersetzt) ----------------------------------

const NAMES = [
  LONG.personA, WORD, "KartKönigin", LONG.gamer, LONG.personB, "🏆 Leo", "Johanna-Theresa Oberhollenzer-Pfeifhofer", LONG.guest,
];

function bracketData() {
  const data = structuredClone(CASES.de8_fixed);
  data.registrations = data.registrations.map((reg, index) => ({ ...reg, display_name: NAMES[index], ingame_name: NAMES[index] }));
  const byKey = new Map(data.matches_v2.map((match) => [match.match_key, match]));
  const a = byKey.get("A");
  const [first, second] = a.slots;
  Object.assign(a, {
    status: "completed", winner_id: first.registration_id, completed_at: "2026-11-20T08:30:00+00:00",
    results: [{ registration_id: first.registration_id, rank: 1, score: 3 }, { registration_id: second.registration_id, rank: 2, score: 1 }],
    station_id: "st-1", station_label: "Station 1 - pc1", station_text: "Station 1 · PC 1",
  });
  Object.assign(byKey.get("B"), {
    status: "in_progress", started_at: "2026-11-20T08:52:00+00:00", station_id: "st-3", station_label: "Station 3 - switch2", station_text: STATION_LONG,
  });
  Object.assign(byKey.get("C"), { station_id: "st-1", station_label: "Station 1 - pc1", station_text: "Station 1 · PC 1", scheduled_at: "2026-11-20T09:30:00+00:00" });
  Object.assign(byKey.get("D"), { station_id: "st-3", station_label: "Station 3 - switch2", station_text: STATION_LONG, scheduled_at: "2026-11-20T09:30:00+00:00" });
  return data;
}

const BRACKET = bracketData();
const BRACKET_TOURNAMENT = {
  ...BRACKET.tournament, slug: "herbst-lan-smash", title: LONG.tournamentLong2, status: "live",
  public_phase: { state: "live", label: "Läuft", target_at: null, countdown_kind: null },
};
const FIRST_MATCH = BRACKET.matches_v2.find((match) => match.match_key === "A");

// --- Spielseite ------------------------------------------------------------------------------------------------------

const MATCH_PAGE = {
  match: {
    id: "m-long", match_key: "A", status: "completed", winner_id: "r-a", round: 1, round_name: "Viertelfinale der Gewinnerrunde",
    scheduled_at: "2026-11-28T13:00:00+00:00",
    slots: [{ slot: 1, status: "filled", registration_id: "r-a" }, { slot: 2, status: "filled", registration_id: "r-b" }],
    results: [{ registration_id: "r-a", rank: 1, score: 3 }, { registration_id: "r-b", rank: 2, score: 1 }],
    station_id: "st-3", station_label: "Station 3 - switch2", station_text: STATION_LONG,
  },
  tournament: { id: "t-mk", slug: "herbst-lan-mk", title: LONG.tournamentLong },
  participants: [
    { slot: 1, status: "filled", registration_id: "r-a", display_name: LONG.personA, team: { id: "team-1", tag: "NBW", name: TEAM_LONG } },
    { slot: 2, status: "filled", registration_id: "r-b", display_name: WORD },
  ],
  schedule_proposals: [], can_act: false, can_report_score: false, can_player_report_result: false, can_submit_result: false,
  can_staff_submit_result: false, can_propose_schedule: false, can_manage_schedule: false, can_dispute: false, can_forfeit: false,
  event_mode: "local", result_entry_mode: "staff_only", schedule_mode: "fixed_by_staff", collection: "matches_v2", matchday: 1, matchday_label: "Viertelfinale",
};

// --- Teams -----------------------------------------------------------------------------------------------------------

const MEMBERS = [
  { id: "u-aleks", username: LONG.personAUser, display_name: LONG.personA },
  { id: "u-orga", username: LONG.personBUser, display_name: LONG.personB },
  { id: "u-gamer", username: "xx_nebelwolf_xx.rudel", display_name: LONG.gamer },
  { id: "u-word", username: "weltmeister", display_name: WORD },
  { id: "u-leo", username: "leo", display_name: "Leo" },
];
const TEAM_ROWS = [
  { id: "team-1", tag: "NBW", name: TEAM_LONG, member_count: 5, is_public: true, description: "Wir spielen jeden Donnerstag ab 19 Uhr Smash und Mario Kart, Gäste sind willkommen - auch ohne eigenen Controller." },
  { id: "team-2", tag: "LSQ", name: "Lions", member_count: 2, is_public: true, description: "" },
  { id: "team-3", tag: "WMQ", name: `${WORD}en`, member_count: 3, is_public: true, description: "Ein Wort." },
];
const TEAM = {
  ...TEAM_ROWS[0], leader_id: "u-orga", co_leader_ids: ["u-aleks"], member_ids: MEMBERS.map((member) => member.id), members: MEMBERS,
  awards: [], is_member: false,
};
const TEAM_OVERVIEW = {
  upcoming: [{
    registration_id: "tr-1", status_label: "Angemeldet und bestätigt",
    tournament: { id: "t-ssb", slug: "herbst-lan-ssb", title: LONG.tournamentLong2, event_name: LONG.eventLong, start_date: "2026-11-29T09:30:00+00:00" },
  }],
  recent: [
    { match_id: "m-1", outcome: "win", score: "3:1", opponent: LONG.personB, tournament: { title: LONG.tournamentLong }, round_label: "Viertelfinale der Gewinnerrunde" },
    { match_id: "m-2", outcome: "loss", score: "0:2", opponent: WORD, tournament: { title: "Winter-Cup" }, round_label: "Finale" },
  ],
};

// --- Erfolge ---------------------------------------------------------------------------------------------------------

const ACH_OVERVIEW = {
  categories: [
    { key: "tournaments", label: "Turniere, Ligen und Wettkämpfe im Verein", icon: "trophy", groups: 4, tiers: 28, points: 940, community_percent: 42 },
    { key: "fastlap", label: "Fast Lap", icon: "flag", groups: 2, tiers: 14, points: 300, community_percent: 18 },
    { key: "community", label: "Gemeinschaft", icon: "users", groups: 3, tiers: 21, points: 410, community_percent: 63 },
  ],
  week: {
    week_key: "2026-W47",
    award: {
      award_id: "aw-1", name: "Erste Bestzeit bei der Fast Lap Challenge November", material: "gold", material_name: "Gold", material_color: "#FFD700",
      group_name: "Fast Lap und Rennserien der Saison 2026", percent: 4, holders: 2, level: 3, rank: 1,
      user: { id: "u-word", username: "weltmeister", display_name: WORD }, earned_at: "2026-11-18T10:00:00+00:00",
    },
  },
  recent: [], rarity: { base: 48 },
};
const ACH_BOARD = [
  { user_id: "u-orga", rank: 1, username: LONG.personBUser, display_name: LONG.personB, points: 1240, count: 42, level: 9 },
  { user_id: "u-word", rank: 2, username: "weltmeister", display_name: WORD, points: 980, count: 35, level: 8 },
  { user_id: "u-leo", rank: 3, username: "leo", display_name: "Leo", points: 610, count: 21, level: 6 },
  { user_id: "u-aleks", rank: 4, username: LONG.personAUser, display_name: LONG.personA, points: 540, count: 19, level: 5 },
  { user_id: "u-gamer", rank: 5, username: "xx_nebelwolf_xx.rudel", display_name: LONG.gamer, points: 320, count: 11, level: 4 },
];

// --- Mitglieder, Spieler ---------------------------------------------------------------------------------------------

const MEMBER_PROFILES = [
  {
    slug: "weltmeister", gamertag: WORD, real_name: LONG.personA, role_title: LONG.role,
    games: ["Mario Kart 8 Deluxe", "Super Smash Bros. Ultimate", "EA Sports FC 26", "Rocket League"], platforms: ["Nintendo Switch 2", "PlayStation 5", "PC"],
  },
  { slug: "leo", gamertag: "Leo", display_name: "Leo", games: ["Tetris"], platforms: ["PC"] },
  { slug: "nebelwolf", gamertag: LONG.gamer, real_name: LONG.personB, role_title: "Kassier", games: ["Mario Kart 8 Deluxe"], platforms: ["Nintendo Switch 2"] },
];
const PLAYERS = {
  total: 4,
  items: [
    { id: "u-aleks", username: LONG.personAUser, display_name: LONG.personA, achievements_count: 19, top_achievement: { name: "Erste Bestzeit bei der Fast Lap Challenge November", level_name: "Gold", level_color: "#FFD700" } },
    { id: "u-word", username: "weltmeister", display_name: WORD, achievements_count: 35 },
    { id: "u-gamer", username: "xx_nebelwolf_xx.rudel", display_name: LONG.gamer, achievements_count: 11 },
    { id: "u-leo", username: "leo", display_name: "Leo", achievements_count: 3 },
  ],
};

// --- Partner, Server -------------------------------------------------------------------------------------------------

const PARTNER = {
  id: "p-1", slug: "esports-verband-tirol", name: "Österreichischer eSports-Verband Tirol und Vorarlberg", kind: "Verband", since_year: 2024,
  description: "Gemeinsame Turniere und Nachwuchsarbeit in Tirol und Vorarlberg.",
  channels: [
    { key: "youtube", label: "YouTube-Kanal des Österreichischen eSports-Verbands Tirol", url: "https://example.test/youtube" },
    { key: "website", label: "Website", url: "https://example.test" },
  ],
  news: [
    { id: "n1", slug: "rueckblick-mario-kart", title: LONG.newsLong, published_at: "2026-11-18T10:00:00+00:00" },
    { id: "n4", slug: "danke", title: "Danke!", published_at: "2026-11-12T10:00:00+00:00" },
  ],
  tools: [
    { id: "tool-1", title: "Turnierrechner für das Schweizer System mit Buchholz-Wertung", description: "Rechnet Paarungen und Feinwertung.", url: "https://example.test/rechner" },
  ],
};
const SERVERS = {
  summary: { online: 1, total: 2 },
  items: [
    {
      id: "srv-1", name: "Minecraft Survival der Vereinsmitglieder", status: "online", game: { name: "Minecraft Java Edition" }, player_count: 3, max_players: 20,
      visibility: "public", map_name: "Weltmeisterschaftsqualifikationskarte", version: "1.21.4 mit Fabric-Mods und Shadern",
      description: "Unser Überlebens-Server für alle Mitglieder - mit Spawn-Schutz, wöchentlichen Bauwettbewerben und einer gemeinsamen Stadt am Fluss.",
      last_sync_at: "2026-11-20T08:55:00+00:00",
    },
    { id: "srv-2", name: "CS2", status: "offline", game: { short_name: "CS2", name: "Counter-Strike 2" }, player_count: 0, max_players: 10, visibility: "members" },
  ],
};

// --- Nachrichten -----------------------------------------------------------------------------------------------------

const CHATS = {
  items: [
    { key: "direct:u-orga", kind: "direct", target_id: "u-orga", title: LONG.personB, unread_count: 2, updated_at: "2026-11-20T08:40:00Z", last_message: { text: "Hast du am Samstag noch einen Platz im Auto frei? Ich würde sonst mit dem Zug fahren." } },
    { key: "tournament:t-mk", kind: "tournament", target_id: "t-mk", slug: "herbst-lan-mk", title: LONG.tournamentLong, unread_count: 0, updated_at: "2026-11-19T18:00:00Z", last_message: { author: LONG.gamer, text: "Check-in ab 12:30 im Saal." } },
    { key: "team:team-1", kind: "team", target_id: "team-1", title: TEAM_LONG, unread_count: 0, updated_at: "2026-11-18T18:00:00Z" },
  ],
};
const DIRECT = { user: { id: "u-orga", username: LONG.personBUser, display_name: LONG.personB }, can_send: true, messages: [], has_more: false };

async function mockStage2Api(page, options = {}) {
  await mockLongApi(page, options);
  await page.route((url) => url.pathname.startsWith("/api/"), (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/\/+$/, "");
    if (request.method() !== "GET") return route.fallback();
    if (path === `/api/tournaments/${BRACKET_TOURNAMENT.slug}`) return route.fulfill(json(BRACKET_TOURNAMENT));
    if (path === `/api/tournaments/${BRACKET_TOURNAMENT.id}/bracket`) return route.fulfill(json({ ...BRACKET, tournament: BRACKET_TOURNAMENT }));
    if (path === "/api/matches/m-long/page") return route.fulfill(json(MATCH_PAGE));
    if (path === "/api/matches/m-long/chat") return route.fulfill(json([]));
    if (path === "/api/teams") return route.fulfill(json(TEAM_ROWS));
    if (path === "/api/teams/levels") return route.fulfill(json({ levels: {}, crowns: {} }));
    if (path === `/api/teams/${TEAM.id}`) return route.fulfill(json(TEAM));
    if (path === `/api/teams/${TEAM.id}/overview`) return route.fulfill(json(TEAM_OVERVIEW));
    if (path === `/api/teams/${TEAM.id}/level`) return route.fulfill(json({}));
    if (path === "/api/achievements/overview") return route.fulfill(json(ACH_OVERVIEW));
    if (path === "/api/achievements/leaderboard") return route.fulfill(json(ACH_BOARD));
    if (path === "/api/membership/profiles") return route.fulfill(json(MEMBER_PROFILES));
    if (path === "/api/users/public-list") return route.fulfill(json(PLAYERS));
    if (path === "/api/membership/public") return route.fulfill(json([{ username: "weltmeister" }]));
    if (path === `/api/partners/${PARTNER.slug}`) return route.fulfill(json(PARTNER));
    if (path === "/api/game-servers") return route.fulfill(json(SERVERS));
    if (path === "/api/chats") return route.fulfill(json(CHATS));
    if (path === "/api/chats/unread") return route.fulfill(json({ unread_total: 2 }));
    if (path === "/api/messages/direct/u-orga") return route.fulfill(json(DIRECT));
    return route.fallback();
  });
}

// Stufe 2 (#1314): `ready` - worauf die Seite wartet; `prepare` - was vor der Prüfung geöffnet wird. `grids`: Raster, in
// denen keine halbe Kachel allein stehen darf; `rows`: Raster, deren Karten in einer Reihe gleich hoch sind.
const PAGES_STAGE2 = [
  // Am Handy blättert der Baum Runde für Runde (ohne „bracket-tree“), am PC steht er ganz - beide zeigen die Abschnitte.
  { key: "bracket", path: `/tournaments/${BRACKET_TOURNAMENT.slug}/bracket`, user: null, ready: "bracket-section-wb" },
  { key: "schedule", path: `/tournaments/${BRACKET_TOURNAMENT.slug}/matches`, user: null, ready: `schedule-match-${FIRST_MATCH.id}`, rows: ['[data-testid^="schedule-match-"]'] },
  { key: "match", path: "/matches/m-long", user: null, ready: "match-headline" },
  { key: "teams", path: "/teams", user: null, ready: "team-card-NBW" },
  // Review: Rollen nie getrennt („TEAMLEI-TUNG“), das nächste Gesicht deutlich angeschnitten (Wisch-Hinweis).
  {
    key: "team", path: `/teams/${TEAM.id}`, user: null, ready: "team-header",
    singleLine: ['[data-testid^="team-face-role-"]'], peek: ['[data-testid="team-faces"]', "li > a > span:first-child"],
  },
  { key: "achievements", path: "/achievements", user: null, ready: "week-award-name" },
  // Review: der Kasten unter dem Bild ist in einer Reihe gleich hoch, „Profil ansehen“ steht unten.
  {
    key: "members", path: "/members", user: null, ready: "member-card-weltmeister",
    rows: ['[data-testid^="member-card-"]:not([data-testid^="member-card-initials"]) > div:last-child'],
  },
  // 1024 und 1279 px (Review): bis xl stand der Name neben dem Rahmen in gut 90 px.
  { key: "players", path: "/players", user: null, ready: "player-card-weltmeister", extraWidths: [[1024, 900], [1279, 900]] },
  { key: "partner", path: `/partners/${PARTNER.slug}`, user: null, ready: "partner-page" },
  {
    key: "servers", path: "/servers", user: null, ready: null,
    // Die Liste lädt nach der Anmeldung noch einmal - erst danach steht sie ruhig.
    prepare: async (page) => {
      await page.getByText(SERVERS.items[0].name).first().waitFor({ state: "visible" });
      await page.waitForLoadState("networkidle");
    },
  },
  { key: "messages", path: "/messages", user: PLAYER, ready: "conversation-item-u-orga" },
  { key: "messages-direct", path: "/messages/u-orga", user: PLAYER, ready: "conversation-name" },
];

module.exports = { mockStage2Api, PAGES_STAGE2, NOW, WORD, TEAM_LONG, STATION_LONG, BRACKET_TOURNAMENT };

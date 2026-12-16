import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// Profilseite (Umbau 24.09.): Banner mit Avatar, Pillen und verknüpften Konten im Kopf, fünf Reiter,
// Podestplätze als Highlights, eine Konten-Karte; der Twitch-Player steht nur bei laufendem Stream.

const apiMock = { get: vi.fn(), post: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (e, f) => f, resolveMediaUrl: (v) => v || "" }));
const authState = { user: null };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/pages/public/profile/OwnProfileParts", () => ({
  PrivateBox: () => <div data-testid="profile-private-box">Nur für dich</div>,
  OwnAchievements: () => <div data-testid="profile-own-achievements">Eigene Erfolge</div>,
}));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/CookieConsent", () => ({ useCookieConsent: () => ({ hasConsent: () => false, consent: {}, allow: () => {} }) }));
vi.mock("@/components/tls/LevelAvatarFrame", () => ({ LevelAvatarFrame: ({ children, testId }) => <div data-testid={testId}>{children}</div>, PrestigeName: ({ name }) => <>{name}</>, useCrownFor: () => null }));
vi.mock("@/components/tls/AccountLevel", () => ({ AccountLevelPill: ({ level }) => <span>Level {level}</span>, AccountLevelProgress: () => <div data-testid="account-level-progress" /> }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: PublicProfilePage, podiumHighlights, profileTabs } = await import("./PublicProfilePage");

const PROFILE = {
  id: "u1", username: "paula", display_name: "Paula B.", bio: "Racing seit 2019.", preferred_role: "Driver", country: "AT",
  created_at: "2025-03-01T00:00:00Z", privacy_public_profile: true, banner_url: "/api/static/banner.jpg", avatar_url: "",
  stats: { points: 2590, wins: 1, top3: 2, tournaments: 3, fast_laps: 1, twitch_live_sessions: 7, twitch_stream_minutes: 907 },
  achievement_level: { level: 6, points: 2590, next_level_points: 3000, progress: 40 },
  twitch_handle: "paula_racing", show_twitch_embed: true, youtube_handle: "@paula", steam_id: "76561198000000001",
  verified_platforms: ["twitch"],
  linked_accounts: [{ platform: "twitch", label: "Twitch", handle: "paula_racing", display_name: "Paula Racing", linked_at: "2026-09-20T10:00:00Z", url: "https://www.twitch.tv/paula_racing" }],
  main_platforms: ["PC"], input_devices: ["wheel"], gaming_subscriptions: [], favorite_games: ["F1 25"],
  membership: { membership_type: "ordinary" }, is_club_member: true,
  teams: [{ id: "t1", tag: "TLS", name: "Lion Racing", description: "" }],
  tournaments: [
    { id: "tour1", slug: "winter-cup", title: "Winter Cup", status: "results_published", start_date: "2026-02-01", game: null, final_position: 1 },
    { id: "tour2", slug: "summer-cup", title: "Summer Cup", status: "registration_open", start_date: "2026-08-01", game: null, final_position: null },
  ],
  f1_bests: [{ track: { name: "Spielberg", country: "AT" }, challenge: { title: "F1 Hotlap" }, time_str: "1:05.123", is_leader: false }],
  awards: [],
  references: {
    stats: { total: 3, tournaments: 2, fastlaps: 1, wins: 1, podiums: 2 },
    items: [
      { id: "ref-fast", kind: "fastlap", title: "F1 Hotlap", subtitle: "Spielberg", rank: 5, time_str: "1:05.123", date: "2026-01-15", target_id: "f1-hotlap" },
      { id: "ref-win", kind: "tournament", title: "Winter Cup", subtitle: "Mario Kart", rank: 1, date: "2026-02-01", target_id: "winter-cup", status: "results_published", participant_count: 16 },
      { id: "ref-third", kind: "tournament", title: "Spring Cup", subtitle: "Mario Kart", rank: 3, date: "2026-04-01", target_id: "spring-cup" },
    ],
  },
};
const ACHIEVEMENTS = { groups: [], awards: [{ code: "first-win", name: "Erster Sieg", level_name: "Gold", level_color: "#FFD700", points: 100 }] };

function mockApi({ live = [] } = {}) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: PROFILE };
    if (url === "/streams/live") return { data: live };
    if (url === "/achievements/user/u1") return { data: ACHIEVEMENTS };
    return { data: [] };
  });
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/u/paula"]}>
      <Routes><Route path="/u/:username" element={<PublicProfilePage />} /></Routes>
    </MemoryRouter>
  );
}

test("ältere Namen mit Sonderzeichen (#2126): Abruf kodiert, das Profil öffnet", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/alte%20schule%2F1") return { data: { ...PROFILE, username: "alte schule/1" } };
    return { data: [] };
  });
  render(
    <MemoryRouter initialEntries={["/u/alte%20schule%2F1"]}>
      <Routes><Route path="/u/:username" element={<PublicProfilePage />} /></Routes>
    </MemoryRouter>
  );
  expect(await screen.findByTestId("profile-identity")).toHaveTextContent("@alte schule/1");
});

// Geänderter Benutzername (#2700): Der Server führt den alten Namen 90 Tage zum Profil - die Seite stellt die Adresse um.
test("alter Profil-Link führt zum neuen Namen", async () => {
  mockApi();
  const original = apiMock.get.getMockImplementation();
  apiMock.get.mockImplementation(async (url) => (url === "/users/public/altpaula" ? { data: PROFILE } : original(url)));
  function Where() {
    return <div data-testid="where">{useLocation().pathname}</div>;
  }
  render(
    <MemoryRouter initialEntries={["/u/altpaula"]}>
      <Routes><Route path="/u/:username" element={<><Where /><PublicProfilePage /></>} /></Routes>
    </MemoryRouter>
  );
  await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/u/paula"));
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Paula B.");
});

test("Kopf mit Banner, Pillen, verknüpftem Konto und Zahlen; fünf Reiter; Highlights nur vom Podest; Twitch offline als Kanal-Karte", async () => {
  mockApi();
  renderPage();
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Paula B.");
  expect(screen.getByTestId("profile-banner").querySelector("img")).toHaveAttribute("src", "/api/static/banner.jpg");
  expect(screen.getByTestId("profile-identity")).toHaveTextContent("@paula");
  // Keine Systemrolle im Kopf (#2126).
  expect(screen.getByTestId("profile-identity")).not.toHaveTextContent(/Moderator|Admin/);
  expect(screen.getByTestId("profile-accounts-count")).toHaveTextContent("1 Konto verknüpft");
  expect(screen.queryByTestId("profile-verified-chips")).toBeNull();
  expect(screen.getByTestId("profile-stat-points")).toHaveTextContent("2590");
  expect(screen.getByTestId("profile-stat-streams")).toHaveTextContent("7");
  // Fünf Reiter: Turniere und Fast Lap stecken in den Referenzen.
  expect(screen.getByTestId("profile-tab-references")).toHaveTextContent("Referenzen (3)");
  expect(screen.getByTestId("profile-tab-teams")).toHaveTextContent("Teams (1)");
  expect(screen.queryByTestId("profile-tab-tournaments")).toBeNull();
  expect(screen.queryByTestId("profile-tab-fastlap")).toBeNull();
  // Highlights: Gold und Bronze, der fünfte Platz nicht.
  const highlights = screen.getByTestId("profile-highlights");
  expect(highlights).toHaveTextContent("Winter Cup");
  expect(highlights).toHaveTextContent("Spring Cup");
  expect(screen.queryByTestId("profile-highlight-ref-fast")).toBeNull();
  expect(highlights.querySelectorAll("[data-testid^='profile-highlight-']")[0]).toHaveTextContent("#1");
  // Ein Kasten Konten (#527): Twitch genau einmal (bestätigt, bei den Socials), YouTube daneben, Steam bei den Spielkonten.
  const accounts = screen.getByTestId("public-profile-accounts");
  expect(screen.getByTestId("profile-account-twitch")).toHaveAttribute("href", "https://www.twitch.tv/paula_racing");
  expect(screen.getByTestId("public-profile-socials")).toContainElement(screen.getByTestId("profile-account-twitch"));
  expect(screen.getByTestId("profile-account-twitch-verified")).toBeInTheDocument();
  expect(accounts).toContainElement(screen.getByTestId("profile-account-youtube"));
  expect(screen.getByTestId("public-profile-gaming-ids")).toContainElement(screen.getByTestId("profile-account-steam"));
  expect(screen.getAllByText("Paula Racing").length).toBe(1);
  expect(screen.getByTestId("public-profile-info")).toHaveTextContent("Ordentliches Mitglied");
  expect(screen.getByTestId("public-profile-setup")).toHaveTextContent("Lenkrad");
  // Bevorzugte Rolle (#2126): nur, wenn der Server sie für diese Stufe mitschickt - und genau so, wie sie eingetragen ist.
  expect(screen.getByTestId("public-profile-setup")).toHaveTextContent("Driver");
  expect(screen.getByTestId("public-profile-teams")).toHaveTextContent("Lion Racing");
  // Kein Stream: kein Player, nur die Kanal-Karte.
  await waitFor(() => expect(screen.getByTestId("profile-twitch-offline")).toHaveTextContent("gerade offline · 15 Std. in 7 Streams"));
  expect(screen.queryByTestId("public-profile-twitch-embed")).toBeNull();
});

test("Referenzen-Reiter: Filter nach Art, darunter Turnier-Teilnahmen und Fast-Lap-Bestzeiten", async () => {
  mockApi();
  renderPage();
  await screen.findByRole("heading", { level: 1 });
  fireEvent.click(screen.getByTestId("profile-tab-references"));
  expect(screen.getByTestId("public-profile-references").querySelectorAll("[data-testid^='profile-reference-']")).toHaveLength(3);
  fireEvent.click(screen.getByTestId("profile-reference-filter-fastlap"));
  const list = screen.getByTestId("public-profile-references");
  expect(list.querySelectorAll("[data-testid^='profile-reference-']")).toHaveLength(1);
  expect(list).toHaveTextContent("1:05,123");
  // Teilnahmen: nur Turniere ohne Referenz (der Winter Cup steht schon oben mit Rang).
  expect(screen.getByTestId("public-profile-tournaments")).toHaveTextContent("Weitere Teilnahmen (1)");
  expect(screen.getByTestId("public-profile-tournaments")).toHaveTextContent("Summer Cup");
  expect(screen.getByTestId("public-profile-tournaments")).not.toHaveTextContent("Winter Cup");
  expect(screen.getByTestId("public-profile-fastlaps")).toHaveTextContent("Spielberg");
});

test("Bilanz gegen Gegner in der Übersicht, Turnierweg zum Aufklappen in den Referenzen (#1193)", async () => {
  mockApi();
  const base = apiMock.get.getMockImplementation();
  apiMock.get.mockImplementation(async (url, config) => {
    if (url === "/profile/paula/record") return { data: { opponents: [{ key: "user:u2", kind: "user", name: "Lena", username: "lena", wins: 2, losses: 1, draws: 0, games: 3 }] } };
    if (url === "/profile/paula/tournaments/winter-cup/path") {
      return { data: { steps: [{ kind: "duel", label: "Finale", result: "2:0", outcome: "win", opponent: "Lena" }], final: { rank: 1, participant_count: 16 } } };
    }
    return base(url, config);
  });
  renderPage();
  expect(await screen.findByTestId("profile-record")).toHaveTextContent("Lena");
  // Fremdes Profil: die öffentliche Sicht.
  expect(apiMock.get).toHaveBeenCalledWith("/profile/paula/record", { params: { view_as: "public" } });
  fireEvent.click(screen.getByTestId("profile-tab-references"));
  expect(screen.queryByTestId("reference-path-toggle-ref-fast")).toBeNull();
  fireEvent.click(screen.getByTestId("reference-path-toggle-ref-win"));
  expect(await screen.findByTestId("tournament-path-final")).toHaveTextContent("1. Platz von 16");
  expect(screen.getByTestId("tournament-path-ref-win")).toHaveTextContent("2:0 gegen Lena");
});

test("vereinsinterne Erfolge (#2516): Referenz, Highlight und Trophäe tragen „Vereinsintern“, Öffentliches nicht", async () => {
  const internalAward = { id: "aw-int", kind: "trophy", rank: 1, rank_label: "1. Platz", internal: true, participants: 8, record: "",
    tournament: { id: "t-int", slug: "vereins-cup", title: "Vereins-Cup" }, game: null, season: null, team: null, image_url: null, date: "2026-03-01" };
  const publicAward = { ...internalAward, id: "aw-pub", internal: false, tournament: { id: "t-pub", slug: "offen-cup", title: "Offen-Cup" } };
  const items = PROFILE.references.items.map((item) => ({ ...item, internal: item.id === "ref-third" }));
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: { ...PROFILE, awards: [internalAward, publicAward], references: { ...PROFILE.references, items } } };
    if (url === "/achievements/user/u1") return { data: ACHIEVEMENTS };
    return { data: [] };
  });
  renderPage();
  await screen.findByRole("heading", { level: 1 });
  expect(within(screen.getByTestId("profile-highlight-ref-third")).getByText("Vereinsintern")).toBeInTheDocument();
  expect(within(screen.getByTestId("profile-highlight-ref-win")).queryByText("Vereinsintern")).toBeNull();
  expect(within(screen.getByTestId("award-aw-int")).getByText("Vereinsintern")).toBeInTheDocument();
  expect(within(screen.getByTestId("award-aw-pub")).queryByText("Vereinsintern")).toBeNull();
  fireEvent.click(screen.getByTestId("profile-tab-references"));
  const list = screen.getByTestId("public-profile-references");
  expect(list.querySelectorAll("[data-testid^='profile-reference-']")).toHaveLength(3);
  expect(within(screen.getByTestId("profile-reference-ref-third")).getByText("Vereinsintern")).toBeInTheDocument();
  expect(within(screen.getByTestId("profile-reference-ref-win")).queryByText("Vereinsintern")).toBeNull();
  fireEvent.click(screen.getByTestId("profile-tab-awards"));
  expect(within(screen.getByTestId("trophy-card-aw-int")).getByText("Vereinsintern")).toBeInTheDocument();
  expect(within(screen.getByTestId("trophy-card-aw-pub")).queryByText("Vereinsintern")).toBeNull();
});

test("vereinsintern (#2521): Teilnahme, Bestzeit und Liga-Historie tragen „Vereinsintern“, Öffentliches nicht", async () => {
  const tournaments = [
    { ...PROFILE.tournaments[1], internal: false },
    { id: "tour3", slug: "vereins-abend", title: "Vereinsabend", status: "registration_open", start_date: "2026-09-01", game: null, final_position: null, internal: true },
  ];
  const f1Bests = [
    { ...PROFILE.f1_bests[0], challenge: { id: "c-pub", slug: "f1-hotlap", title: "F1 Hotlap" }, internal: false },
    { track: { name: "Monza", country: "IT" }, challenge: { id: "c-int", slug: "vereins-hotlap", title: "Vereins-Hotlap" }, time_str: "1:20.500", is_leader: true, internal: true },
  ];
  const history = [{ season_id: "s-int", season_name: "Season 2", league_name: "Probe-Liga", url: null, division_label: "Liga 1", staffel: "A",
    display_name: "Loewen", rank: 1, of: 4, champion: true, zone: null, internal: true }];
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: { ...PROFILE, tournaments, f1_bests: f1Bests, league_history: history } };
    if (url === "/achievements/user/u1") return { data: ACHIEVEMENTS };
    return { data: [] };
  });
  renderPage();
  await screen.findByRole("heading", { level: 1 });
  expect(screen.getByTestId("profile-league-history-s-int")).toHaveTextContent("Vereinsintern");
  fireEvent.click(screen.getByTestId("profile-tab-references"));
  expect(within(screen.getByTestId("profile-tournament-vereins-abend")).getByText("Vereinsintern")).toBeInTheDocument();
  expect(within(screen.getByTestId("profile-tournament-summer-cup")).queryByText("Vereinsintern")).toBeNull();
  expect(within(screen.getByTestId("profile-fastlap-vereins-hotlap")).getByText("Vereinsintern")).toBeInTheDocument();
  expect(within(screen.getByTestId("profile-fastlap-f1-hotlap")).queryByText("Vereinsintern")).toBeNull();
});

test("läuft der Stream, steht der Player oben in der Übersicht (ohne Zustimmung der Hinweis)", async () => {
  mockApi({ live: [{ twitch_login: "paula_racing", title: "Quali-Runden", viewer_count: 12 }] });
  renderPage();
  await screen.findByRole("heading", { level: 1 });
  const embed = await screen.findByTestId("public-profile-twitch-embed");
  expect(embed).toHaveTextContent("Live · 12 Zuschauer");
  expect(embed).toHaveTextContent("Quali-Runden");
  expect(screen.getByTestId("profile-twitch-consent-notice")).toBeInTheDocument();
  expect(screen.getByTestId("profile-live-pill")).toBeInTheDocument();
  expect(screen.queryByTestId("profile-twitch-offline")).toBeNull();
});

test("podiumHighlights: nur Rang 1 bis 3, nach Rang und dann nach Datum", () => {
  const items = [{ id: "a", rank: 3, date: "2026-01-01" }, { id: "b", rank: 1, date: "2026-01-01" }, { id: "c", rank: 9 }, { id: "d", rank: 1, date: "2026-05-01" }];
  expect(podiumHighlights(items).map((i) => i.id)).toEqual(["d", "b", "a"]);
});

// Erfolge II (#619): Angeheftete zuerst in der Uebersicht, Kategorie-Balken und geheime Funde im Reiter,
// private Erfolge als Hinweis statt Liste.
function mockApiWithAchievements(achievements) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: PROFILE };
    if (url === "/streams/live") return { data: [] };
    if (url === "/achievements/user/u1") return { data: achievements };
    return { data: [] };
  });
}

test("Angeheftete stehen zuerst in der Uebersicht, der Reiter zeigt Kategorie-Balken und geheime Funde", async () => {
  const groups = [
    { code: "matches_played", name: "Spielmacher", category: "match", icon: "swords", accent_color: "#23AAE1", description: "", tier_count: 2, earned_count: 1,
      tiers: [
        { code: "matches_played_1", rank: 1, level: 1, name: "Spielmacher I", description: "", points: 5, material: "wood", material_name: "Holz", material_color: "#A0703C", earned: true, earned_at: "2026-09-20T10:00:00Z" },
        { code: "matches_played_2", rank: 2, level: 1, name: "Spielmacher II", description: "", points: 10, material: "iron", material_name: "Eisen", material_color: "#9AA0A6", earned: false, current: 3, target: 25, percent: 12 },
      ] },
  ];
  const award = { code: "matches_played_1", award_id: "aw1", name: "Spielmacher I", group_name: "Spielmacher", group_category: "match", material_name: "Holz", material_color: "#A0703C", level_name: "Holz", level_color: "#A0703C", points: 5, icon: "swords" };
  // Der Stand je Kategorie kommt vom Server (#2339, Review N2).
  const progress = { category_progress: { match: { earned: 1, total: 2, complete: false }, fastlap: { earned: 0, total: 4, complete: false } } };
  mockApiWithAchievements({ groups, awards: [award], pinned: [award], hidden: { total: 13, earned: 2 }, achievements_hidden: false, progress });
  renderPage();
  const pinned = await screen.findByTestId("profile-pinned-awards");
  expect(within(pinned).getByTestId("profile-pinned-matches_played_1")).toHaveTextContent("Spielmacher I");
  expect(within(pinned).getByTestId("profile-pinned-matches_played_1")).toHaveTextContent("Holz");
  fireEvent.click(screen.getByTestId("profile-tab-badges"));
  expect(await screen.findByTestId("profile-category-bar-match")).toHaveTextContent("1 von 2");
  // Fremde Profile (#2741): nur die Zahl, keine Siegel und keine Tipps.
  expect(screen.getByTestId("profile-hidden-found")).toHaveTextContent("2 von 13 geheimen gefunden");
  expect(screen.queryByTestId("achievement-seal")).toBeNull();
  expect(screen.getByTestId("achievement-groups")).toBeInTheDocument();
  expect(screen.queryByTestId("profile-achievements-private")).toBeNull();
});

describe("Lieblingserfolge und „Zuletzt“ antippen (#2763)", () => {
  const original = { matchMedia: window.matchMedia, animate: window.Element.prototype.animate };
  const gold = { code: "matches_played_5", award_id: "aw5", name: "Spielmacher V", group_code: "matches_played", group_name: "Spielmacher", material: "gold", material_name: "Gold", rank: 5, level: 3, points: 40, icon: "swords", earned_at: "2026-09-20T10:00:00Z" };
  const crown = { code: "club_founder", award_id: "aw9", name: "Gründungsmitglied", group_code: "club_founder", group_name: "Verein", material: "legendary", material_name: "Legendär", rank: 8, level: 5, points: 250, icon: "crown", earned_at: "2026-03-01T10:00:00Z" };
  const prefer = (reduce) => {
    window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} });
  };
  beforeEach(() => {
    window.Element.prototype.animate = vi.fn(() => ({ onfinish: null, cancel() {} }));
    prefer(false);
    mockApiWithAchievements({ groups: [], awards: [gold, crown], pinned: [crown, gold], hidden: { total: 0, earned: 0 }, achievements_hidden: false });
  });
  afterEach(() => {
    window.matchMedia = original.matchMedia;
    window.Element.prototype.animate = original.animate;
    document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
  });

  test("die Karten zeigen Medaille, Stufe, Name und Datum - Legendär mit eigenem Rahmen, ohne Schrift auf der Medaille", async () => {
    renderPage();
    const card = await screen.findByTestId("profile-pinned-matches_played_5");
    // Fabian (02.12.2026): die Stufe ohne Zahl - „Gold“, nicht „Gold V“.
    expect(within(card).getByTestId("profile-pinned-matches_played_5-stage")).toHaveTextContent(/^Gold$/);
    expect(card).toHaveTextContent("Spielmacher V");
    expect(within(card).getByTestId("profile-pinned-matches_played_5-date")).toHaveTextContent("September");
    const legend = screen.getByTestId("profile-pinned-club_founder");
    expect(legend).toHaveClass("tls-pinned--legendary");
    expect(legend.querySelector(".tls-pinned__fire")).not.toBeNull();
    // Kein Schriftzug „Legendär“ - weder auf der Medaille noch als Chip; der Name trägt den Flammen-Verlauf.
    expect(legend).not.toHaveTextContent("Legendär");
    expect(within(legend).queryByTestId("profile-pinned-club_founder-stage")).toBeNull();
    expect(within(legend).getByText("Gründungsmitglied")).toHaveClass("tls-pinned__name--legendary");
    expect(legend.querySelector("svg.tls-badge text")).toBeNull();
    expect(card).not.toHaveClass("tls-pinned--legendary");
  });

  test("Antippen spielt die Animation über der Karte - Legendär reicht doppelt so weit, auch per Tastatur", async () => {
    renderPage();
    // Angeheftet und „Zuletzt“ tragen dieselbe Medaille - beide feiern.
    const pinnedGold = await screen.findByTestId("profile-pinned-matches_played_5-medal");
    expect(pinnedGold).toHaveAccessibleName("Spielmacher V feiern");
    fireEvent.click(pinnedGold);
    expect(document.body.querySelector(":scope > .tls-medal-burst[data-material='gold']")).not.toBeNull();
    const legend = screen.getByTestId("profile-pinned-club_founder-medal");
    expect(legend).toHaveAccessibleName("Gründungsmitglied feiern");
    legend.focus();
    expect(legend).toHaveFocus();
    fireEvent.click(legend, { detail: 0 });
    const layer = document.body.querySelector(":scope > .tls-medal-burst[data-material='legendary']");
    expect(layer).not.toBeNull();
    expect(layer.dataset.reach).toBe("2");
  });

  test("auch „Zuletzt“ feiert; bei „Bewegung reduzieren“ nur ein Aufleuchten", async () => {
    renderPage();
    const recent = await screen.findByTestId("profile-recent-matches_played_5-medal");
    expect(recent.tagName).toBe("BUTTON");
    // Die Stufe wie überall: Materialname in seiner Schriftfarbe (Review #2763).
    expect(screen.getByTestId("profile-recent-matches_played_5-stage")).toHaveTextContent(/^Gold$/);
    prefer(true);
    fireEvent.click(recent);
    expect(document.querySelector(".tls-medal-burst")).toBeNull();
    expect(window.Element.prototype.animate.mock.calls.some(([frames]) => frames?.[1]?.filter === "brightness(1.6)")).toBe(true);
  });
});

test("private Erfolge: Hinweis statt Liste, keine Angehefteten - und kein leerer Reiter (#1268)", async () => {
  mockApiWithAchievements({ groups: [], awards: [], pinned: [], hidden: { total: 0, earned: 0 }, achievements_hidden: true });
  renderPage();
  expect(await screen.findByTestId("profile-achievements-private")).toHaveTextContent("Paula B. zeigt Erfolge nicht öffentlich.");
  expect(screen.queryByTestId("profile-pinned-awards")).toBeNull();
  expect(screen.queryByTestId("profile-tab-badges")).toBeNull();
  expect(screen.queryByTestId("achievement-groups")).toBeNull();
});

// Ehrungen (#848): eigener Reiter neben den Auszeichnungen - nur, wenn es freigegebene gibt.
test("Ehrungen: Reiter nur mit freigegebenen Ehrungen (#1268) - ohne Mitgliedschaft auch nicht", async () => {
  mockApi();
  const { unmount } = renderPage();
  await screen.findByRole("heading", { level: 1 });
  expect(screen.queryByTestId("profile-tab-honours")).toBeNull();
  expect(screen.queryByText("Keine Ehrungen freigegeben.")).toBeNull();
  unmount();

  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: { ...PROFILE, is_club_member: false } };
    if (url === "/achievements/user/u1") return { data: ACHIEVEMENTS };
    return { data: [] };
  });
  const second = renderPage();
  await screen.findByRole("heading", { level: 1 });
  expect(screen.queryByTestId("profile-tab-honours")).toBeNull();
  second.unmount();

  const honour = { kind: "honorary", kind_label: "Ehrenmitgliedschaft", title: "Ehrenmitglied", years: 0, label: "Aufbau der Jugendarbeit", given_on: "2026-05-01" };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: { ...PROFILE, honours: [honour] } };
    if (url === "/achievements/user/u1") return { data: ACHIEVEMENTS };
    return { data: [] };
  });
  renderPage();
  const tab = await screen.findByTestId("profile-tab-honours");
  expect(tab).toHaveTextContent("Ehrungen (1)");
  fireEvent.click(tab);
  expect(screen.getByTestId("public-profile-honours")).toHaveTextContent("EhrenmitgliedschaftEhrenmitgliedAufbau der JugendarbeitVerliehen am Fr 1. Mai");
  expect(screen.getByTestId("public-profile-honours")).not.toHaveTextContent("Darf aufs Profil");
});



// Ein Profil, ein Aufbau (#1149): dieselben Reiter wie in der App, im eigenen Profil der Kasten „Nur für dich“, das
// Zahnrad zu den Einstellungen und der Schalter „So sehen dich andere“.
test("dieselben Reiter in derselben Reihenfolge wie in der App; „Erfolge“ statt „Achievements“", async () => {
  authState.user = null;
  mockApi();
  renderPage();
  await screen.findByRole("heading", { level: 1 });
  const tabs = screen.getAllByTestId(/^profile-tab-/).map((node) => node.textContent.replace(/ \(\d+\)$/, ""));
  // Andere sehen nur Reiter mit Inhalt (#1268): Paula hat keine Auszeichnungen und keine Ehrungen.
  expect(tabs).toEqual(["Übersicht", "Erfolge", "Referenzen", "Teams"]);
  expect(profileTabs({ own: true, clubMember: true }).map(([, label]) => label)).toEqual(["Übersicht", "Erfolge", "Trophäen", "Referenzen", "Teams", "Ehrungen"]);
  expect(screen.getByTestId("profile-stat-badges")).toHaveTextContent("Erfolge");
  expect(screen.queryByTestId("profile-private-box")).toBeNull();
  expect(screen.queryByTestId("profile-as-others")).toBeNull();
  expect(screen.queryByTestId("profile-settings")).toBeNull();
});

test("eigenes Profil: „Nur für dich“, Zahnrad, eigene Erfolge - und „So sehen dich andere“ zeigt nur das Öffentliche", async () => {
  authState.user = { id: "u1", username: "paula" };
  try {
    mockApi();
    renderPage();
    expect(await screen.findByTestId("profile-private-box")).toBeInTheDocument();
    expect(screen.getByTestId("profile-settings")).toHaveAttribute("href", "/einstellungen/profil");
    fireEvent.click(screen.getByTestId("profile-tab-badges"));
    expect(screen.getByTestId("profile-own-achievements")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("profile-as-others-switch"));
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/users/public/paula", { params: { view_as: "public" } }));
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByTestId("profile-private-box")).toBeNull();
    fireEvent.click(screen.getByTestId("profile-tab-badges"));
    expect(screen.queryByTestId("profile-own-achievements")).toBeNull();
  } finally {
    authState.user = null;
  }
});

test("?tab=achievements öffnet die Erfolge - auch die alten Links von /profile", async () => {
  authState.user = { id: "u1", username: "paula" };
  try {
    mockApi();
    render(
      <MemoryRouter initialEntries={["/u/paula?tab=achievements"]}>
        <Routes><Route path="/u/:username" element={<PublicProfilePage />} /></Routes>
      </MemoryRouter>
    );
    expect(await screen.findByTestId("profile-own-achievements")).toBeInTheDocument();
    expect(screen.getByTestId("profile-tab-badges").className).toMatch(/(?:^|\s)text-brand(?:\s|$)/);
  } finally {
    authState.user = null;
  }
});

// Lange Namen (#1218): auch im Spielerprofil höchstens zwei Zeilen, lange Namen eine Stufe kleiner.
test("Spielerprofil: ein Name mit 24 Zeichen kommt eine Stufe kleiner", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: { ...PROFILE, display_name: "NachtfalkeDerSuperliga24" } };
    if (url === "/streams/live") return { data: [] };
    if (url === "/achievements/user/u1") return { data: ACHIEVEMENTS };
    return { data: [] };
  });
  renderPage();
  const name = await screen.findByTestId("profile-head-name");
  expect(name).toHaveTextContent("NachtfalkeDerSuperliga24");
  expect(name.className).toContain("tls-head-name tls-head-name--long");
  // Seitentitel der Schrift-Treppe (#1302) - die kleinere Stufe am Handy kommt von tls-head-name--long (index.css).
  expect(name.className).toContain("tls-type-title");
});

// Profile ohne Nullen (#1268): Kennzahlen nur über null, kein Reiter mit „(0)“ für andere, das eigene Profil behält
// leere Reiter mit einem Satz, was man tun kann.
const EMPTY_PROFILE = {
  ...PROFILE, bio: "", twitch_handle: "", show_twitch_embed: false, is_club_member: false, teams: [], tournaments: [], f1_bests: [],
  stats: { points: 40, wins: 0, top3: 1, tournaments: 0, fast_laps: 2, twitch_live_sessions: 0 },
  references: { stats: { total: 1, tournaments: 0, fastlaps: 1, wins: 0, podiums: 1 }, items: [{ id: "ref-fast", kind: "fastlap", title: "Hotlap", subtitle: "Monza", rank: 3, time_str: "1:20.000", target_id: "hotlap" }] },
};

function mockEmptyProfile() {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: EMPTY_PROFILE };
    if (url === "/achievements/user/u1") return { data: { groups: [], awards: [] } };
    return { data: [] };
  });
}

test("Zahlenleiste ohne Nullen: Podium mit Fast-Lap-Platz, keine Siege 0", async () => {
  mockEmptyProfile();
  renderPage();
  await screen.findByRole("heading", { level: 1 });
  expect(screen.getByTestId("profile-stat-top3")).toHaveTextContent("1");
  expect(screen.getByTestId("profile-stat-points")).toHaveTextContent("40");
  expect(screen.getByTestId("profile-stat-fastlaps")).toHaveTextContent("2");
  for (const key of ["wins", "tournaments", "badges", "streams"]) expect(screen.queryByTestId(`profile-stat-${key}`)).toBeNull();
  fireEvent.click(screen.getByTestId("profile-tab-references"));
  expect(screen.getByTestId("profile-reference-stat-podiums")).toHaveTextContent("1");
  expect(screen.queryByTestId("profile-reference-stat-wins")).toBeNull();
});

test("andere sehen keine leeren Reiter und kein „(0)“", async () => {
  mockEmptyProfile();
  renderPage();
  await screen.findByRole("heading", { level: 1 });
  const labels = screen.getAllByTestId(/^profile-tab-/).map((node) => node.textContent);
  expect(labels).toEqual(["Übersicht", "Referenzen (1)"]);
  expect(labels.join(" ")).not.toMatch(/\(0\)/);
});

test("eigenes Profil: leere Reiter bleiben, ohne „(0)“, mit einem Satz und Link", async () => {
  authState.user = { id: "u1", username: "paula" };
  try {
    mockEmptyProfile();
    renderPage();
    await screen.findByTestId("profile-private-box");
    expect(screen.getByTestId("profile-tab-teams")).toHaveTextContent(/^Teams$/);
    expect(screen.getByTestId("profile-tab-awards")).toHaveTextContent(/^Trophäen$/);
    fireEvent.click(screen.getByTestId("profile-tab-teams"));
    const empty = screen.getByTestId("profile-teams-empty");
    expect(empty).toHaveTextContent("Noch kein Team – Teams entdecken");
    expect(within(empty).getByRole("link", { name: "Teams entdecken" })).toHaveAttribute("href", "/teams");
  } finally {
    authState.user = null;
  }
});

test("ein Reiter aus der Adresse, den andere nicht sehen, fällt auf die Übersicht zurück", async () => {
  mockEmptyProfile();
  render(
    <MemoryRouter initialEntries={["/u/paula?tab=teams"]}>
      <Routes><Route path="/u/:username" element={<PublicProfilePage />} /></Routes>
    </MemoryRouter>
  );
  await screen.findByRole("heading", { level: 1 });
  expect(screen.getByTestId("profile-tab-overview").className).toMatch(/(?:^|\s)text-brand(?:\s|$)/);
  expect(screen.queryByTestId("profile-teams-empty")).toBeNull();
});

// Vereinsprofil (#1267): nur bei verbundenem Vereinsprofil ein Hinweis mit Funktion und Link - sonst nichts.
test("Vereinsmitglied mit Vereinsprofil: Hinweis mit Funktion und Link zur Vereinsseite", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/users/public/paula") return { data: { ...PROFILE, club_profile_slug: "paula-b", club_role_title: "Kassierin" } };
    return { data: [] };
  });
  renderPage();
  const hint = await screen.findByTestId("profile-club-hint");
  expect(hint).toHaveTextContent("Vereinsmitglied · Kassierin");
  expect(hint).toHaveAttribute("href", "/members/paula-b");
});

test("ohne verbundenes Vereinsprofil kein Hinweis", async () => {
  mockApi();
  renderPage();
  await screen.findByTestId("profile-identity");
  expect(screen.queryByTestId("profile-club-hint")).toBeNull();
});

test("Vereinsprofil ohne eigene Funktion: nur „Vereinsmitglied“", async () => {
  apiMock.get.mockImplementation(async (url) => (url === "/users/public/paula" ? { data: { ...PROFILE, club_profile_slug: "paula-b", club_role_title: "Mitglied" } } : { data: [] }));
  renderPage();
  expect(await screen.findByTestId("profile-club-hint")).toHaveTextContent(/^Vereinsmitglied$/);
});

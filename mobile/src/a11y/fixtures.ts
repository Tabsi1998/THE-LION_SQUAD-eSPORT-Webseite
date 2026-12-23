// Erfundene Testdaten für die Barrierefreiheits-Prüfung (#1155): lange Namen und Listen mit acht Personen, damit die
// Prüfung mit großer Schrift volle Screens sieht und nicht nur leere Zustände. Keine echten Personen.

const NAMES = [
  "KiwiKomet der Unaufhaltsame",
  "NeonFalke aus dem Mühlviertel",
  "Sternenstaub Lena Zweitausendsieben",
  "Donnerbüffel Maximilian",
  "Pixelpirat Hochgeschwindigkeit",
  "Morgenrot Gamer Oberösterreich",
  "Schattenläufer der Nordkurve",
  "Quantenquokka mit Turbo",
];
const START = "2026-11-14T09:00:00+01:00";
const END = "2026-11-16T18:00:00+01:00";
// Das Event läuft gerade (#2676, Review): begonnen, Einlass offen, Ende in der Zukunft - relativ zu jetzt, damit die Seite nie
// zum Rückblick wird und die Prüfung die Gesichter samt Häkchen und „Fehlt noch“ sieht.
const HOUR_MS = 60 * 60 * 1000;
const hoursFromNow = (hours: number) => new Date(Date.now() + hours * HOUR_MS).toISOString();
const EVENT_START = hoursFromNow(-2);
const EVENT_END = hoursFromNow(48);
export const LONG_TEAM = "Lions Rocket Academy Oberösterreich Nord";

export const people = NAMES.map((name, index) => ({
  id: `p${index + 1}`,
  user_id: `p${index + 1}`,
  username: `spieler${index + 1}`,
  display_name: name,
  name,
  avatar_url: null,
}));
const ids = people.map((person) => person.id);

const tournament = {
  id: "x1", slug: "x1", title: "Herbst-LAN 2026 · EA SPORTS FC 26 Cup der langen Namen", status: "registration_open",
  game_name: "EA SPORTS FC 26", game: { name: "EA SPORTS FC 26", display_name: "EA SPORTS FC 26" }, start_date: START, end_date: END,
  participant_count: 8, max_participants: 16, participants: NAMES, format_label: "Single Elimination", team_mode: "solo",
  registration_enabled: true, matches: [], standings: NAMES.map((name, index) => ({ rank: index + 1, name, points: 24 - index * 3 })),
};
const event = {
  id: "x1", slug: "x1", title: "Vereinsabend mit sehr langer Bezeichnung im Herbst", name: "Vereinsabend mit sehr langer Bezeichnung im Herbst",
  start_date: EVENT_START, end_date: EVENT_END, location: "Vereinsheim Linz-Urfahr, Halle 2", status: "live", public_phase: { state: "live", label: "Läuft" },
  visibility: "public", has_registration: true, participant_view: "public", max_participants: 30,
  // Gesichter (#2676): acht Angemeldete mit langen Namen, einer mit Begleitung; beim Einlass zwei da, die anderen „Fehlt noch“.
  registrations: people.map((person, index) => ({
    id: person.id, user_id: person.id, display_name: person.display_name, status: index < 2 ? "checked_in" : "registered",
    seat_count: index ? 1 : 3, companion_count: index ? 0 : 2,
  })),
  registration_summary: { registered_count: 8, reserved_seats: 10, checked_in_seats: 4, admission_active: true, spots_left: 20, waitlist_count: 1 },
  waitlist_registrations: [{ id: "w1", user_id: "w1", display_name: "Wartelisten-Wombat aus dem Innviertel", status: "waitlist", seat_count: 1 }],
};
// „Mein Dienst“ (#2635): zwei Dienste mit Pause, Aufgaben und Telefon, der ganze Plan mit langen Namen.
const dutyArea = (id: string, name: string, mine: boolean) => ({
  id, name, color: null, description: "Bänder ausgeben und Fragen beantworten.", tasks: ["Bänder ausgeben", "Garderobe im Blick behalten"],
  place: "Haupteingang beim großen Parkplatz", location: "Messehalle Linz", contact_name: NAMES[3], contact_phone: mine ? "+43 660 1234567" : null, mine,
});
const duty = {
  event: { id: "x1", name: event.name, slug: "x1", status: "scheduled", cancelled: false, url: "/events/x1",
    days: [{ date: "2026-11-14", kind: "event", start_at: START, end_at: "2026-11-14T22:00:00+01:00" }] },
  published_at: "2026-11-01T18:00:00+01:00",
  first_seen: false,
  mine: [
    { id: "d1", kind: "duty", area_id: "a1", event_day: "2026-11-14", start_at: "2026-11-14T10:00:00+01:00", end_at: "2026-11-14T14:00:00+01:00", minutes: 240 },
    { id: "d2", kind: "break", area_id: "a1", event_day: "2026-11-14", start_at: "2026-11-14T12:00:00+01:00", end_at: "2026-11-14T12:30:00+01:00", minutes: 30 },
  ],
  areas: [dutyArea("a1", "Einlass und Garderobe am Haupteingang", true), dutyArea("a2", "Bar", false)],
  // Zwei Plan-Tage (Review): die Tagesauswahl ist dann zu sehen und wird mitgeprüft.
  plan: [
    { date: "2026-11-14", areas: [
      { area_id: "a1", blocks: people.slice(0, 4).map((person, index) => ({ id: `pl${index}`, kind: "duty", start_at: "2026-11-14T10:00:00+01:00", end_at: "2026-11-14T14:00:00+01:00", name: person.name, me: index === 0 })) },
      { area_id: "a2", blocks: people.slice(4).map((person, index) => ({ id: `pb${index}`, kind: "duty", start_at: "2026-11-14T14:00:00+01:00", end_at: "2026-11-15T01:00:00+01:00", name: person.name, me: false })) },
    ] },
    { date: "2026-11-15", areas: [
      { area_id: "a2", blocks: people.slice(0, 3).map((person, index) => ({ id: `pc${index}`, kind: index === 2 ? "break" : "duty", start_at: "2026-11-15T12:00:00+01:00", end_at: "2026-11-15T18:00:00+01:00", name: person.name, me: index === 0 })) },
    ] },
  ],
};
const track = { id: "tr1", name: "Autodromo Nazionale Monza", country: "Italien" };
const challenge = {
  id: "x1", slug: "x1", title: "Fast Lap Herbst-Challenge auf dem Autodromo Nazionale Monza", status: "active", start_date: START,
  end_date: END, participant_count: 8, track_count: 1, tracks: [track],
};
const leaderboard = {
  challenge, track,
  entries: people.map((person, index) => ({
    user_id: person.id, username: person.username, display_name: person.display_name, time_ms: 81234 + index * 321,
    time_str: `1:2${index}.234`, rank: index + 1, gap_str: index ? `+${index}.321` : "", attempts: 3, points: 25 - index * 3,
  })),
};
const squad = { id: "s1", team_id: "x1", name: "Herbst-LAN Squad mit sehr langem Namen", members: people, member_ids: ids, status: "active", game: "Rocket League" };
const team = {
  id: "x1", name: LONG_TEAM, tag: "LRAN", description: "Wir spielen jeden Donnerstag.", is_public: true, is_member: true, member_count: 8,
  squad_count: 1, leader: people[0], leader_id: "p1", co_leader_ids: ["p2"], member_ids: ids, can_manage: true, my_role: "leader",
  members: people, squads: [squad],
};
const news = {
  id: "x1", slug: "x1", title: "Rückblick auf die Herbst-LAN mit einer sehr langen Überschrift", excerpt: "So war das Wochenende in der Halle.",
  content: "Text", category: "Verein", published_at: "2026-10-01T10:00:00+02:00",
};
const album = { id: "x1", slug: "x1", title: "Herbst-LAN 2026 · Fotos aus der großen Halle", photo_count: 0, photos: [] };
export const notifications = [
  { id: "n1", kind: "tournament_reminder", title: "Dein Match im FC 26 Cup der langen Namen beginnt gleich", body: "Station 3 · Switch 2", read: false, created_at: "2026-10-08T09:00:00+02:00" },
  { id: "n2", kind: "team_invite", title: `Einladung ins Team ${LONG_TEAM}`, body: "Von NeonFalke aus dem Mühlviertel", read: true, created_at: "2026-10-07T18:30:00+02:00" },
];
const prizes = [
  { id: "z1", status: "ready", place: 1, place_label: "1. Platz", prize_label: "Gutschein für das Vereinsheim mit langem Namen", tournament_title: tournament.title, source_type: "tournament" },
  { id: "z2", status: "picked_up", place: 2, place_label: "2. Platz", prize_label: "Controller", fastlap_challenge_title: challenge.title, source_type: "fastlap" },
  { id: "z3", status: "open", place: 3, place_label: "3. Platz", prize_label: "Vereinsschal", tournament_title: tournament.title, source_type: "tournament" },
];
const chats = {
  items: [
    { key: "team:x1", kind: "team", target_id: "x1", title: LONG_TEAM, subtitle: "Team-Chat", tag: "LRAN", unread_count: 2, last_message: { text: "Bis Donnerstag!", author: NAMES[1] } },
    { key: "direct:p3", kind: "direct", target_id: "p3", title: NAMES[2], subtitle: "Direktnachricht", username: "spieler3", unread_count: 0, last_message: { text: "GG", author: NAMES[2] } },
  ],
  unread_total: 2,
};
const publicList = people.map((person) => ({ ...person, favorite_games: ["EA SPORTS FC 26", "Rocket League"], achievement_level: { title: "Rudel", level: 12 } }));
const leaders = people.map((person, index) => ({ ...person, rank: index + 1, points: 900 - index * 70, level: 20 - index, title: index ? "Jäger" : "Silbermähne" }));
const publicProfile = { id: "p1", username: "spieler1", display_name: NAMES[0], role: "player", bio: "Spielt am liebsten FC 26.", awards: [], honours: [] };
// Meine Ligen (#1643): zwei Co-Teams mit langen Namen, eines mit allen Aufgaben einer Seite.
const myLeagues = {
  leagues: [
    { registration_id: "l1", squad_name: LONG_TEAM, league: { name: "Probe-Liga der langen Namen" }, season: { name: "Season 2" }, staffel: "A",
      badge: { level: 1, nickname: "Elite" }, link: "/liga/probe/season-2#staffel-a", rank: 2, of: 8, zone: "promotion", zone_label: "Aufstieg",
      next_match: { match_id: "x1", opponent: NAMES[1], scheduled_at: "2026-10-09T18:00:00Z" }, can_act: true,
      tasks: [{ kind: "veto", match_id: "x1", at: "2026-10-09T17:50:00Z", opponent: NAMES[1] },
        { kind: "schedule", match_id: "x2", at: "2026-10-12T18:00:00Z", opponent: NAMES[2] }] },
    { registration_id: "l2", squad_name: "Kader B", league: { name: "Probe-Liga" }, season: { name: "Season 2" }, badge: { level: 3 },
      rank: null, of: 6, next_match: { opponent: NAMES[3], matchday: 4 }, can_act: false, tasks: [] },
  ],
  next_match: { match_id: "x1", opponent: NAMES[1], scheduled_at: "2026-10-09T18:00:00Z", squad_name: LONG_TEAM, badge: { level: 1 } },
};
const dashboard = {
  me: { tournaments: [tournament], events: [event], matches: [], staff_matches: [], actions: [] },
  public: { tournaments: [tournament], events: [event] },
  news: [news],
  streams: [],
  season: null,
  stats: { my_tournaments: 1, my_events: 1, open_matches: 0, staff_matches: 0, open_actions: 0, news: 1, public_tournaments: 1, public_events: 1, live_streams: 0 },
};

const FIXTURES: Array<[RegExp, unknown]> = [
  [/^\/mobile\/dashboard$/, dashboard],
  [/^\/mobile\/leagues$/, myLeagues],
  [/^\/tournaments$/, [tournament, { ...tournament, id: "x2", slug: "x2", status: "running" }]],
  [/^\/events$/, [event]],
  [/^\/f1\/challenges$/, [challenge]],
  [/^\/f1\/challenges\/[^/]+\/leaderboard$/, leaderboard],
  [/^\/teams(\/my)?$/, [team]],
  [/^\/teams\/[^/]+\/squads$/, [squad]],
  [/^\/teams\/[^/]+\/overview$/, { upcoming: [], recent: [] }],
  [/^\/teams\/[^/]+\/level$/, { level: 3 }],
  [/^\/news$/, [news]],
  [/^\/gallery$/, [album]],
  [/^\/mobile\/notifications$/, notifications],
  [/^\/prizes\/me$/, prizes],
  [/^\/users\/public-list$/, publicList],
  [/^\/chats$/, chats],
  [/^\/achievements\/leaderboard$/, leaders],
  [/^\/me\/awards$/, { awards: [] }],
  [/^\/mobile\/profile\/references$/, { items: [], stats: { total: 0, tournaments: 0, fastlaps: 0, wins: 0, podiums: 0 } }],
  [/^\/achievements\/me$/, { groups: [] }],
  [/^\/tournaments\/[^/]+$/, tournament],
  [/^\/events\/[^/]+$/, event],
  [/^\/events\/[^/]+\/dienst$/, duty],
  // „Mein Dienst“ in Mein Bereich (#2635): zwei Events, eines neu, eines abgesagt.
  [/^\/users\/me\/duty$/, { assignments: [], rosters: [
    { kind: "roster", id: "x1", title: event.name, slug: "x1", url: "/events/x1/dienst", starts_at: EVENT_START, blocks: 2, unseen: true, cancelled: false, parent: "Herbst-LAN 2026 mit langem Namen" },
    { kind: "roster", id: "x2", title: "Sommerfest am See", slug: "x2", url: "/events/x2/dienst", starts_at: null, blocks: 1, unseen: false, cancelled: true, parent: null },
  ] }],
  [/^\/f1\/challenges\/[^/]+$/, challenge],
  [/^\/teams\/[^/]+$/, team],
  [/^\/news\/[^/]+$/, news],
  [/^\/gallery\/[^/]+$/, album],
  [/^\/users\/public\/[^/]+$/, publicProfile],
];

/** Die Testantwort für eine Adresse - unbekannte Listen bleiben leer. */
export function fixtureFor(url: string): unknown {
  const path = url.split("?")[0];
  const hit = FIXTURES.find(([pattern]) => pattern.test(path));
  return hit ? hit[1] : [];
}

import { todayFacts, todayItems } from "@/lib/homeToday";
import { RACING_PROFILE, SERIES_PROFILE } from "@/lib/seriesKinds.fixture";

// „Heute im Einsatz“ auf der Startseite (#1753): nur, was heute ansteht - mit Runde, Uhrzeit und gemeldeten Vereinsleuten.

const item = (extra = {}) => ({
  lineage: { title: "Probe Monatscup", slug: "probe-monatscup", kind: "series" },
  series: { season: "2026", season_slug: "2026" },
  next: { code: "Q2", title: "", club_day: "2026-11-09", state: "today", time: "20:00" },
  today: true,
  club_count: 2,
  ...extra,
});

test("nur Saisons mit heutigem Termin, unvollständige fallen weg", () => {
  expect(todayItems({ items: [item(), item({ today: false }), { today: true }] })).toHaveLength(1);
  expect(todayItems({})).toEqual([]);
  expect(todayItems(null)).toEqual([]);
});

test("Runde je Art, Uhrzeit, gemeldete Vereinsleute", () => {
  expect(todayFacts(item())).toEqual(["Runde Q2", "20:00 Uhr", "2 Vereinsspieler"]);
  expect(todayFacts(item({ lineage: { kind: "racing" }, club_count: 1 }))).toEqual(["Rennen Q2", "20:00 Uhr", "1 Vereinsfahrer"]);
  expect(todayFacts(item({ lineage: { kind: "team_league" }, next: { title: "Spieltag gegen Probe", state: "today" }, club_count: 0 }))).toEqual(["Spieltag gegen Probe"]);
});

test("Art-Profil (#2024): Turniertag statt Runde, Vereinsleute aus dem Profil", () => {
  expect(todayFacts(item({ profile: SERIES_PROFILE }))).toEqual(["Turniertag Q2", "20:00 Uhr", "2 Vereinsspieler"]);
  expect(todayFacts(item({ lineage: { kind: "racing" }, profile: RACING_PROFILE, club_count: 1 }))).toEqual(["Rennen Q2", "20:00 Uhr", "1 Vereinsfahrer"]);
});

test("Runde mit Läufen (#1930): der heutige Lauf statt des Worts „Rennen“", () => {
  const next = { code: "R3", session: "Qualifying", club_day: "2026-11-09", state: "today", time: "20:00" };
  expect(todayFacts(item({ lineage: { kind: "racing" }, next, club_count: 2 }))).toEqual(["R3 · Qualifying", "20:00 Uhr", "2 Vereinsfahrer"]);
});

test("Team-Liga ausgebaut (#2025): ein Gegner aus einer älteren Antwort erscheint nicht mehr", () => {
  const league = item({ lineage: { kind: "team_league" }, next: { code: "ST4", state: "today", time: "20:30", opponent: "Probe Falken", at_home: false }, club_count: 0 });
  expect(todayFacts(league)).toEqual(["Spieltag ST4", "20:30 Uhr"]);
});

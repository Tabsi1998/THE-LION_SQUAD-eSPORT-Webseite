import { poolGroups, tournamentPoolSections } from "./mapPools";

// Map-Pools (#1616) - dieselben Regeln wie im Web (frontend/src/lib/mapPools.js). Nur erfundene Namen.

const IMG = "/api/static/uploads/hafenkante.webp";

test("Map-Pool einer Saison: eine Gruppe ohne Überschrift, Maps ohne Namen fallen weg", () => {
  const pool = { modes: [{ mode: null, label: "Alle Maps", maps: [{ map_id: "hafen", name: "Hafenkante", image_url: IMG }, { map_id: "glut", name: "Glutsenke", image_url: null }, { map_id: "leer", name: "" }] }] };
  expect(poolGroups(pool)).toEqual([{ key: "alle-0", heading: "", count: "2 Maps", maps: [{ key: "hafen", name: "Hafenkante", image: IMG }, { key: "glut", name: "Glutsenke", image: "" }] }]);
  expect(poolGroups(null)).toEqual([]);
  expect(poolGroups({ modes: [{ mode: "snd", maps: [] }] })).toEqual([]);
});

test("Map-Pools eines Turniers: der des Turniers und je Phase mit eigenem Pool", () => {
  const pool = (name: string) => ({ modes: [{ mode: "snd", label: "Suchen & Zerstören", maps: [{ map_id: name, name }] }] });
  const sections = tournamentPoolSections({ tournament: pool("Hafenkante"), stages: [{ stage_id: "s1", name: "Gruppenphase", pool: { ...pool("Hafenkante"), origin: "tournament" } }, { stage_id: "s2", name: "Finale", pool: { ...pool("Glutsenke"), origin: "stage" } }] });
  expect(sections.map((section) => [section.title, section.groups[0].heading, section.groups[0].count])).toEqual([["Map-Pool", "Suchen & Zerstören", "1 Map"], ["Map-Pool · Finale", "Suchen & Zerstören", "1 Map"]]);
  expect(tournamentPoolSections(null)).toEqual([]);
});

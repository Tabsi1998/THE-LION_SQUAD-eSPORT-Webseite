import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { hilfeThema } from "./index";
import { TOUREN, TOUREN_GESEHEN_KEY, merkeTour, tourGesehen, tourSchritte } from "./touren";

// Geführte Tour (#2296): Jede Tour zeigt nur Schritte, die es in der FAQ gibt, und jedes Ziel steht wirklich als
// data-testid im Code. Benennt jemand einen Schritt oder ein Ziel um, wird dieser Test rot, statt dass die Tour still
// einen Schritt verliert oder ins Leere zeigt.

const SRC = resolve(__dirname, "..");

function sources(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sources(path);
    return /\.jsx?$/.test(name) && !/\.test\./.test(name) ? [path] : [];
  });
}

test("jeder Tour-Schritt steht im FAQ-Thema, jedes Ziel als data-testid im Code", () => {
  const code = sources(SRC).map((file) => readFileSync(file, "utf8")).join("\n");
  for (const [id, def] of Object.entries(TOUREN)) {
    const thema = hilfeThema(def.thema);
    expect(thema, id).toBeTruthy();
    expect(def.titel, id).toBeTruthy();
    expect(tourSchritte(def, thema).map((s) => s.id), id).toEqual(def.schritte.map((s) => s.schritt));
    // Als data-testid direkt oder als testId, den ein Baustein weiterreicht (z. B. ParticipantsPicker).
    const steht = (ziel) => [`data-testid="${ziel}"`, `testId="${ziel}"`, `testId = "${ziel}"`].some((form) => code.includes(form));
    for (const { ziel } of def.schritte) if (ziel) expect(steht(ziel), `${id}: ${ziel}`).toBe(true);
  }
});

test("jede Tour im Code gibt es, und jede Tour hängt an einer Seite", () => {
  const code = sources(SRC).map((file) => readFileSync(file, "utf8")).join("\n");
  const used = new Set();
  for (const match of code.matchAll(/<TourButton id="([^"]+)"/g)) used.add(match[1]);
  for (const match of code.matchAll(/<TourButton id=\{[^}]*\?\s*"([^"]+)"\s*:\s*"([^"]+)"\}/g)) used.add(match[1]).add(match[2]);
  expect([...used].sort()).toEqual(Object.keys(TOUREN).sort());
});

test("Texte kommen aus der FAQ: Titel, Text und Hinweis wie im Thema", () => {
  const [erster] = tourSchritte(TOUREN["team-erstellen"], hilfeThema("team-und-co-team"));
  expect(erster).toMatchObject({ id: "team-erstellen", titel: "Team erstellen öffnen", ziel: "team-create-open" });
  expect(erster.text).toContain("Team erstellen");
  // Unbekannte Schritte fallen weg statt eine leere Karte zu zeigen.
  expect(tourSchritte({ schritte: [{ schritt: "gibt-es-nicht", ziel: null }] }, hilfeThema("turniere"))).toEqual([]);
});

function fakeStorage(initial = null) {
  const data = new Map(initial == null ? [] : [[TOUREN_GESEHEN_KEY, initial]]);
  return { getItem: (key) => data.get(key) ?? null, setItem: (key, value) => data.set(key, String(value)), data };
}

test("„schon gesehen“ merkt sich der Browser, kaputter oder fehlender Speicher stört nicht", () => {
  const storage = fakeStorage();
  expect(tourGesehen("check-in", storage)).toBe(false);
  merkeTour("check-in", storage);
  merkeTour("check-in", storage);
  expect(JSON.parse(storage.data.get(TOUREN_GESEHEN_KEY))).toEqual(["check-in"]);
  expect(tourGesehen("check-in", storage)).toBe(true);
  expect(tourGesehen("check-in", fakeStorage("{kaputt"))).toBe(false);
  expect(tourGesehen("check-in", null)).toBe(false);
  const full = { getItem: () => null, setItem: () => { throw new Error("voll"); } };
  expect(() => merkeTour("check-in", full)).not.toThrow();
});

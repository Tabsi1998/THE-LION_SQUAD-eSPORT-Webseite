import { readFileSync } from "node:fs";
import path from "node:path";
import { AVATAR_TONES, avatarInitials, avatarTone } from "./avatarPlaceholder";

// Platzhalter-Bilder (#1319): Web und App rechnen dasselbe. Die festen Werte hier stehen genauso in der App
// (mobile/src/lib/avatarPlaceholder.test.ts) - ändert jemand die Rechnung auf einer Seite, wird der Test der anderen rot.

const LETTERS = [
  ["Neon Falke", "NF"],
  ["NeonFalke", "NF"],
  ["kiwi", "KI"],
  ["Max", "MA"],
  ["KartKönigin", "KK"],
  ["Ölfan", "ÖL"],
  ["ölfan", "ÖL"],
  ["straße", "ST"],
  ["Émile Zola", "ÉZ"],
  ["lions_academy", "LA"],
  ["Joey Jo-Jo Junior", "JJ"],
  ["c1resa", "C1"],
  ["[LSQ] Tabsi", "LT"],
  ["🦁 Löwenherz", "LÖ"],
  ["Lena 🦁 Stern", "LS"],
  ["🦁", "?"],
  ["  ", "?"],
  ["", "?"],
];

const TONES_BY_ID = [
  ["u1", "tuerkis"],
  ["u2", "sand"],
  ["u3", "cyan"],
  ["u4", "blau"],
  ["u5", "rosa"],
  ["u6", "violett"],
  ["65f0c1a2b3d4e5f601234567", "violett"],
];

const TONES_BY_NAME = [
  ["KiwiKomet", "tuerkis"],
  ["kiwikomet ", "tuerkis"],
  ["Morgenrot", "sand"],
];

test.each(LETTERS)("„%s“ ergibt %s", (name, expected) => {
  expect(avatarInitials(name)).toBe(expected);
});

test("nie mehr als zwei Zeichen, auch mit ß, Emoji und fremder Schrift", () => {
  for (const name of ["ßaß", "💥💥 Boom", "李小龙", "a", "Ääääh Öha"]) {
    expect([...avatarInitials(name)].length).toBeLessThanOrEqual(2);
  }
  expect(avatarInitials("a")).toBe("A");
});

test.each(TONES_BY_ID)("Konto %s hat die Farbe %s", (id, key) => {
  expect(avatarTone({ id }).key).toBe(key);
});

test("die Farbe kommt aus der ID - ein neuer Name ändert sie nicht", () => {
  expect(avatarTone({ id: "u1", name: "NeonFalke" })).toBe(avatarTone({ id: "u1", name: "Ganz Neu" }));
  expect(avatarTone({ id: "u1", name: "NeonFalke" })).toBe(avatarTone({ id: "u1" }));
});

test.each(TONES_BY_NAME)("ohne Konto zählt der Name: „%s“ hat %s", (name, key) => {
  expect(avatarTone({ name }).key).toBe(key);
});

test("sechs ruhige Farben, kein Gold und kein reines Rot", () => {
  expect(AVATAR_TONES.map((tone) => tone.key)).toEqual(["cyan", "violett", "tuerkis", "blau", "rosa", "sand"]);
  for (const tone of AVATAR_TONES) {
    for (const value of [tone.ink, tone.from, tone.to]) expect(value).toMatch(/^#[0-9A-F]{6}$/);
    expect([tone.ink, tone.from, tone.to]).not.toContain("#FFD700");
    expect(tone.ink).not.toMatch(/^#FF[0-3][0-9A-F]{3}$/);
  }
});

test("dieselben sechs Farben in derselben Reihenfolge wie in der App", () => {
  const app = readFileSync(path.resolve(__dirname, "../../../mobile/src/lib/avatarPlaceholder.ts"), "utf8");
  const block = app.slice(app.indexOf("AVATAR_TONES"), app.indexOf("];", app.indexOf("AVATAR_TONES")));
  const rows = [...block.matchAll(/key: "(\w+)", ink: "(#[0-9A-F]{6})", from: "(#[0-9A-F]{6})", to: "(#[0-9A-F]{6})"/g)];
  expect(rows.map(([, key, ink, from, to]) => ({ key, ink, from, to }))).toEqual(AVATAR_TONES);
});

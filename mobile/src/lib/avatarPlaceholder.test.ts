import { AVATAR_TONES, avatarInitials, avatarTone } from "./avatarPlaceholder";

// Platzhalter-Bilder (#1319): Web und App rechnen dasselbe. Die festen Werte hier stehen genauso im Web
// (frontend/src/lib/avatarPlaceholder.test.js) - ändert jemand die Rechnung auf einer Seite, wird der Test der anderen rot.

const LETTERS: Array<[string, string]> = [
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

const TONES_BY_ID: Array<[string, string]> = [
  ["u1", "tuerkis"],
  ["u2", "sand"],
  ["u3", "cyan"],
  ["u4", "blau"],
  ["u5", "rosa"],
  ["u6", "violett"],
  ["65f0c1a2b3d4e5f601234567", "violett"],
];

const TONES_BY_NAME: Array<[string, string]> = [
  ["KiwiKomet", "tuerkis"],
  ["kiwikomet ", "tuerkis"],
  ["Morgenrot", "sand"],
];

test.each(LETTERS)("„%s“ ergibt %s", (name, expected) => {
  expect(avatarInitials(name)).toBe(expected);
});

test("nie mehr als zwei Zeichen, auch mit ß, Emoji und fremder Schrift", () => {
  for (const name of ["ßaß", "💥💥 Boom", "李小龙", "a", "Ääääh Öha", null, undefined]) {
    expect([...avatarInitials(name)].length).toBeLessThanOrEqual(2);
  }
});

test.each(TONES_BY_ID)("Konto %s hat die Farbe %s", (id, key) => {
  expect(avatarTone({ id }).key).toBe(key);
});

test("die Farbe kommt aus der ID - ein neuer Name ändert sie nicht", () => {
  expect(avatarTone({ id: "u1", name: "NeonFalke" })).toBe(avatarTone({ id: "u1", name: "Ganz Neu" }));
});

test.each(TONES_BY_NAME)("ohne Konto zählt der Name: „%s“ hat %s", (name, key) => {
  expect(avatarTone({ name }).key).toBe(key);
});

test("sechs ruhige Farben in der Reihenfolge des Webs", () => {
  expect(AVATAR_TONES.map((tone) => tone.key)).toEqual(["cyan", "violett", "tuerkis", "blau", "rosa", "sand"]);
});

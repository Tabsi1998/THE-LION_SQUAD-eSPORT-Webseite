import { AVATAR_TONES, avatarInitials, avatarTone } from "./avatarPlaceholder";
import EXAMPLES from "./avatarPlaceholder.examples.json";

// Platzhalter-Bilder (#1319): Web und App rechnen dasselbe. Die festen Beispiele liegen in avatarPlaceholder.examples.json,
// die auch der Web-Test liest (frontend/src/lib/avatarPlaceholder.test.js) - ändert jemand die Rechnung und die Beispiele
// nur für eine Seite, wird der Test der anderen rot.

const LETTERS = EXAMPLES.letters as Array<[string, string]>;
const TONES_BY_ID = EXAMPLES.tonesById as Array<[string, string]>;
const TONES_BY_NAME = EXAMPLES.tonesByName as Array<[string, string]>;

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

import { markUpdateSeen, paragraphs, seenUpdateId, sentenceCount, sentenceHint, shouldShowUpdate } from "./memberUpdates";

const NOW = new Date("2026-12-15T10:00:00Z");
const NOTE = { id: "n1", title: "Neu", text: "Das ist neu. Schau rein.", published_at: "2026-12-14T09:00:00Z" };

function fakeWindow() {
  const data = new Map();
  return { localStorage: { getItem: (k) => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)) } };
}

test("eine frische Notiz erscheint, bis sie gelesen ist", () => {
  const win = fakeWindow();
  expect(seenUpdateId(win)).toBeNull();
  expect(shouldShowUpdate(NOTE, seenUpdateId(win), NOW)).toBe(true);
  markUpdateSeen(NOTE, win);
  expect(shouldShowUpdate(NOTE, seenUpdateId(win), NOW)).toBe(false);
  expect(shouldShowUpdate({ ...NOTE, id: "n2" }, seenUpdateId(win), NOW)).toBe(true);
});

test("ohne Notiz, ohne Speicher oder zu alt keine Karte", () => {
  expect(shouldShowUpdate(null, null, NOW)).toBe(false);
  expect(shouldShowUpdate({ ...NOTE, text: " " }, null, NOW)).toBe(false);
  expect(shouldShowUpdate(NOTE, undefined, NOW)).toBe(false);
  expect(seenUpdateId({ get localStorage() { throw new Error("blockiert"); } })).toBeUndefined();
  expect(shouldShowUpdate({ ...NOTE, published_at: "2026-11-01T09:00:00Z" }, null, NOW)).toBe(false);
  expect(shouldShowUpdate({ ...NOTE, published_at: null }, null, NOW)).toBe(false);
});

test("Sätze zählen, Abkürzungen und Versionsnummern nicht als Satzende", () => {
  expect(sentenceCount("")).toBe(0);
  expect(sentenceCount("Ein Satz")).toBe(1);
  expect(sentenceCount("Das ist neu. Schau rein! Gefällt es dir?")).toBe(3);
  expect(sentenceCount("Neu ist z. B. die Karte. Ab Version 1.140.0 lädt alles selbst.")).toBe(2);
});

test("der Hinweis sagt, ob Länge und Satzzahl passen", () => {
  expect(sentenceHint("Ein Satz.")).toEqual({ ok: false, text: "1 Satz · 9/700 Zeichen – mindestens 2 Sätze." });
  expect(sentenceHint("Eins. Zwei.").ok).toBe(true);
  expect(sentenceHint("Eins. Zwei. Drei. Vier. Fünf. Sechs.").text).toMatch(/höchstens 5 Sätze/);
  expect(sentenceHint(`${"Lang ".repeat(150)}. Zwei.`).text).toMatch(/bitte kürzen/);
});

test("Leerzeilen trennen Absätze", () => {
  expect(paragraphs("Eins.\n\nZwei.\nnoch zwei.\n\n\n")).toEqual(["Eins.", "Zwei.\nnoch zwei."]);
});

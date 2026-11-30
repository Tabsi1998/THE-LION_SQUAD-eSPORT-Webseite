import { readFileSync } from "fs";
import { join } from "path";
import { stripHeadingEmoji } from "./headingEmoji";

// Lesetext (#1308): dieselben Fälle wie im Web (frontend/src/lib/headingEmoji.test.js) - ein Emoji am Anfang eines
// Zwischentitels fällt beim Anzeigen weg, Emojis im Text bleiben.

const VS16 = String.fromCharCode(0xfe0f);
const ZWJ = String.fromCharCode(0x200d);
const tagFlag = (code: string) => String.fromCodePoint(0x1f3f4, ...[...code].map((char) => 0xe0000 + char.charCodeAt(0)), 0xe007f);

test("führende Emojis fallen weg, auch mehrere, mit Hautton, Verbinder, Variante und Flagge", () => {
  expect(stripHeadingEmoji("## 🚀 Noch mehr Highlights")).toBe("## Noch mehr Highlights");
  expect(stripHeadingEmoji(`### 🎮🕹${VS16} Nintendo Switch`)).toBe("### Nintendo Switch");
  expect(stripHeadingEmoji("## 👍🏽 Danke")).toBe("## Danke");
  expect(stripHeadingEmoji(`## 👨${ZWJ}👩${ZWJ}👧 Familien-Turnier`)).toBe("## Familien-Turnier");
  expect(stripHeadingEmoji("## 🇦🇹 Staatsmeisterschaft")).toBe("## Staatsmeisterschaft");
  expect(stripHeadingEmoji("# 🏁Start")).toBe("# Start");
  expect(stripHeadingEmoji("###### 🎉 Ganz klein")).toBe("###### Ganz klein");
});

test("Emojis im Fließtext, mitten im Titel und am Ende bleiben stehen", () => {
  const text = "Text 🎮 bleibt\n## Finale 🏆 in Wörgl 🎉\n- 🚀 Liste bleibt\n> 🦁 Zitat bleibt";
  expect(stripHeadingEmoji(text)).toBe(text);
});

test("Ziffern, Rauten und ein Titel nur aus Emojis bleiben; leer bleibt leer", () => {
  expect(stripHeadingEmoji("## 2 Tage voller Spaß")).toBe("## 2 Tage voller Spaß");
  expect(stripHeadingEmoji("## #1 im Westen")).toBe("## #1 im Westen");
  expect(stripHeadingEmoji("## 🎉🎉")).toBe("## 🎉🎉");
  expect(stripHeadingEmoji("")).toBe("");
  expect(stripHeadingEmoji(null)).toBe("");
});

test("jede Zeile für sich", () => {
  expect(stripHeadingEmoji("Einleitung\n\n## 🚀 Erster Teil\nText\n\n### 🎮 Zweiter Teil")).toBe("Einleitung\n\n## Erster Teil\nText\n\n### Zweiter Teil");
});

test("©, ® und ™ bleiben stehen - mit Emoji-Darstellung fallen sie weg", () => {
  expect(stripHeadingEmoji("## © 2025 Lion Squad")).toBe("## © 2025 Lion Squad");
  expect(stripHeadingEmoji("### ® Marke des Vereins")).toBe("### ® Marke des Vereins");
  expect(stripHeadingEmoji("## ™ Turnierserie")).toBe("## ™ Turnierserie");
  expect(stripHeadingEmoji("## 🚀 © 2025 Lion Squad")).toBe("## © 2025 Lion Squad");
  expect(stripHeadingEmoji(`## ©${VS16} 2025 Lion Squad`)).toBe("## 2025 Lion Squad");
});

test("Tag-Flaggen fallen ganz weg, ohne unsichtbaren Rest", () => {
  for (const code of ["gbeng", "gbsct", "gbwls"]) {
    const out = stripHeadingEmoji(`## ${tagFlag(code)} Länderspiel`);
    expect(out).toBe("## Länderspiel");
    expect([...out].some((char) => (char.codePointAt(0) || 0) >= 0xe0000)).toBe(false);
  }
  expect(stripHeadingEmoji(`## ${tagFlag("gbsct")}${tagFlag("gbwls")} Derby`)).toBe("## Derby");
});

test("die Regel schreibt unsichtbare Zeichen als Escapes, nicht als Zeichen in der Quelle", () => {
  const source = readFileSync(join(__dirname, "headingEmoji.ts"), "utf8");
  expect([...source].filter((char) => [0x200d, 0xfe0f, 0x20e3].includes(char.codePointAt(0) || 0))).toEqual([]);
});

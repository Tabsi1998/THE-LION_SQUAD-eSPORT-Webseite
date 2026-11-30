import { hasHeadingEmoji, stripHeadingEmoji } from "./headingEmoji";

// Lesetext (#1308): Ein Emoji am Anfang eines Zwischentitels fällt beim Anzeigen weg - Emojis im Text bleiben.

test("führende Emojis in Zwischentiteln fallen weg, auch mehrere, mit Hautton, Verbinder und Flagge", () => {
  expect(stripHeadingEmoji("## 🚀 Noch mehr Highlights")).toBe("## Noch mehr Highlights");
  expect(stripHeadingEmoji("### 🎮🕹️ Nintendo Switch")).toBe("### Nintendo Switch");
  expect(stripHeadingEmoji("## 👍🏽 Danke")).toBe("## Danke");
  expect(stripHeadingEmoji("## 👨‍👩‍👧 Familien-Turnier")).toBe("## Familien-Turnier");
  expect(stripHeadingEmoji("## 🇦🇹 Staatsmeisterschaft")).toBe("## Staatsmeisterschaft");
  expect(stripHeadingEmoji("# 🏁Start")).toBe("# Start");
});

test("Emojis im Fließtext, mitten im Titel und am Ende bleiben stehen", () => {
  const text = "Text 🎮 bleibt\n## Finale 🏆 in Wörgl 🎉\n- 🚀 Liste bleibt\n> 🦁 Zitat bleibt";
  expect(stripHeadingEmoji(text)).toBe(text);
});

test("Ziffern, Rauten und ein Titel nur aus Emojis bleiben, wie sie sind", () => {
  expect(stripHeadingEmoji("## 2 Tage voller Spaß")).toBe("## 2 Tage voller Spaß");
  expect(stripHeadingEmoji("## #1 im Westen")).toBe("## #1 im Westen");
  expect(stripHeadingEmoji("## 🎉🎉")).toBe("## 🎉🎉");
  expect(stripHeadingEmoji("")).toBe("");
  expect(stripHeadingEmoji(null)).toBe("");
});

test("jede Zeile für sich - Absätze dazwischen bleiben unberührt", () => {
  expect(stripHeadingEmoji("Einleitung\n\n## 🚀 Erster Teil\nText\n\n### 🎮 Zweiter Teil"))
    .toBe("Einleitung\n\n## Erster Teil\nText\n\n### Zweiter Teil");
});

test("Hinweis im Editor nur, wenn ein Zwischentitel wirklich mit einem Emoji beginnt", () => {
  expect(hasHeadingEmoji("Text\n## 🚀 Highlights")).toBe(true);
  expect(hasHeadingEmoji("## Highlights 🚀")).toBe(false);
  expect(hasHeadingEmoji("##  Zwei Leerzeichen")).toBe(false);
  expect(hasHeadingEmoji("Text 🚀 im Absatz")).toBe(false);
  expect(hasHeadingEmoji("## 🎉")).toBe(false);
  expect(hasHeadingEmoji("")).toBe(false);
});

// Review #1308: ©, ® und ™ sind im Text Zeichen, keine Emojis - nur mit der Emoji-Darstellung (U+FE0F) fallen sie weg.
const VS16 = String.fromCharCode(0xfe0f);
test("©, ® und ™ am Anfang bleiben stehen - mit Emoji-Darstellung fallen sie weg", () => {
  expect(stripHeadingEmoji("## © 2025 Lion Squad")).toBe("## © 2025 Lion Squad");
  expect(stripHeadingEmoji("### ® Marke des Vereins")).toBe("### ® Marke des Vereins");
  expect(stripHeadingEmoji("## ™ Turnierserie")).toBe("## ™ Turnierserie");
  expect(stripHeadingEmoji("## 🚀 © 2025 Lion Squad")).toBe("## © 2025 Lion Squad");
  expect(stripHeadingEmoji(`## ©${VS16} 2025 Lion Squad`)).toBe("## 2025 Lion Squad");
  expect(hasHeadingEmoji("## © 2025 Lion Squad")).toBe(false);
  expect(hasHeadingEmoji(`## ™${VS16} Turnierserie`)).toBe(true);
});

// Flaggen von England, Schottland und Wales: schwarze Fahne plus unsichtbare Tag-Zeichen - nichts davon bleibt stehen.
const tagFlag = (code) => String.fromCodePoint(0x1f3f4, ...[...code].map((char) => 0xe0000 + char.charCodeAt(0)), 0xe007f);
test("Tag-Flaggen fallen ganz weg, ohne unsichtbaren Rest", () => {
  for (const code of ["gbeng", "gbsct", "gbwls"]) {
    const out = stripHeadingEmoji(`## ${tagFlag(code)} Länderspiel`);
    expect(out).toBe("## Länderspiel");
    expect([...out].some((char) => char.codePointAt(0) >= 0xe0000)).toBe(false);
  }
  expect(stripHeadingEmoji(`## ${tagFlag("gbsct")}${tagFlag("gbwls")} Derby`)).toBe("## Derby");
});

test("die Regel schreibt unsichtbare Zeichen als Escapes, nicht als Zeichen in der Quelle", async () => {
  const { readFileSync } = await import("node:fs");
  const { join } = await import("node:path");
  const source = readFileSync(join(process.cwd(), "src/lib/headingEmoji.js"), "utf8");
  expect([...source].filter((char) => [0x200d, 0xfe0f, 0x20e3].includes(char.codePointAt(0)))).toEqual([]);
});

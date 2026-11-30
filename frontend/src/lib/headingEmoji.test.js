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

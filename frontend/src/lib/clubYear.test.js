import { formatYearCount, introParagraphs, settingsBody, slideForKey, slidesOf, toggleHidden } from "./clubYear";

// Vereinsjahr in Zahlen (#1959): Schalter, Folien und Tasten der Beamer-Ansicht.

const ORDER = ["members", "events", "fastlap"];

test("Schalter halten die Reihenfolge der Abschnitte", () => {
  expect(toggleHidden([], "fastlap", false, ORDER)).toEqual(["fastlap"]);
  expect(toggleHidden(["fastlap"], "members", false, ORDER)).toEqual(["members", "fastlap"]);
  expect(toggleHidden(["members", "fastlap"], "members", true, ORDER)).toEqual(["fastlap"]);
});

test("gespeichert wird nur die Auswahl", () => {
  expect(settingsBody({ intro: "Hallo", hidden: ["events"], public: 1, extra: 5 })).toEqual({ intro: "Hallo", hidden: ["events"], public: true });
  expect(settingsBody(null)).toEqual({ intro: "", hidden: [], public: false });
});

test("Folien: Titel, je Abschnitt eine, am Ende der Dank - leere Abschnitte gibt es gar nicht", () => {
  const slides = slidesOf({ sections: [{ key: "members" }, { key: "events" }] });
  expect(slides.map((slide) => slide.key)).toEqual(["title", "members", "events", "end"]);
  expect(slidesOf({ sections: [] }).map((slide) => slide.key)).toEqual(["title", "end"]);
  expect(slidesOf(null)).toEqual([]);
});

test("Tasten blättern und bleiben am Rand stehen", () => {
  expect(slideForKey("ArrowRight", 0, 4)).toBe(1);
  expect(slideForKey(" ", 3, 4)).toBe(3);
  expect(slideForKey("ArrowLeft", 0, 4)).toBe(0);
  expect(slideForKey("PageUp", 2, 4)).toBe(1);
  expect(slideForKey("End", 0, 4)).toBe(3);
  expect(slideForKey("Home", 3, 4)).toBe(0);
  expect(slideForKey("a", 1, 4)).toBeNull();
});

test("Einleitung in Absätze", () => {
  expect(introParagraphs(" Eins \n\n Zwei ")).toEqual(["Eins", "Zwei"]);
  expect(introParagraphs("")).toEqual([]);
});

test("Zahlen schreiben sich wie im PDF", () => {
  expect(formatYearCount(1615)).toBe("1.615");
  expect(formatYearCount(96300)).toBe("96.300");
  expect(formatYearCount(1234567)).toBe("1.234.567");
  expect(formatYearCount(37)).toBe("37");
});

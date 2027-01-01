import { readFileSync } from "fs";
import path from "path";
import { newsCategoryColor, newsCategoryColorDark, newsResult, seatsLine, signupItems, splitAfterFirstParagraph, stateLine, textCardSentence, withoutRepeatedBanners } from "./newsCards";

// News-Karten der App (#1912) - dieselben Regeln wie im Web (frontend/src/lib/newsCards.js, NewsTextCard.jsx,
// NewsSignupCard.jsx und splitAfterFirstParagraph in NewsDetailPage.jsx).

test("Satz der Text-Karte: erster Satz des Anrisses, sonst der Titel, ohne Tags", () => {
  expect(textCardSentence({ excerpt: "<p>Wir <b>sind</b> Meister! Mehr dazu bald.</p>", title: "T" })).toBe("Wir sind Meister!");
  expect(textCardSentence({ excerpt: "", title: "Neue Trikots" })).toBe("Neue Trikots");
  expect(textCardSentence({})).toBe("");
});

test("Satz der Text-Karte: lange Sätze am Wortende mit „…“ gekürzt", () => {
  const long = `${"Wort ".repeat(40)}Ende.`;
  const sentence = textCardSentence({ excerpt: long });
  expect(sentence.length).toBeLessThanOrEqual(120);
  expect(sentence.endsWith("Wort…")).toBe(true);
});

test("Fläche je Kategorie: dunkle Fassung, sonst Grau", () => {
  expect(newsCategoryColorDark("tournaments")).toBe("#1C6D94");
  expect(newsCategoryColorDark("events")).toBe("#7655CC");
  expect(newsCategoryColorDark("members")).toBe("#85690A");
  expect(newsCategoryColorDark("sonstiges")).toBe("#3A3A44");
  expect(newsCategoryColorDark(undefined)).toBe("#3A3A44");
});

test("Schrift je Kategorie wie im Web: dieselben Werte wie docs/category-colors.json, sonst Grau", () => {
  const shared = JSON.parse(readFileSync(path.join(__dirname, "../../../docs/category-colors.json"), "utf8"));
  for (const [key, color] of Object.entries(shared.newsCategories as Record<string, string>)) {
    expect({ key, color: newsCategoryColor(key === "other" ? "sonstiges" : key) }).toEqual({ key, color });
  }
  expect(newsCategoryColor("announcement")).toBe(shared.roles.quiet);
  expect(newsCategoryColor(undefined)).toBe(shared.roles.quiet);
});

test("Sieger nur, wenn der Server ihn mitliefert", () => {
  expect(newsResult({ result: { winner: "Lion Alpha", tournament: "Herbst-Cup" } })).toEqual({ winner: "Lion Alpha", tournament: "Herbst-Cup" });
  expect(newsResult({ result: { winner: "" } })).toBeNull();
  expect(newsResult({})).toBeNull();
});

test("Anmelde-Karten: nur verknüpfte Turniere und Events mit Stand, höchstens drei", () => {
  const signup = { state: "open" as const };
  const items = signupItems({
    linked_tournaments: [
      { id: "t1", slug: "cup", title: "Cup", signup },
      { id: "t2", title: "Ohne Stand" },
      { id: "t3", title: "Zwei", signup },
    ],
    linked_events: [{ id: "e1", slug: "lan", name: "LAN", signup }, { id: "e2", name: "Noch eins", signup }],
  });
  expect(items.map((item) => [item.kind, item.id, item.title])).toEqual([
    ["tournament", "cup", "Cup"],
    ["tournament", "t3", "Zwei"],
    ["event", "lan", "LAN"],
  ]);
  expect(signupItems({})).toEqual([]);
});

test("Plätze und Stand wie im Web", () => {
  expect(seatsLine({ state: "open", max: 16, spots_left: 4, taken: 12 })).toBe("Noch 4 von 16 Plätzen frei");
  expect(seatsLine({ state: "full", max: 16, spots_left: 0, taken: 16 })).toBe("Alle 16 Plätze vergeben");
  expect(seatsLine({ state: "open", max: null, taken: 7 })).toBe("7 angemeldet");
  expect(seatsLine({ state: "open", max: null, taken: 0 })).toBe("");
  expect(seatsLine({ state: "results", max: 16, spots_left: 0 })).toBe("");
  expect(stateLine({ state: "full" })).toBe("Ausgebucht");
  expect(stateLine({ state: "cancelled" })).toBe("Abgesagt");
  expect(stateLine({ state: "none" })).toBe("");
  expect(stateLine({ state: "soon", opens_at: "2026-11-02T17:00:00Z" })).toMatch(/^Anmeldung ab /);
});

test("Erster Absatz: HTML bis zum ersten </p>, Text bis zur ersten Leerzeile außerhalb von Code", () => {
  expect(splitAfterFirstParagraph("<p>Eins</p>\n<p>Zwei</p>")).toEqual(["<p>Eins</p>", "<p>Zwei</p>"]);
  expect(splitAfterFirstParagraph("Eins\n\nZwei\n\nDrei")).toEqual(["Eins", "Zwei\n\nDrei"]);
  expect(splitAfterFirstParagraph("```\na\n\nb\n```\n\nRest")).toEqual(["```\na\n\nb\n```", "Rest"]);
  expect(splitAfterFirstParagraph("Nur einer")).toEqual(["Nur einer", ""]);
});

// Keine gleichen Bilder hintereinander (#1946, wie withoutRepeatedBanners im Web, #1343).
test("dasselbe Bild steht nie zweimal: die Wiederholung wird zur Text-Karte", () => {
  const out = withoutRepeatedBanners([
    { id: "1", banner_url: "/cover.webp" },
    { id: "2", banner_url: "/cover.webp" },
    { id: "3", banner_url: "/anders.webp" },
    { id: "4", banner_url: null },
    { id: "5", banner_url: "/cover.webp" },
  ]);
  expect(out.map((item) => item.banner_url)).toEqual(["/cover.webp", null, "/anders.webp", null, null]);
  expect(out.map((item) => item.id)).toEqual(["1", "2", "3", "4", "5"]);
});

test("ohne Bilder oder ohne Liste bleibt alles, wie es ist", () => {
  const items = [{ id: "1" }, { id: "2", banner_url: "" }];
  expect(withoutRepeatedBanners(items)).toEqual(items);
  expect(withoutRepeatedBanners(undefined)).toEqual([]);
});

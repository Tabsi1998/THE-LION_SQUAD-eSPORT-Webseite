import { falten, hervorheben, punkte, suchWoerter } from "./searchMatch";

// Treffer-Wörter fett (#1237): tolerant bei Groß-/Kleinschreibung und Umlauten, fett wird genau das Original.

const fett = (text, anfrage) => hervorheben(text, anfrage).filter((teil) => teil.treffer).map((teil) => teil.text);

test("ein Suchwort wird im Original fett, egal wie geschrieben", () => {
  expect(fett("Vorstand & Statuten", "statuten")).toEqual(["Statuten"]);
  expect(fett("Vorstand & Statuten", "STATU")).toEqual(["Statu"]);
  expect(hervorheben("Vorstand & Statuten", "statuten").map((teil) => teil.text).join("")).toBe("Vorstand & Statuten");
});

test("Umlaute: „ue“, „u“ und „ü“ treffen dasselbe Zeichen", () => {
  expect(fett("Über uns", "ueber")).toEqual(["Über"]);
  expect(fett("Über uns", "uber")).toEqual(["Über"]);
  expect(fett("Gebuehr", "gebühr")).toEqual(["Gebuehr"]);
  expect(fett("Straße", "strasse")).toEqual(["Straße"]);
  // Zerlegtes „Ü“ (U + Trema) zählt wie das fertige Zeichen.
  expect(fett("Über uns", "über")).toEqual(["Über"]);
});

test("mehrere Wörter, jedes Vorkommen; ohne Treffer ein Stück", () => {
  expect(fett("Rechnungen & Unterlagen", "rechnung unter")).toEqual(["Rechnung", "Unter"]);
  expect(fett("Lions Rocket", "o")).toEqual([]);
  expect(hervorheben("Lions Rocket", "")).toEqual([{ text: "Lions Rocket", treffer: false }]);
  expect(hervorheben(null, "x")).toEqual([{ text: "", treffer: false }]);
});

test("falten kennt zu jeder Stelle das Original", () => {
  const { gefaltet, stellen } = falten("Ärger", "aus");
  expect(gefaltet).toBe("aerger");
  expect(stellen).toEqual([0, 0, 1, 2, 3, 4]);
  expect(falten("Ärger", "ohne").gefaltet).toBe("arger");
  expect(suchWoerter("Ä b cd")).toEqual({ aus: ["ae", "cd"], ohne: ["cd"] });
});

test("Punkte wie im Server: Wortanfang nötig, Titel zählt mehr, ganzer Titel gibt Zuschlag", () => {
  expect(punkte("statuten", "Wo finde ich die Statuten?", "")).toBe(6);
  expect(punkte("statuten", "Wo finde ich Protokolle?", "Unter Statuten")).toBe(3);
  expect(punkte("statu", "Statuten")).toBe(4 + 0);
  expect(punkte("statuten", "Statuten")).toBe(16);
  expect(punkte("tatuten", "Statuten")).toBe(0);
  expect(punkte("statuten protokoll", "Statuten", "Text")).toBe(0);
  expect(punkte("x", "x")).toBe(0);
});

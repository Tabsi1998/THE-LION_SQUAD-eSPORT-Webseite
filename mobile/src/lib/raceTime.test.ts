import { formatRaceTime, fractionFontSize, isNoRaceTime, splitLapFraction } from "./raceTime";

// Rennzeiten in der App (#1981, #1974): angezeigt wie beim Veranstalter und wie im Web (frontend/src/lib/raceTime.js)
// mit Komma vor den Nachkommastellen. Gespeichert bleibt am Server der Punkt - die App liest nur.

test("Anzeige mit Komma - egal ob der Server Punkt oder Komma schickt", () => {
  expect(formatRaceTime("1:20.361")).toBe("1:20,361");
  expect(formatRaceTime("1:20,361")).toBe("1:20,361");
  expect(formatRaceTime("31:55.056")).toBe("31:55,056");
  expect(formatRaceTime("1:32:15.123")).toBe("1:32:15,123");
  expect(formatRaceTime("+0.046")).toBe("+0,046");
  expect(formatRaceTime("+1:34.878")).toBe("+1:34,878");
  expect(formatRaceTime(" 1:20.361 ")).toBe("1:20,361");
});

test("Platzhalter heißt keine Zeit; Runden, DNF und anderer Text bleiben, wie sie sind", () => {
  for (const placeholder of ["+--:--,---", "--:--.---", "--:--:--,---"]) {
    expect(isNoRaceTime(placeholder)).toBe(true);
    expect(formatRaceTime(placeholder)).toBe("");
  }
  expect(formatRaceTime("+1 Runde")).toBe("+1 Runde");
  expect(formatRaceTime("DNF")).toBe("DNF");
  expect(formatRaceTime("")).toBe("");
  expect(formatRaceTime(null)).toBe("");
  expect(formatRaceTime(undefined)).toBe("");
  expect(isNoRaceTime("1:20.361")).toBe(false);
});

describe("Tausendstel eine Stufe kleiner (#2597)", () => {
  test("Zeit und Abstand werden vor den Nachkommastellen geteilt", () => {
    expect(splitLapFraction("1:24,587")).toEqual(["1:24,", "587"]);
    expect(splitLapFraction("+0,412")).toEqual(["+0,", "412"]);
    expect(splitLapFraction("59.9")).toEqual(["59.", "9"]);
  });

  test("ohne Bruchteil bleibt der Text ganz", () => {
    expect(splitLapFraction("DNF")).toBeNull();
    expect(splitLapFraction("35")).toBeNull();
    expect(splitLapFraction("")).toBeNull();
    expect(splitLapFraction(null)).toBeNull();
  });

  test("vier Fünftel, nie unter 12", () => {
    expect(fractionFontSize(30)).toBe(24);
    expect(fractionFontSize(20)).toBe(16);
    expect(fractionFontSize(14)).toBe(12);
    expect(fractionFontSize(12)).toBe(12);
  });
});

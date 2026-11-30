import { describe, expect, it } from "vitest";
import { PLATFORMS, PLATFORM_SHORT, cleanPlatforms, isCrossplay, platformLine, platformNames, platformsOf } from "./platforms";

// Mehrere Plattformen (Crossplay, #2679): dieselbe Ordnung wie am Server (`clean_platforms`), kurz in einer Zeile.
describe("platforms", () => {
  it("ordnet wie die Liste, Freitext danach, ohne Leeres und Doppeltes", () => {
    expect(cleanPlatforms(["VR", "Arcade", "pc", "PC", "arcade", "", null, " Flipper "])).toEqual(["PC", "VR", "Arcade", "Flipper"]);
    expect(cleanPlatforms(["Xbox", "PS5"])).toEqual(["PlayStation 5", "Xbox Series"]);
    expect(cleanPlatforms(undefined)).toEqual([]);
  });

  it("liest die Liste vom Server, sonst den Text als einen Eintrag", () => {
    expect(platformsOf({ platforms: ["PC", "PlayStation 5"], platform: "PC · PlayStation 5" })).toEqual(["PC", "PlayStation 5"]);
    expect(platformsOf({ platform: "Switch 2" })).toEqual(["Switch 2"]);
    expect(platformsOf({ platforms: [], platform: "Arcade" })).toEqual(["Arcade"]);
    expect(platformsOf({ platform: "" })).toEqual([]);
    expect(platformsOf(null)).toEqual([]);
  });

  it("zeigt eine Plattform voll, mehrere kurz mit Mittelpunkt", () => {
    expect(platformLine([])).toBe("");
    expect(platformLine(["PlayStation 5"])).toBe("PlayStation 5");
    expect(platformLine(["PC", "PlayStation 5", "Xbox Series"])).toBe("PC · PS5 · Xbox Series");
    expect(platformLine(["PlayStation 4", "Arcade-Automat"])).toBe("PS4 · Arcade-Automat");
  });

  it("Namen für die Anzeige: eine voll, mehrere kurz", () => {
    expect(platformNames([])).toEqual([]);
    expect(platformNames(["PlayStation 4"])).toEqual(["PlayStation 4"]);
    expect(platformNames(["PlayStation 4", "Xbox Series"])).toEqual(["PS4", "Xbox Series"]);
  });

  it("Crossplay erst ab zwei Plattformen", () => {
    expect(isCrossplay([])).toBe(false);
    expect(isCrossplay(["PC"])).toBe(false);
    expect(isCrossplay(["PC", "VR"])).toBe(true);
    expect(isCrossplay(undefined)).toBe(false);
  });

  it("Kurznamen gibt es nur für Namen aus der Liste", () => {
    const labels = PLATFORMS.map((platform) => platform.label);
    for (const label of Object.keys(PLATFORM_SHORT)) expect(labels).toContain(label);
  });
});

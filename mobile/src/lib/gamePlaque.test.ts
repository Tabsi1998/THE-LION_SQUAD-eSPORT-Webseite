import fs from "fs";
import path from "path";
import {
  FALLBACK_PALETTE, INK_DARK, INK_LIGHT, PLAQUE_FONT, PLAQUE_SIZES, contrastRatio, fallbackColor, gameLabel, plaqueColor, plaqueInk, plaqueLabel, plaqueLook,
} from "./gamePlaque";

// Spiel-Plakette (#1317): die App rechnet wie Server und Website. Dieselben festen Werte stehen in
// frontend/src/lib/gamePlaque.parity.test.js - ändert jemand die Rechnung auf einer Seite, wird der Test der anderen rot.
const SAMPLES: Record<string, string> = {
  "": "#9C4A26",
  mk8: "#7A5A2E",
  "rocket-league": "#9C4A26",
  "3f2a9c1e-7b4d-4e8a-9f10-2c6d8e4b1a55": "#35666E",
  "pokémon-unite": "#9C4A26",
  "🦁-cup": "#2E5E8C",
};
const LOOKS: Array<[Record<string, string>, number, Record<string, unknown>]> = [
  [{ short_name: "MK8", plaque_color: "#e60012", name: "Mario Kart 8" }, 34, { size: 34, color: "#E60012", end: "#A6000D", ink: "light", label: "MK8", fontSize: 13, radius: 6 }],
  [{ id: "rocket-league", name: "Rocket League" }, 20, { size: 20, color: "#9C4A26", end: "#70351B", ink: "light", label: "RL", fontSize: 9, radius: 6 }],
  [{ short_name: "MK8DX", plaque_color: "#FFD200", name: "Mario Kart 8 Deluxe" }, 44, { size: 44, color: "#FFD200", end: "#E0B900", ink: "dark", label: "MK8DX", fontSize: 13.1, radius: 6 }],
  [{ id: "valorant", name: "Valorant" }, 24, { size: 24, color: "#4A5A7A", end: "#354158", ink: "light", label: "VAL", fontSize: 10, radius: 6 }],
];

test("dieselben Ersatzfarben und dieselbe Rechnung wie der Server", () => {
  const backend = fs.readFileSync(path.resolve(__dirname, "../../../backend/services/game_plaque.py"), "utf8");
  const start = backend.indexOf("FALLBACK_PALETTE = (");
  const block = backend.slice(start, backend.indexOf(")", start));
  expect([...block.matchAll(/"(#[0-9A-Fa-f]{6})"/g)].map((m) => m[1].toUpperCase())).toEqual(FALLBACK_PALETTE);
  for (const [id, color] of Object.entries(SAMPLES)) expect(fallbackColor(id)).toBe(color);
});

test("dieselben Größen, Schriften und Plaketten wie im Web", () => {
  expect(PLAQUE_SIZES).toEqual([20, 24, 34, 44]);
  expect(PLAQUE_FONT).toEqual({ 20: 9, 24: 10, 34: 13, 44: 16 });
  expect([INK_LIGHT, INK_DARK]).toEqual(["#FFFFFF", "#0A0A0A"]);
  for (const [game, size, expected] of LOOKS) expect(plaqueLook(game, size)).toMatchObject(expected);
});

test("die Ersatzfarben tragen weiße Schrift", () => {
  for (const color of FALLBACK_PALETTE) expect(contrastRatio(INK_LIGHT, color)).toBeGreaterThanOrEqual(4.5);
});

test("die gewählte Farbe gilt, sonst die aus der ID", () => {
  expect(plaqueColor({ id: "mk8", plaque_color: "#e60012" })).toBe("#E60012");
  expect(plaqueColor({ id: "mk8", plaque_color: "rot" })).toBe("#7A5A2E");
});

test("Kürzel, sonst die Anfangsbuchstaben des Namens", () => {
  expect(plaqueLabel({ short_name: " FC26 ", name: "EA Sports FC 26" })).toBe("FC26");
  expect(plaqueLabel({ name: "Rocket League" })).toBe("RL");
  expect(plaqueLabel({ name: "Call of Duty: Black Ops 7" })).toBe("COD");
  expect(plaqueLabel({})).toBe("?");
});

test("auf heller Farbe schreibt die Plakette dunkel, unbekannte Größe wird 24", () => {
  expect(plaqueInk("#FFD200")).toBe("dark");
  expect(plaqueInk("#2E5E8C")).toBe("light");
  expect(plaqueLook({ name: "X" }, 13).size).toBe(24);
});

test("gameLabel benennt das Spiel wie das Web - mit Hauptspiel bei einer Fassung", () => {
  expect(gameLabel({ display_name: "MK8 Deluxe", name: "Mario Kart 8" })).toBe("MK8 Deluxe");
  expect(gameLabel({ name: "Pro Clubs", kind: "edition", parent_game: { name: "EA FC 26" } })).toBe("EA FC 26: Pro Clubs");
  expect(gameLabel({ name: "EA FC 26: Pro Clubs", parent_game_id: "fc", parent_game: { name: "EA FC 26" } })).toBe("EA FC 26: Pro Clubs");
  expect(gameLabel({ name: "" }, "Tetris")).toBe("Tetris");
  expect(gameLabel(null, "Tetris")).toBe("Tetris");
  expect(gameLabel(undefined)).toBe("");
});

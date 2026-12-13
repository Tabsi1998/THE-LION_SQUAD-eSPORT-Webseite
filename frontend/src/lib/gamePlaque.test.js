import { readFileSync } from "node:fs";
import path from "node:path";
import { contrastRatio } from "@/lib/categoryColors";
import { FALLBACK_PALETTE, INK_DARK, INK_LIGHT, PLAQUE_SIZES, fallbackColor, plaqueColor, plaqueInk, plaqueLabel, plaqueLook } from "@/lib/gamePlaque";

// Spiel-Plakette (#1317): dieselbe Ersatzfarbe wie der Server, Kürzel oder Anfangsbuchstaben, Schrift hell oder dunkel.
const repo = path.resolve(__dirname, "../../..");

// Dieselben Beispiele stehen in backend/tests/test_game_plaque_flow.py.
const SAMPLES = { "": "#9C4A26", mk8: "#7A5A2E", "rocket-league": "#9C4A26", "3f2a9c1e-7b4d-4e8a-9f10-2c6d8e4b1a55": "#35666E" };

test("Server und Website haben dieselben Ersatzfarben und dieselbe Rechnung", () => {
  const backend = readFileSync(path.join(repo, "backend/services/game_plaque.py"), "utf8");
  const block = backend.slice(backend.indexOf("FALLBACK_PALETTE = ("), backend.indexOf(")", backend.indexOf("FALLBACK_PALETTE = (")));
  expect([...block.matchAll(/"(#[0-9A-Fa-f]{6})"/g)].map((m) => m[1].toUpperCase())).toEqual(FALLBACK_PALETTE);
  for (const [id, color] of Object.entries(SAMPLES)) expect(fallbackColor(id)).toBe(color);
});

test("die Ersatzfarben tragen weiße Schrift und meiden die Farb-Rollen", () => {
  const roles = ["#23AAE1", "#FF3B30", "#FF9F43", "#1FD08E", "#FFD700", "#9F7AEA"];
  for (const color of FALLBACK_PALETTE) {
    expect(contrastRatio(INK_LIGHT, color)).toBeGreaterThanOrEqual(4.5);
    expect(roles).not.toContain(color);
  }
});

test("die gewählte Farbe gilt, sonst die aus der ID", () => {
  expect(plaqueColor({ id: "mk8", plaque_color: "#e60012" })).toBe("#E60012");
  expect(plaqueColor({ id: "mk8", plaque_color: "rot" })).toBe("#7A5A2E");
  expect(plaqueColor({ id: "mk8" })).toBe(plaqueColor({ id: "mk8" }));
});

test("Kürzel, sonst die Anfangsbuchstaben des Namens", () => {
  expect(plaqueLabel({ short_name: " FC26 ", name: "EA Sports FC 26" })).toBe("FC26");
  expect(plaqueLabel({ name: "Rocket League" })).toBe("RL");
  expect(plaqueLabel({ name: "Valorant" })).toBe("VAL");
  expect(plaqueLabel({ name: "Call of Duty: Black Ops 7" })).toBe("COD");
  expect(plaqueLabel({})).toBe("?");
});

test("auf heller Farbe schreibt die Plakette dunkel", () => {
  expect(plaqueInk("#2E5E8C")).toBe("light");
  expect(plaqueInk("#FFD200")).toBe("dark");
  const bright = plaqueLook({ name: "Mario Kart", plaque_color: "#FFD200" }, 34);
  expect(bright.inkColor).toBe(INK_DARK);
  expect(contrastRatio(INK_DARK, bright.end)).toBeGreaterThanOrEqual(4.5);
  const dark = plaqueLook({ name: "F1", plaque_color: "#2E5E8C" }, 34);
  expect(contrastRatio(INK_LIGHT, dark.end)).toBeGreaterThan(contrastRatio(INK_LIGHT, dark.color));
});

test("vier Größen, unbekannte Größe wird 24; lange Kürzel werden kleiner", () => {
  expect(PLAQUE_SIZES).toEqual([20, 24, 34, 44]);
  expect(plaqueLook({ name: "X" }, 13).size).toBe(24);
  expect(plaqueLook({ short_name: "MK8DX" }, 20).fontSize).toBeLessThan(plaqueLook({ short_name: "MK8" }, 20).fontSize);
});

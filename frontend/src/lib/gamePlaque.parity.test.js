import { readFileSync } from "node:fs";
import path from "node:path";
import { FALLBACK_PALETTE, INK_DARK, INK_LIGHT, PLAQUE_FONT, PLAQUE_SIZES, fallbackColor, plaqueLook } from "@/lib/gamePlaque";

// Spiel-Plakette (#1317): Website und App zeichnen dieselbe Plakette. Die festen Werte hier stehen genauso in der App
// (mobile/src/lib/gamePlaque.test.ts) - ändert jemand die Rechnung auf einer Seite, wird der Test der anderen rot.
const repo = path.resolve(__dirname, "../../..");

const SAMPLES = {
  "": "#9C4A26",
  mk8: "#7A5A2E",
  "rocket-league": "#9C4A26",
  "3f2a9c1e-7b4d-4e8a-9f10-2c6d8e4b1a55": "#35666E",
  "pokémon-unite": "#9C4A26",
  "🦁-cup": "#2E5E8C",
};
const LOOKS = [
  [{ short_name: "MK8", plaque_color: "#e60012", name: "Mario Kart 8" }, 34, { size: 34, color: "#E60012", end: "#A6000D", ink: "light", label: "MK8", fontSize: 13, radius: 6 }],
  [{ id: "rocket-league", name: "Rocket League" }, 20, { size: 20, color: "#9C4A26", end: "#70351B", ink: "light", label: "RL", fontSize: 9, radius: 6 }],
  [{ short_name: "MK8DX", plaque_color: "#FFD200", name: "Mario Kart 8 Deluxe" }, 44, { size: 44, color: "#FFD200", end: "#E0B900", ink: "dark", label: "MK8DX", fontSize: 13.1, radius: 6 }],
  [{ id: "valorant", name: "Valorant" }, 24, { size: 24, color: "#4A5A7A", end: "#354158", ink: "light", label: "VAL", fontSize: 10, radius: 6 }],
];

test("dieselben Ersatzfarben, Größen und Schriftfarben wie in der App", () => {
  const app = readFileSync(path.join(repo, "mobile/src/lib/gamePlaque.ts"), "utf8");
  const palette = app.slice(app.indexOf("FALLBACK_PALETTE = ["), app.indexOf("]", app.indexOf("FALLBACK_PALETTE = [")));
  expect([...palette.matchAll(/"(#[0-9A-Fa-f]{6})"/g)].map((m) => m[1])).toEqual(FALLBACK_PALETTE);
  expect(app).toContain(`PLAQUE_SIZES: PlaqueSize[] = [${PLAQUE_SIZES.join(", ")}]`);
  expect(app).toContain(`INK_LIGHT = "${INK_LIGHT}"`);
  expect(app).toContain(`INK_DARK = "${INK_DARK}"`);
  const fonts = PLAQUE_SIZES.map((size) => `${size}: ${PLAQUE_FONT[size]}`).join(", ");
  expect(app).toContain(`PLAQUE_FONT: Record<PlaqueSize, number> = { ${fonts} }`);
});

test("dieselbe Ersatzfarbe und dieselbe Plakette wie in der App", () => {
  for (const [id, color] of Object.entries(SAMPLES)) expect(fallbackColor(id)).toBe(color);
  for (const [game, size, expected] of LOOKS) expect(plaqueLook(game, size)).toMatchObject(expected);
});

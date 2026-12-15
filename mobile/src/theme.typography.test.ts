import fs from "fs";
import path from "path";
import { typeScale } from "./theme";

// Schrift-Stufen (#2597, App-Teil von #1302–#1304): fünf feste Größen, nichts unter 12 Punkten, Großbuchstaben nur für
// kurze Kürzel. Die Altlasten werden in Teilen abgebaut; die Zahlen unten dürfen nur sinken - wer eine Stelle umzieht,
// setzt die Zahl herunter.
const SMALL_FONT_SIZES_MAX = 297;
const UPPERCASE_MAX = 245;

function sources(dir: string, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) sources(full, out);
    else if (/\.tsx?$/.test(entry.name) && !/\.test\./.test(entry.name)) out.push(full);
  }
  return out;
}

const ROOT = __dirname;
const texts = sources(ROOT).map((file) => [path.relative(ROOT, file), fs.readFileSync(file, "utf8")] as const);
const count = (pattern: RegExp) => texts.reduce((sum, [, text]) => sum + (text.match(pattern) || []).length, 0);

test("die fünf Stufen stehen fest", () => {
  expect(typeScale).toEqual({ title: 30, heading: 20, body: 16, muted: 14, label: 12 });
});

test("die Text-Bausteine nehmen nur die Stufen, keine eigenen Größen", () => {
  const text = fs.readFileSync(path.join(ROOT, "components", "Text.tsx"), "utf8");
  expect(text.match(/fontSize:\s*\d/g)).toBeNull();
});

test("freie Schriftgrößen unter 12 werden nicht mehr", () => {
  expect(count(/fontSize:\s*(?:\d|1[01])(?:\.\d+)?(?![\d.])/g)).toBeLessThanOrEqual(SMALL_FONT_SIZES_MAX);
});

test("Großschreibung wird nicht mehr, das Zustands-Schild schreibt normal", () => {
  expect(count(/textTransform:\s*["']uppercase["']|\bupperDe\(/g)).toBeLessThanOrEqual(UPPERCASE_MAX);
  const badge = fs.readFileSync(path.join(ROOT, "components", "StatusBadge.tsx"), "utf8");
  expect(badge).not.toMatch(/uppercase|upperDe|toUpperCase/);
});

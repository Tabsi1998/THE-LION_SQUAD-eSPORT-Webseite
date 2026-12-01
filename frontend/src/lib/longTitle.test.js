import { readFileSync } from "node:fs";
import path from "node:path";
import { LONG_PAGE_TITLE, LONG_TITLE, isLongTitle, pageTitleClass } from "@/lib/longTitle";

// Lange Titel (#1314): nie „…“ - zwei Zeilen, danach eine Stufe kleiner; Seitentitel brechen nur an Wortgrenzen.

test("ab 70 Zeichen ist ein Kartentitel lang, Leerzeichen am Rand zählen nicht", () => {
  expect(LONG_TITLE).toBe(70);
  expect(isLongTitle("x".repeat(69))).toBe(false);
  expect(isLongTitle(` ${"x".repeat(70)} `)).toBe(true);
  expect(isLongTitle(null)).toBe(false);
});

test("Seitentitel: immer Umbruch an Wortgrenzen, ab 30 Zeichen eine Stufe kleiner", () => {
  expect(LONG_PAGE_TITLE).toBe(30);
  expect(pageTitleClass("Crossplay Cup")).toBe("tls-wrap tls-wrap--title");
  expect(pageTitleClass("Fast Lap Challenge November • Gran Turismo 7")).toBe("tls-wrap tls-wrap--title tls-title--long");
  expect(pageTitleClass("")).toBe("tls-wrap tls-wrap--title");
});

const readCss = () => readFileSync(path.join(process.cwd(), "src/index.css"), "utf8").replace(/\r\n/g, "\n");

test("die Bausteine im CSS: keine Silbentrennung im Titel, keine kurze letzte Zeile", () => {
  const rule = readCss().split("\n").find((line) => line.startsWith(".tls-wrap--title {")) || "";
  expect(rule).toContain("hyphens: manual");
  // Review K2: `balance` trennte „Herbst- / LAN 2026“ am eigenen Bindestrich, um die Zeilen gleich lang zu machen.
  expect(rule).toContain("text-wrap: pretty");
  expect(rule).not.toContain("balance");
  expect(rule).not.toMatch(/ellipsis|line-clamp/);
});

// Review K3 (Fabians Entscheidung): ein langer Seitentitel ist auf jeder Breite genau eine Stufe kleiner als der normale
// Seitentitel dieser Breite (0,82 wie der lange Name am Handy, 6,4 statt 7,8 vw) - am PC also nicht 30 px, sondern 36.
const px = (rem, vw, width) => rem * 16 + (vw * width) / 100;
const clampPx = (min, value, max) => Math.min(Math.max(min, value), max);

test("tls-title--long: auf jeder Breite 0,82 des normalen Seitentitels, nie unter 22 px", () => {
  const css = readCss();
  expect(css).toContain(".tls-type-title.tls-title--long { font-size: clamp(1.5375rem, 1.271rem + 1.0933vw, 2.255rem); }");
  expect(css).toContain("@media (max-width: 639px) {\n  .tls-type-title.tls-title--long { font-size: clamp(1.375rem, 6.4vw, 1.271rem + 1.0933vw); }\n}");
  // Der lange Name im Profilkopf bleibt, wie er ist (#1218).
  expect(css).toContain("\n.tls-type-title.tls-head-name--long {\n  font-size: clamp(1.375rem, 6.4vw, 1.875rem);");
  for (const width of [640, 768, 1024, 1440, 1920]) {
    const normal = clampPx(30, px(1.55, 1.3333, width), 44);
    const long = clampPx(24.6, px(1.271, 1.0933, width), 36.08);
    expect(long / normal, `${width} px`).toBeCloseTo(0.82, 2);
  }
  for (const width of [360, 390, 600]) {
    const normal = clampPx(24, (7.8 * width) / 100, clampPx(30, px(1.55, 1.3333, width), 44));
    const long = clampPx(22, (6.4 * width) / 100, px(1.271, 1.0933, width));
    expect(long / normal, `${width} px`).toBeGreaterThan(0.78);
    expect(long / normal, `${width} px`).toBeLessThan(0.86);
  }
});

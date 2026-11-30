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

test("die Bausteine im CSS: keine Silbentrennung im Titel, gleich lange Zeilen, die kleinere Stufe wie beim Namen", () => {
  const css = readFileSync(path.join(process.cwd(), "src/index.css"), "utf8").replace(/\r\n/g, "\n");
  const rule = css.split("\n").find((line) => line.startsWith(".tls-wrap--title {")) || "";
  expect(rule).toContain("hyphens: manual");
  expect(rule).toContain("text-wrap: balance");
  expect(rule).not.toMatch(/ellipsis|line-clamp/);
  expect(css).toContain(".tls-type-title.tls-head-name--long,\n.tls-type-title.tls-title--long {");
});

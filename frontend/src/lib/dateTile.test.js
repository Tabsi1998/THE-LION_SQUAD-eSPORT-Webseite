import { readFileSync } from "node:fs";
import path from "node:path";
import { dateTileParts } from "./datetime";
import { KIND_COLORS_DARK, contrastRatio } from "./categoryColors";
import CASES from "./dateTile.cases.json";

// Datums-Kachel (#1318): dieselben Fälle und Maße für Website und App (lib/dateTile.cases.json). Gerechnet in Wiener
// Zeit, `now` steht in der Datei - der Test hängt nicht an der Uhr des Prüfrechners.

const root = path.resolve(__dirname, "..");
const css = readFileSync(path.join(root, "components/tls/dateTile.css"), "utf8").replace(/\r\n/g, "\n");
const colors = JSON.parse(readFileSync(path.join(root, "../../docs/category-colors.json"), "utf8"));

describe("dateTileParts", () => {
  for (const item of CASES.cases) {
    test(item.note, () => {
      expect(dateTileParts(item.start, item.end, { now: new Date(item.now || CASES.now), multi: Boolean(item.multi) })).toEqual(item.expected);
    });
  }

  test("ohne gültigen Beginn keine Kachel", () => {
    for (const value of CASES.empty) expect(dateTileParts(value, null, { now: new Date(CASES.now) })).toBeNull();
  });

  test("Kalendertage aus dem Mitgliederbereich (vorher lib/memberArea.js): Jänner, anderes Jahr, Monat 13", () => {
    const now = new Date(CASES.now);
    expect(dateTileParts("2026-10-24", null, { now })).toMatchObject({ head: "Sa", day: "24", month: "Okt", label: "Samstag, 24. Oktober" });
    expect(dateTileParts("2027-01-05", null, { now })).toMatchObject({ head: "Di", day: "5", month: "Jän", label: "Dienstag, 5. Jänner 2027" });
    expect(dateTileParts("2026-13-01", null, { now })).toBeNull();
  });

  test("ein unlesbares Ende zählt wie keines", () => {
    expect(dateTileParts("2026-11-30T09:00:00Z", "später", { now: new Date(CASES.now) })).toMatchObject({ multi: false, day: "30" });
  });
});

describe("Maße und Farben", () => {
  function block(selector) {
    const start = css.indexOf(`${selector} {`);
    expect(start, selector).toBeGreaterThanOrEqual(0);
    return css.slice(start, css.indexOf("}", start));
  }

  test("klein 44, mittel 52, groß 64 px - Tag 24 px in der Mitte, wie in lib/dateTile.cases.json", () => {
    expect(CASES.sizes.sm.width).toBe(44);
    expect(CASES.sizes.md).toMatchObject({ width: 52, day: 24 });
    expect(CASES.sizes.lg.width).toBe(64);
    const selectors = { sm: ".tls-date-tile--sm", md: ".tls-date-tile", lg: ".tls-date-tile--lg" };
    for (const [size, value] of Object.entries(CASES.sizes)) {
      const rule = block(selectors[size]);
      expect(rule, size).toContain(`--tls-date-tile-width: ${value.width}px;`);
      expect(rule, size).toContain(`--tls-date-tile-day: ${value.day}px;`);
      expect(rule, size).toContain(`--tls-date-tile-day-multi: ${value.dayMulti}px;`);
      expect(rule, size).toContain(`--tls-date-tile-head-size: ${value.head}px;`);
      expect(rule, size).toContain(`--tls-date-tile-month: ${value.month}px;`);
    }
  });

  test("„grow“ wächst ab 1024 px auf genau die große Fassung", () => {
    const media = css.slice(css.indexOf("@media (min-width: 1024px)"));
    const grow = media.slice(media.indexOf(".tls-date-tile--grow {"), media.indexOf("}"));
    const large = block(".tls-date-tile--lg");
    for (const line of large.split("\n").filter((entry) => entry.includes("--tls-date-tile-"))) expect(grow).toContain(line.trim());
  });

  test("Fläche surface-3 mit 1 px Linie, Kopf weiß auf der Farbe der Art", () => {
    expect(block(".tls-date-tile")).toContain("background: var(--tls-surface-3);");
    expect(block(".tls-date-tile")).toContain("border: 1px solid");
    expect(block(".tls-date-tile__head")).toContain("background: var(--tls-date-tile-head);");
    expect(block(".tls-date-tile__head")).toContain("color: var(--tls-white);");
  });

  test("jede Art hat ihren Kopf in der dunklen Fassung - Weiß darauf mindestens 4,5 : 1, gleich für die App", () => {
    const arts = new Set(Object.values(CASES.kinds));
    expect([...arts].sort()).toEqual(Object.keys(KIND_COLORS_DARK).sort());
    expect(colors.kindsDark).toEqual(KIND_COLORS_DARK);
    for (const art of arts) expect(contrastRatio("#FFFFFF", KIND_COLORS_DARK[art]), art).toBeGreaterThanOrEqual(4.5);
  });
});

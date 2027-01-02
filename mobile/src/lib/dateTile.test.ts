import { readFileSync } from "fs";
import path from "path";
import { dateTileParts } from "./format";
import { DATE_TILE_SIZES, dateTileKind } from "../components/DateTile";
import { kindColorsDark, typeScale } from "../theme";

// Datums-Kachel (#1318): dieselben Fälle, Breiten und Farben wie die Website (frontend/src/lib/dateTile.cases.json,
// frontend/src/lib/dateTile.test.js). Ändert jemand eine Seite, wird der Test der anderen rot. `now` steht in der Datei -
// der Test hängt nicht an der Uhr des Prüfrechners.

type Case = { note: string; start: string; end?: string; multi?: boolean; now?: string; expected: Record<string, unknown> };
type Sizes = Record<"sm" | "md" | "lg", { width: number; day: number; dayMulti: number; head: number; month: number }>;
const CASES: { sizes: Sizes; kinds: Record<string, string>; now: string; cases: Case[]; empty: Array<string | null> } = JSON.parse(
  readFileSync(path.resolve(__dirname, "../../../frontend/src/lib/dateTile.cases.json"), "utf8"),
);
const COLORS: { kindsDark: Record<string, string> } = JSON.parse(readFileSync(path.resolve(__dirname, "../../../docs/category-colors.json"), "utf8"));

describe("dateTileParts wie im Web", () => {
  test.each(CASES.cases.map((item) => [item.note, item] as const))("%s", (_note, item) => {
    expect(dateTileParts(item.start, item.end, { now: new Date(item.now || CASES.now), multi: Boolean(item.multi) })).toEqual(item.expected);
  });

  test("ohne gültigen Beginn keine Kachel", () => {
    for (const value of CASES.empty) expect(dateTileParts(value, null, { now: new Date(CASES.now) })).toBeNull();
  });
});

test("Breiten und Tag wie im Web, kleine Schrift nie unter 12 Punkten", () => {
  for (const [size, web] of Object.entries(CASES.sizes) as Array<[keyof Sizes, Sizes[keyof Sizes]]>) {
    const app = DATE_TILE_SIZES[size];
    expect({ size, width: app.width, day: app.day }).toEqual({ size, width: web.width, day: web.day });
    for (const key of ["dayMulti", "head", "month"] as const) expect(app[key]).toBe(Math.max(typeScale.label, web[key]));
  }
});

test("die Arten und ihre dunklen Farben wie im Web", () => {
  for (const [kind, art] of Object.entries(CASES.kinds)) expect(dateTileKind(kind)).toBe(art);
  expect(dateTileKind("unbekannt")).toBe("event");
  expect(kindColorsDark).toEqual(COLORS.kindsDark);
});

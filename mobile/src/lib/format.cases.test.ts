import { readFileSync } from "fs";
import path from "path";
import { formatAgo, formatDate, formatDateTime, formatOfficialDate, formatRange, formatWhen } from "./format";

// Ein Datumsformat (#1307): dieselben Fälle wie die Website (docs/date-cases.json, frontend/src/lib/datetime.test.js) -
// Wiener Zeit, Sommerzeit, Mitternacht, Jahreswechsel und Zeiträume über Monatsgrenzen. So schreiben App und Web gleich.

type Row = { note: string; now?: string; expected: string; value?: string; time?: boolean; start?: string; end?: string | null; fn?: string };
type Cases = { now: string; when: Row[]; range: Row[]; ago: Row[]; when_fixed: Row[]; day: Row[]; official: Row[]; edges: Row[] };
const CASES: Cases = JSON.parse(
  readFileSync(path.resolve(__dirname, "../../../docs/date-cases.json"), "utf8"),
);
const caseNow = (row: Row) => new Date(row.now || CASES.now);

describe("gemeinsame Datumsfälle (docs/date-cases.json)", () => {
  test.each(CASES.when)("formatWhen: $note", (row) => {
    expect(formatWhen(row.value, { now: caseNow(row), time: row.time !== false })).toBe(row.expected);
  });

  test.each(CASES.range)("formatRange: $note", (row) => {
    expect(formatRange(row.start, row.end, { now: caseNow(row) })).toBe(row.expected);
  });

  test.each(CASES.ago)("formatAgo: $note", (row) => {
    expect(formatAgo(row.value, { now: caseNow(row) })).toBe(row.expected);
  });

  test("ohne gültigen Wert kommt der Platzhalter", () => {
    expect(formatRange(null, null, { fallback: "Termin folgt" })).toBe("Termin folgt");
    expect(formatAgo(undefined)).toBe("");
    expect(formatAgo("kein datum", { fallback: "—" })).toBe("—");
  });

  test.each(CASES.when_fixed)("formatWhen ohne heute/morgen: $note", (row) => {
    expect(formatWhen(row.value, { now: caseNow(row), time: row.time !== false, relative: false })).toBe(row.expected);
  });

  test.each(CASES.day)("reiner Kalendertag: $note", (row) => {
    expect(formatWhen(row.value, { now: caseNow(row) })).toBe(row.expected);
  });

  test.each(CASES.official)("amtliches Datum: $note", (row) => {
    expect(formatOfficialDate(row.value)).toBe(row.expected);
  });

  test.each(CASES.edges)("Randfall ($fn): $note", (row) => {
    const now = caseNow(row);
    if (row.fn === "ago") expect(formatAgo(row.value, { now })).toBe(row.expected);
    else if (row.fn === "when_bad_now") expect(formatWhen(row.value, { now: "kein Datum" })).toBe(row.expected);
    else expect(formatWhen(row.value, { now })).toBe(row.expected);
  });
});

// Die alten Namen schreiben dieselbe Form wie das Web (#1307) - Bildschirme, die sie rufen, ändern sich mit.
describe("formatDateTime und formatDate", () => {
  const now = new Date(CASES.now);

  test("formatDateTime ist formatWhen, formatDate der Tag", () => {
    expect(formatDateTime("2026-05-23T16:00:00Z", { now })).toBe("Sa 23. Mai · 18:00");
    expect(formatDateTime("2026-05-20T16:00:00Z", { now })).toBe("heute 18:00");
    expect(formatDateTime("2026-05-20T16:00:00Z", { now, relative: false })).toBe("Mi 20. Mai · 18:00");
    expect(formatDate("2026-05-23T16:00:00Z", { now })).toBe("Sa 23. Mai");
    expect(formatDate("2026-12-31", { now })).toBe("Do 31. Dezember");
    expect(formatDate("2025-03-01", { now })).toBe("Sa 1. März 2025");
  });

  test("ohne Wert der Platzhalter, ein unlesbarer Wert bleibt", () => {
    expect(formatDate(null)).toBe("Noch offen");
    expect(formatDateTime("", { fallback: "Termin folgt" })).toBe("Termin folgt");
    expect(formatDateTime("bald")).toBe("bald");
  });
});

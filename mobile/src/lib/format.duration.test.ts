import { readFileSync } from "fs";
import path from "path";
import { formatDuration } from "./format";

// Eine Schreibweise für Dauern (#1304, #2597): dieselben Fälle wie die Website (docs/duration-cases.json,
// frontend/src/lib/datetime.test.js) - „154 Tage 16 Std.“ statt „154T 16h“.

type Row = { note: string; ms: number; round?: "down" | "up"; expected: string };
const CASES: { cases: Row[] } = JSON.parse(readFileSync(path.resolve(__dirname, "../../../docs/duration-cases.json"), "utf8"));

test.each(CASES.cases)("formatDuration: $note", (row) => {
  expect(formatDuration(row.ms, { round: row.round })).toBe(row.expected);
});

test("ohne gültigen Wert bleibt es leer", () => {
  expect(formatDuration(null)).toBe("");
  expect(formatDuration(undefined)).toBe("");
  expect(formatDuration("")).toBe("");
  expect(formatDuration("keine zahl")).toBe("");
});

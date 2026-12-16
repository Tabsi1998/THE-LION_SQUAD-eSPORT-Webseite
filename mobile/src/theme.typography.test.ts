import fs from "fs";
import path from "path";
import { typeScale } from "./theme";

// Schrift-Stufen (#2597, App-Teil von #1302–#1304): fünf feste Größen, nichts unter 12 Punkten, Großbuchstaben nur für
// kurze Kürzel. Unter 12 stehen nur Grafiken, deren Schrift mit der Kachel mitwächst (Mitgliedskarte, Adventtürchen,
// Länderflagge). Die Zahl der Großschreibungen darf nur sinken - wer eine Stelle umzieht, setzt sie herunter.
const SCALED_ART = ["components/MemberCardArt.tsx", "advent/DoorTile.tsx", "components/references/CountryFlag.tsx"];
const UPPERCASE_MAX = 236;
// Titel mit Namen oder Sätzen (Saison, Runde, Serie, Liga-Momente, Meldungsarten) stehen normal geschrieben.
const NAME_TITLES: [string, string][] = [
  ["screens/main/ReferenceSeasonScreen.tsx", "title"],
  ["screens/main/ReferenceRoundScreen.tsx", "title"],
  ["components/references/ClubSuccess.tsx", "showcaseTitle"],
  ["components/league/SeasonMoment.tsx", "title"],
  ["components/league/RewardMomentHost.tsx", "title"],
  ["seasons/SeasonFinds.tsx", "title"],
  ["components/league/IncidentPanel.tsx", "title"],
  ["components/league/ProcedurePanel.tsx", "title"],
  ["components/league/LeagueSanctionsList.tsx", "title"],
];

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

test("nichts unter 12 außer mitwachsender Grafik", () => {
  const small = texts
    .filter(([file, text]) => !SCALED_ART.includes(file.split(path.sep).join("/")) && /fontSize:\s*(?:\d|1[01])(?:\.\d+)?(?![\d.])/.test(text))
    .map(([file]) => file);
  expect(small).toEqual([]);
});

test("Titel mit Namen oder Sätzen stehen nicht in Großbuchstaben", () => {
  const upper = NAME_TITLES.filter(([file, key]) => {
    const text = fs.readFileSync(path.join(ROOT, file), "utf8");
    return new RegExp(`^\\s{2,4}${key}: \\{[^\\n]*uppercase`, "m").test(text);
  }).map(([file, key]) => `${file}: ${key}`);
  expect(upper).toEqual([]);
});

test("Großschreibung wird nicht mehr, das Zustands-Schild schreibt normal", () => {
  expect(count(/textTransform:\s*["']uppercase["']|\bupperDe\(/g)).toBeLessThanOrEqual(UPPERCASE_MAX);
  const badge = fs.readFileSync(path.join(ROOT, "components", "StatusBadge.tsx"), "utf8");
  expect(badge).not.toMatch(/uppercase|upperDe|toUpperCase/);
});

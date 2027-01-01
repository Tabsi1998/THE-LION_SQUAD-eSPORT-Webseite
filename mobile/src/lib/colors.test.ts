import { readdirSync, readFileSync, statSync } from "fs";
import path from "path";

// Wächter für Rohfarben in der App (#1305), nach dem Ratschen-Prinzip wie styles/colors.test.js im Web: Jede Farbe hat
// eine Aufgabe, neue Stellen nehmen die Rollen aus theme.ts (`roles.warn`, `roles.ok`, `roles.honor`, `colors.live` …).
// Gezählt werden die Rohwerte der alten Farben - Gold, Rot, Neon-Grün - samt ihrer Nebentöne und ihrer rgba()-Schreibweise,
// je Datei: Eine Stelle, die hier wegfällt, darf nicht anderswo wiederkommen. Übrig sind nur begründete Ausnahmen
// (lib/colors.baseline.json): Sammel-Optik der Erfolge, Saison-Deko, Plätze und Medaillen. Wer Stellen umstellt, senkt die
// Zahlen dort mit; neue Dateien stehen nie darin. theme.ts und die aus dem Web erzeugte Abzeichen-Optik zählen nicht mit.

const SRC = path.join(__dirname, "..");
const CENTRAL = new Set(["theme.ts", "achievements/badgeArt.generated.ts"]);
const TEST_FILE = /\.(test|spec)\.[jt]sx?$/;
const SOURCE_FILE = /\.[jt]sx?$/;
const BASELINE: { dateien: Record<string, { grund: string; zahlen: Record<string, number> }> } = JSON.parse(
  readFileSync(path.join(__dirname, "colors.baseline.json"), "utf8"),
);

/** Familien der alten Farben: Hexwerte (ohne Groß/klein) und rgb-Kanäle - dieselben wie im Web. */
const FAMILIES: Record<string, { hex: string[]; rgb: string[] }> = {
  gold: { hex: ["FFD700"], rgb: ["255,215,0"] },
  red: { hex: ["FF3B30", "FF6B6B", "FF6B60", "FF6B61", "FF6B62", "FF8A80", "FFB4AE"], rgb: ["255,59,48"] },
  neon: { hex: ["00FF88", "00D26A", "10B981"], rgb: ["0,255,136"] },
  orange: { hex: ["FF9500", "FFD95A", "FFCC00", "FFD21A"], rgb: ["255,149,0"] },
};

/** Anzahl der Rohwerte je Familie in einem Text. */
export function countFamilies(text: string): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const [family, { hex, rgb }] of Object.entries(FAMILIES)) {
    const hexHits = text.match(new RegExp(`#(?:${hex.join("|")})(?![0-9a-f])`, "gi")) || [];
    const channels = rgb.map((value) => value.split(",").join("[\\s,]+")).join("|");
    const rgbHits = text.match(new RegExp(`rgba?\\(\\s*(?:${channels})\\s*[,/)]`, "gi")) || [];
    const total = hexHits.length + rgbHits.length;
    if (total) counts[family] = total;
  }
  return counts;
}

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) return sourceFiles(full);
    return SOURCE_FILE.test(name) && !TEST_FILE.test(name) ? [full] : [];
  });
}

/** Rohwerte je Datei (Pfad relativ zu src/). */
function countAll(): Record<string, Record<string, number>> {
  const result: Record<string, Record<string, number>> = {};
  for (const file of sourceFiles(SRC)) {
    const rel = path.relative(SRC, file).split(path.sep).join("/");
    if (CENTRAL.has(rel)) continue;
    const counts = countFamilies(readFileSync(file, "utf8"));
    if (Object.keys(counts).length) result[rel] = counts;
  }
  return result;
}

test("Gegenprobe: Hexwerte, Nebentöne und rgba() zählen je Familie, Rollen nicht", () => {
  expect(countFamilies('{ color: "#FFD700", tint: "#ffd700", border: "rgba(255, 215, 0, 0.5)" }')).toEqual({ gold: 3 });
  expect(countFamilies('"#FF6B6B" "#FF3B30" "rgba(255,59,48,0.1)"')).toEqual({ red: 3 });
  expect(countFamilies('"#00FF88" "rgba(0, 255, 136, 0.1)" "#FFD95A"')).toEqual({ neon: 2, orange: 1 });
  expect(countFamilies('{ color: roles.warn, border: "rgba(255, 159, 67, 0.5)", ok: "#1FD08E", kurz: "#FF3B3" }')).toEqual({});
});

test("die alten Farben stehen nur noch an den begründeten Ausnahmen - je Datei höchstens so oft wie in der Grundlinie", () => {
  const problems: string[] = [];
  for (const [file, counts] of Object.entries(countAll())) {
    const allowed = BASELINE.dateien[file]?.zahlen || {};
    for (const [family, count] of Object.entries(counts)) {
      if (count > (allowed[family] || 0)) {
        problems.push(`${file}: ${family} ${count}× (erlaubt ${allowed[family] || 0}) - bitte die Farb-Rolle aus theme.ts nehmen`);
      }
    }
  }
  expect(problems).toEqual([]);
});

test("die Grundlinie ist knapp: keine veralteten Einträge, jede Ausnahme mit Grund", () => {
  const found = countAll();
  for (const [file, entry] of Object.entries(BASELINE.dateien)) {
    expect(entry.grund.trim().length).toBeGreaterThan(10);
    // Wer Stellen umstellt, senkt die Zahl mit - sonst könnte dort unbemerkt wieder eine Rohfarbe einziehen.
    expect({ file, zahlen: found[file] || {} }).toEqual({ file, zahlen: entry.zahlen });
  }
});

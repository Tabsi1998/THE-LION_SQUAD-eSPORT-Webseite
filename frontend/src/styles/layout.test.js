import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";

// Wächter „Eine linke Kante“ (#1309): Seiten beginnen an der Kante des Logos (`tls-container`, styles/system.css).
// Ein schmaler, mittiger Kasten (`max-w-3xl … max-w-6xl` mit `mx-auto`) rückt den Inhalt am PC ein - Textseiten nehmen
// stattdessen `tls-container` und darin `tls-read` (720 px, links). Gezählt wird je Datei in pages/public und
// pages/user; die Grundlinie (layout.baseline.json) hält die Altstellen, die noch umgebaut werden. Neue Stellen schlagen
// an, umgebaute müssen aus der Grundlinie raus (sonst wächst sie wieder zu).
// Erlaubt bleiben schmale Kästen mit `max-w-…` ohne `mx-auto` (links an der Kante), Kästen ab `max-w-7xl` und mittige
// Hinweis- und Fehlerzustände mit `text-center` („nicht gefunden“, „kein Zugriff“) - wie die Fehlerseite.

const root = path.join(process.cwd(), "src");
const NARROW = /\b(?:max-w-[3-6]xl\b[^"`]*\bmx-auto\b|mx-auto\b[^"`]*\bmax-w-[3-6]xl\b)/g;
const baseline = JSON.parse(readFileSync(path.join(root, "styles/layout.baseline.json"), "utf8"));

/** Mittige Schmal-Kästen in einem Quelltext; Klassen-Ketten mit `text-center` (Hinweis-/Fehlerzustand) zählen nicht. */
function narrowBoxes(text) {
  return (text.match(/className=(?:"[^"]*"|`[^`]*`|\{`[^`]*`\})/g) || [])
    .filter((attr) => (attr.match(NARROW) || []).length > 0 && !/\btext-center\b/.test(attr)).length;
}

function sourceFiles(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) sourceFiles(full, out);
    else if (/\.jsx?$/.test(entry.name) && !entry.name.includes(".test.")) out.push(full);
  }
  return out;
}

const rel = (file) => path.relative(root, file).split(path.sep).join("/");

function count() {
  const found = {};
  for (const dir of ["pages/public", "pages/user"]) {
    for (const file of sourceFiles(path.join(root, dir))) {
      const hits = narrowBoxes(readFileSync(file, "utf8"));
      if (hits) found[rel(file)] = hits;
    }
  }
  return found;
}

test("keine neuen mittigen Schmal-Kästen auf öffentlichen Seiten und im Mitgliederbereich", () => {
  const found = count();
  const problems = [];
  for (const [file, hits] of Object.entries(found)) {
    const allowed = baseline[file] || 0;
    if (hits > allowed) problems.push(`${file}: ${hits}× mittiger Schmal-Kasten (erlaubt ${allowed}) - bitte tls-container, darin tls-read (styles/system.css)`);
  }
  for (const [file, allowed] of Object.entries(baseline)) {
    if ((found[file] || 0) < allowed) problems.push(`${file}: nur noch ${found[file] || 0}× statt ${allowed}× - bitte die Grundlinie (layout.baseline.json) senken`);
  }
  expect(problems).toEqual([]);
});

test("der Wächter erkennt beide Schreibweisen und lässt linke Kästen durch", () => {
  const hits = narrowBoxes;
  expect(hits('className="max-w-5xl mx-auto px-4"')).toBe(1);
  expect(hits('className="mx-auto max-w-3xl px-4"')).toBe(1);
  expect(hits('className="tls-container"><div className="tls-read max-w-3xl"')).toBe(0);
  expect(hits('className="max-w-7xl mx-auto px-4"')).toBe(0);
  expect(hits('className="mt-4 max-w-2xl mx-auto"')).toBe(0);
  expect(hits('className="mx-auto max-w-3xl px-4 py-16 text-center" data-testid="x-missing"')).toBe(0);
  expect(hits('className={`max-w-5xl mx-auto ${extra}`}')).toBe(1);
});

test("Seitenrahmen und Abstands-Reihe stehen im System", () => {
  const css = readFileSync(path.join(root, "styles/system.css"), "utf8");
  for (const name of [".tls-container", ".tls-read", ".tls-section", "--tls-edge"]) {
    expect(css).toContain(name);
  }
  // `18` (4,5 rem) kommt in Tailwind 4 aus dem Grundmaß (--spacing = 0,25 rem), nicht mehr aus der Einstellung.
  expect(readFileSync(path.join(root, "index.css"), "utf8")).not.toMatch(/--spacing:/);
  // Kopfzeile und Inhalt teilen sich die Kante.
  expect(readFileSync(path.join(root, "components/tls/PublicLayout.jsx"), "utf8")).toContain("tls-header__row tls-container");
});

test("der Zeitstrahl liegt im Seiten-CSS von „Über uns“, nicht im Start (Platz für den Seitenrahmen, #2511)", () => {
  const strip = (text) => text.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const rel of ["index.css", "styles/system.css", "fonts.css", "App.css"]) {
    expect(strip(readFileSync(path.join(root, rel), "utf8")), rel).not.toContain(".tls-timeline");
  }
  expect(readFileSync(path.join(root, "pages/public/about.css"), "utf8")).toContain(".tls-timeline__item");
  for (const file of sourceFiles(root)) {
    const text = readFileSync(file, "utf8");
    if (text.includes("tls-timeline") && !/^import "\.\/about\.css";$/m.test(text)) throw new Error(`${rel(file)} zeichnet den Zeitstrahl ohne import "./about.css"`);
  }
});

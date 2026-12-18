import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

// Wächter für stille Fehlerfänger (#2412, Rest aus #937; jede Form seit #2484): ein Fänger, der den Fehler schluckt und
// nur einen leeren Wert weitergibt (`.catch(() => {})`, `=> null`, `=> []`, `=> false` …) oder ein leerer `catch {}`. Das
// ist nur richtig, wenn ein Fehlschlag dort niemandem fehlt (Zählpixel, Lesemarke, Hintergrund-Update) - dann steht der
// Grund direkt daneben, in einem Kommentar mit „Bewusst still:“ (in der Zeile oder bis zu drei Zeilen darüber). Alles
// andere meldet den Fehler: als Zustand der Seite (PublicErrorState, LoadNotice) oder mit toastLoadFailed bzw.
// toastLoadFailedOr (lib/loadProblem.js). Ein `catch { /* Grund */ }` mit Kommentar im Block nennt seinen Grund schon.

const SRC = path.join(process.cwd(), "src");
const TEST_FILE = /\.(test|spec)\.[jt]sx?$/;
const SOURCE_FILE = /\.[jt]sx?$/;
const MARKER = "Bewusst still:";

// Leere Werte, die ein Fänger statt des Fehlers weitergibt.
const EMPTY = String.raw`(?:\{\s*\}|\(\s*\{\s*\}\s*\)|null|undefined|void\s+0|false|true|\[\s*\]|""|''|0)`;
const SILENT = [
  new RegExp(String.raw`\.catch\(\s*(?:async\s*)?(?:\(\s*[\w$]*\s*\)|[\w$]+)\s*=>\s*${EMPTY}\s*\)`, "g"),
  /\.catch\(\s*(?:noop|Function\.prototype)\s*\)/g,
  /\bcatch\s*(?:\(\s*[\w$]*\s*\))?\s*\{\s*\}/g,
];

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) return sourceFiles(full);
    return SOURCE_FILE.test(name) && !TEST_FILE.test(name) ? [full] : [];
  });
}

function silentCatches(text) {
  const lines = text.split(/\r?\n/);
  const found = [];
  for (const pattern of SILENT) {
    for (const match of text.matchAll(pattern)) {
      const start = text.slice(0, match.index).split("\n").length - 1;
      const end = start + match[0].split("\n").length - 1;
      const around = lines.slice(Math.max(0, start - 3), end + 1).join("\n");
      if (!around.includes(MARKER)) found.push(start + 1);
    }
  }
  return found.sort((a, b) => a - b);
}

function unexplained() {
  return sourceFiles(SRC).flatMap((file) => {
    const name = path.relative(SRC, file).split(path.sep).join("/");
    return silentCatches(readFileSync(file, "utf8")).map((line) => `${name}:${line}`);
  });
}

test("der Wächter erkennt jede Form eines stillen Fängers", () => {
  const forms = [
    "p.catch(() => {});",
    "p.catch(() => null);",
    "p.catch(() => undefined);",
    "p.catch((error) => []);",
    "p.catch(() => ({}));",
    "p.catch(() => false);",
    "p.catch(() => \"\");",
    "p.catch(noop);",
    "try { a(); } catch { }",
    "try { a(); } catch (error) {\n}",
  ];
  forms.forEach((form) => expect(silentCatches(form)).toEqual([1]));
});

test("mit Grund oder echter Behandlung schlägt der Wächter nicht an", () => {
  const fine = [
    "p.catch(() => null); // Bewusst still: nur ein Zähler.",
    "// Bewusst still: nur ein Zähler.\n\np.catch(() => []);",
    "p.catch(toastLoadFailedOr([], \"Die Liste kam nicht.\"));",
    "p.catch((error) => setError(error));",
    "try { a(); } catch { /* ohne Speicher gilt es nur bis zum Neuladen */ }",
  ];
  fine.forEach((form) => expect(silentCatches(form)).toEqual([]));
  expect(silentCatches("// Bewusst still: weit weg\n\n\n\np.catch(() => null);")).toEqual([5]);
});

test("jeder stille Fehlerfänger nennt seinen Grund („Bewusst still:“) - sonst wird der Fehler gemeldet", () => {
  expect(unexplained()).toEqual([]);
});

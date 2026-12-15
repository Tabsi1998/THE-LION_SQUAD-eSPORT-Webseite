import fs from "fs";
import path from "path";
import { numeric } from "../theme";

// Zahlen mit gleich breiten Ziffern (#2597, App-Teil von #1303/#1304): Stile für Stände, Punkte, Zeiten und Countdowns
// tragen `...numeric` (oder schon `tabular-nums`); Rundenzeiten zeigen die Tausendstel eine Stufe kleiner (`split` an
// CountUp) - wie `tls-type-num` und LapTime im Web.

const ROOT = path.resolve(__dirname, "..");
const NUMBER_STYLE = /^\s{2,4}(\w*(?:[Ss]core|[Pp]oints|[Cc]lock|[Cc]ountdown|[Tt]ime|Pts|[Rr]ankNum)): \{(.*)$/;

function sources(dir: string, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) sources(full, out);
    else if (/\.tsx$/.test(entry.name) && !/\.test\./.test(entry.name)) out.push(full);
  }
  return out;
}

/** Stil-Blöcke wie `points: { … }` mit Schrift (fontSize/fontWeight), einzeilig oder über mehrere Zeilen. */
function numberStyles(text: string): { key: string; body: string }[] {
  const lines = text.split("\n");
  const found: { key: string; body: string }[] = [];
  lines.forEach((line, index) => {
    const match = NUMBER_STYLE.exec(line);
    if (!match) return;
    let body = match[2];
    for (let next = index + 1; !body.includes("}") && next < lines.length && !/^\s{2,4}\},?$/.test(lines[next]); next += 1) body += lines[next];
    if (/fontSize|fontWeight/.test(body)) found.push({ key: match[1], body });
  });
  return found;
}

const files = sources(ROOT).map((file) => [path.relative(ROOT, file), fs.readFileSync(file, "utf8")] as const);

test("der gemeinsame Stil heißt tabular-nums", () => {
  expect(numeric).toEqual({ fontVariant: ["tabular-nums"] });
});

test("Stände, Punkte, Zeiten und Countdowns haben gleich breite Ziffern", () => {
  const missing = files.flatMap(([file, text]) => numberStyles(text)
    .filter(({ body }) => !/\.\.\.numeric|tabular-nums/.test(body))
    .map(({ key }) => `${file}: ${key}`));
  expect(missing).toEqual([]);
});

test("eine Rundenzeit zeigt die Tausendstel kleiner", () => {
  const plain = files.flatMap(([file, text]) => text.split("\n")
    .filter((line) => /showLapTime\([^)]*(time_str|\.time\b)/.test(line) && !/\bsplit\b/.test(line))
    .map((line) => `${file}: ${line.trim()}`));
  expect(plain).toEqual([]);
});

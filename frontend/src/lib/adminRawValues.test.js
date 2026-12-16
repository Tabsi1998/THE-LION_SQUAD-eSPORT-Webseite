const fs = require("fs");
const path = require("path");

// Wächter gegen Rohwerte in der Verwaltung (#1377): Was aus der Datenbank kommt, steht als Wort da - nie als Rückfall
// auf den Rohwert („STATUS_LABEL[x] || x“ zeigte bei einem neuen Stand „harassment“ oder „failed“), Zahlen in richtiger
// Ein- und Mehrzahl (countWord aus lib/adminWords.js) statt „Speziallink(s)“. Ratschen-Prinzip wie styles/colors.test.js:
// was noch abweicht, steht je Datei mit Anzahl in adminRawValues.baseline.json - neue Stellen schlagen an, behobene
// verlangen das Senken der Zahl. Moderation und Mail-Warteschlange stehen nicht in der Liste: dort gilt null.

const SRC = path.resolve(__dirname, "..");
const BASELINE = JSON.parse(fs.readFileSync(path.join(__dirname, "adminRawValues.baseline.json"), "utf8"));
// Die Verwaltung: alle Seiten unter pages/admin und die Bausteine, die nur dort stehen.
const ADMIN_ROOTS = ["pages/admin"];
const ADMIN_COMPONENTS = ["components/tls/AccessLinksPanel.jsx", "components/tls/UploadProgressPanel.jsx", "components/tls/AdminLayout.jsx", "components/tls/PersonPicker.jsx"];

const RULES = [
  // „LABELS[row.status] || row.status“, auch mit „?.l“ dazwischen: ein unbekannter Wert stünde roh da. Ein fester
  // Index wie „rows[0]?.round || 0“ ist kein Rohwert, eine Rechnung wie „ROMAN[i] || i + 1“ auch nicht.
  ["Rohwert als Rückfall", /([A-Za-z_$][\w$]*)\[((?!\d)[\w$.?]+)\](?:\?\.[\w$]+)?\s*\|\|\s*\2(?![\w$.[(?]|\s*[-+*/%])/g],
  // „item.kind_label || item.kind“: fehlt das Wort vom Server, stünde der Rohwert da.
  ["Rohwert statt Wort vom Server", /([\w$]+(?:\??\.[\w$]+)*)\??\.([\w$]+)_label\s*\|\|\s*\1\??\.\2(?![\w$.[(?])/g],
  // „Speziallink(s)“, „Verweis(e)“, „Originaldatei(en)“: ein Hauptwort mit Klammer - nicht „http(s)“, kein Aufruf wie „remove(n)“.
  ["Klammer-Mehrzahl", /\b(?!(?:String|Number|Boolean|Array|Object|Date|Set|Map|Promise|Error)\()[A-ZÄÖÜ][a-zäöüß]+(?:-[A-Za-zÄÖÜäöüß]+)*\((?:s|e|n|en|nen)\)/g],
  ["Klammer-Mehrzahl", /\bMedium\/Medien\b/g],
];

function adminFiles() {
  const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return walk(full);
    return /\.(jsx?|tsx?)$/.test(entry.name) && !/\.(test|spec)\.[jt]sx?$/.test(entry.name) ? [full] : [];
  });
  return [...ADMIN_ROOTS.flatMap((root) => walk(path.join(SRC, root))), ...ADMIN_COMPONENTS.map((file) => path.join(SRC, file))];
}

// Kommentare zählen nicht: ganze Kommentarzeilen und der Rest einer Zeile nach „ // “.
function codeOnly(text) {
  return text.split(/\r?\n/).map((line) => {
    const trimmed = line.trim();
    if (trimmed.startsWith("//") || trimmed.startsWith("*") || trimmed.startsWith("/*")) return "";
    const cut = line.indexOf(" // ");
    return cut >= 0 ? line.slice(0, cut) : line;
  }).join("\n");
}

export function findRawValues(text) {
  const code = codeOnly(text);
  return RULES.flatMap(([rule, pattern]) => [...code.matchAll(pattern)].map((match) => `${rule}: ${match[0]}`));
}

test("die Muster finden Rückfälle auf Rohwerte und Klammer-Mehrzahlen - und lassen Wörter und http(s) in Ruhe", () => {
  expect(findRawValues("{STATUS_LABEL[report.status] || report.status}")).toEqual(["Rohwert als Rückfall: STATUS_LABEL[report.status] || report.status"]);
  expect(findRawValues("{STATUS_LABEL[status]?.l || status}")).toHaveLength(1);
  expect(findRawValues("{item.kind_label || item.kind}")).toHaveLength(1);
  expect(findRawValues("`${n} Speziallink(s) deaktiviert.`")).toEqual(["Klammer-Mehrzahl: Speziallink(s)"]);
  expect(findRawValues("`${n} kaputte Bild-Verknüpfung(en)`")).toEqual(["Klammer-Mehrzahl: Bild-Verknüpfung(en)"]);
  expect(findRawValues("onClick={() => remove(n)} list(e) String(n)")).toEqual([]);
  expect(findRawValues("`${n} Medium/Medien`")).toHaveLength(1);
  expect(findRawValues("{STATUS_LABEL[report.status] || \"Unbekannt\"}")).toEqual([]);
  expect(findRawValues("{LABELS[row.kind] || row.kind_label}")).toEqual([]);
  expect(findRawValues("round: sorted[0]?.round || 0,")).toEqual([]);
  expect(findRawValues("`Beispiel ${ROMAN[i] || i + 1}`")).toEqual([]);
  expect(findRawValues("`Beispiel ${ROMAN[i] || i}`")).toHaveLength(1);
  expect(findRawValues("// nur http(s) wird ein Link\nconst ok = /^https?:/; const t = \"nur http(s)\";")).toEqual([]);
  expect(findRawValues("// Person(en) im Kommentar zählt nicht")).toEqual([]);
});

test("keine neuen Rohwerte und Klammer-Mehrzahlen in der Verwaltung - nur die Liste mit Altlasten", () => {
  const found = {};
  for (const file of adminFiles()) {
    const hits = findRawValues(fs.readFileSync(file, "utf8"));
    if (hits.length) found[path.relative(SRC, file).split(path.sep).join("/")] = hits.length;
  }
  const allowed = Object.fromEntries(Object.entries(BASELINE).filter(([key]) => !key.startsWith("_")).map(([file, entry]) => [file, entry.count]));
  expect(found).toEqual(allowed);
});

test("Moderation und Mail-Warteschlange sind frei von Rohwerten", () => {
  for (const file of ["pages/admin/AdminModerationPage.jsx", "pages/admin/moderation/ReportsTab.jsx", "pages/admin/settings/sections/MailQueueSection.jsx", "pages/admin/settings/sections/SystemSection.jsx"]) {
    expect(BASELINE[file]).toBeUndefined();
    expect(findRawValues(fs.readFileSync(path.join(SRC, file), "utf8"))).toEqual([]);
  }
});

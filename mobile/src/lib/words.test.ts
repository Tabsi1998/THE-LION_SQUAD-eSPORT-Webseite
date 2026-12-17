import fs from "fs";
import path from "path";

// Ein Wort je Sache auch in der App (#2477, Folge #1238): sichtbare Texte nehmen dieselben Wörter wie Website und
// Server - „Konto“ statt „Account“, „Anmelden“ statt „Login“. Die Liste steht in docs/words.json.

type Words = { words: Record<string, string>; avoid: Record<string, string> };
const WORDS: Words = JSON.parse(fs.readFileSync(path.resolve(__dirname, "../../../docs/words.json"), "utf8"));
const SOURCE_ROOT = path.resolve(__dirname, "..");
const PATTERN = new RegExp(`\\b(${Object.keys(WORDS.avoid).join("|")})\\b`, "g");

// Der Bildschirm „Login“ ist ein Name im Code (Navigation, Typen), kein sichtbarer Text. Die FAQ-Kopie der Web-Hilfe
// (faq/webFaq.generated.json) prüft der Wächter der Website am Original.
const SCREEN_NAME = /(["'])Login\1|^\s*Login:/gm;

function sourceFiles(root: string): string[] {
  return fs.readdirSync(root, { withFileTypes: true }).flatMap((entry) => {
    const fullPath = path.join(root, entry.name);
    if (entry.isDirectory()) return entry.name === "node_modules" || entry.name === "__mocks__" ? [] : sourceFiles(fullPath);
    if (!entry.isFile() || !/\.(ts|tsx)$/.test(entry.name) || /\.test\.tsx?$/.test(entry.name)) return [];
    return [fullPath];
  });
}

// Kommentare zählen nicht (Zeilenumbrüche bleiben für die Zeilennummer); „//“ in Adressen bleibt stehen.
function withoutComments(text: string): string {
  const noBlocks = text.replace(/\/\*[\s\S]*?\*\//g, (block) => block.replace(/[^\n]/g, " "));
  return noBlocks
    .split("\n")
    .map((line) => line.replace(/(^|[^:"'`])\/\/.*$/, "$1"))
    .join("\n");
}

function findings(text: string, name: string): string[] {
  const visible = withoutComments(text.replace(/\r\n/g, "\n")).replace(SCREEN_NAME, (match) => " ".repeat(match.length));
  return [...visible.matchAll(PATTERN)].map((match) => {
    const line = visible.slice(0, match.index).split("\n").length;
    return `${name}:${line} „${match[0]}“ -> ${WORDS.avoid[match[0]]}`;
  });
}

test("die gemeinsame Liste nennt die vereinbarten Wörter", () => {
  expect(WORDS.words.account).toBe("Konto");
  expect(WORDS.words.signIn).toBe("Anmelden");
  expect(WORDS.avoid.Account).toBe("Konto");
});

test("der Wächter findet sichtbare Texte, aber keine Kommentare und keine Bildschirm-Namen", () => {
  const probe = [
    "// Account im Kommentar",
    'navigation.navigate("Login");',
    "  Login: undefined;",
    "<Text>Noch keinen Account?</Text>",
  ].join("\n");
  expect(findings(probe, "probe.tsx")).toEqual(["probe.tsx:4 „Account“ -> Konto"]);
});

test("sichtbare Texte der App nehmen das Wort aus der Liste", () => {
  const found = sourceFiles(SOURCE_ROOT).flatMap((file) => {
    const relative = path.relative(SOURCE_ROOT, file).split(path.sep).join("/");
    return findings(fs.readFileSync(file, "utf8"), relative);
  });
  expect(found).toEqual([]);
});

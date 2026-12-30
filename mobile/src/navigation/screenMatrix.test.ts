import fs from "fs";
import path from "path";

// Screenmatrix (#1021): jeder registrierte Screen steht im Inventar docs/entwicklung/app-screenmatrix.md - sonst fällt
// ein neuer Screen aus der Geräteabnahme. Gelesen wird der Quelltext, damit der Test keine Screens rendern muss.

const read = (file: string) => fs.readFileSync(path.join(__dirname, file), "utf8");

/**
 * Die Schlüssel eines `export const NAME: Record<…> = { … };` in screenRegistry.ts. Jede Zeile im Block, die kein
 * Kommentar ist, muss mit `Schlüssel:` beginnen - sonst bricht der Test laut ab, statt einen Screen still zu übergehen.
 * (Die echte Registry per require zu laden geht nicht: sie zieht native Module wie das Tastatur-Modul mit.)
 */
function registryKeys(source: string, name: string): string[] {
  const match = source.match(new RegExp(`export const ${name}[^=]*= \\{([\\s\\S]*?)\\n\\};`));
  if (!match) throw new Error(`${name} nicht gefunden`);
  const lines = match[1].split("\n").map((line) => line.trim()).filter((line) => line && !line.startsWith("//"));
  const unread = lines.filter((line) => !/^\w+:/.test(line));
  if (unread.length) throw new Error(`${name}: Zeilen ohne lesbaren Schlüssel: ${unread.join(" | ")}`);
  return lines.map((line) => line.match(/^(\w+):/)![1]);
}

const registry = read("screenRegistry.ts");
const navigator = read("AppNavigator.tsx");
const rootStack = [...navigator.matchAll(/<RootStack\.Screen name="(\w+)"/g)].map((entry) => entry[1]).filter((name) => name !== "Main");
// Screens außerhalb der Stapel (Laden, App-Sperre, neue Bedingungen) rendert AppNavigator direkt als `<XyzScreen />`.
const outsideStacks = [...navigator.matchAll(/<(\w+)Screen \/>/g)].map((entry) => entry[1]);
const registered = [...registryKeys(registry, "TAB_ROOT_SCREENS"), ...registryKeys(registry, "DETAIL_SCREENS"), ...rootStack, ...outsideStacks];

// Nur ab „## Inventar“: die Tabelle der Profile weiter oben nennt auch Namen in `…`.
const doc = fs.readFileSync(path.join(__dirname, "../../../docs/entwicklung/app-screenmatrix.md"), "utf8").split("\n## Inventar")[1] ?? "";
const inventory = [...doc.matchAll(/^\| `(\w+)` \|/gm)].map((entry) => entry[1]);

test("die Liste der registrierten Screens ist vollständig gelesen", () => {
  expect(registryKeys(registry, "TAB_ROOT_SCREENS")).toHaveLength(5);
  expect(registryKeys(registry, "DETAIL_SCREENS")).toEqual(expect.arrayContaining(["TournamentDetail", "GalleryViewer", "Faq"]));
  expect(rootStack).toEqual(expect.arrayContaining(["Login", "Register", "LoginHelp"]));
  expect(outsideStacks).toEqual(expect.arrayContaining(["Boot", "Lock", "Consent"]));
});

test("jeder registrierte Screen steht im Inventar der Screenmatrix", () => {
  expect(registered.filter((name) => !inventory.includes(name))).toEqual([]);
});

test("das Inventar nennt keinen Screen, den es nicht mehr gibt", () => {
  expect(inventory.filter((name) => !registered.includes(name))).toEqual([]);
});

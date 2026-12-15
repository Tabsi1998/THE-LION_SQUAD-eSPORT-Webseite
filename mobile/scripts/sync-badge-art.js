#!/usr/bin/env node
/*
 * Erfolge II (E13, #623): die Abzeichen-Kunst wird einmal gepflegt - im Web
 * (frontend/src/components/achievements: Motive, Verwandte, Material-Looks, seit Stufe 4 #2742 auch Medaillen-Töne
 * und -Details, Einschlag und Antippen). Dieses Skript macht
 * daraus Daten für die App:
 *
 *   npm run sync:badge-art                  schreibt src/achievements/badgeArt.generated.ts
 *   node scripts/sync-badge-art.js --check  Exit 1, wenn die Datei nicht mehr zum Web passt
 *
 * Seit Stufe 4 Teil B (#2742) schreibt es auch src/achievements/sceneArt.generated.ts (Wappen und Bewegungen der
 * Szenen, scripts/scene-art.js).
 *
 * Ein Jest-Test (src/achievements/badgeArt.test.ts) prüft dasselbe, damit ein neues Motiv im Web
 * nicht unbemerkt in der App fehlt.
 */
const fs = require("fs");
const path = require("path");

const WEB = path.resolve(__dirname, "../../frontend/src/components/achievements");
const OUT = path.resolve(__dirname, "../src/achievements/badgeArt.generated.ts");
const FILES = ["play", "racing", "people", "club"];
const TAGS = new Set(["path", "circle", "rect", "ellipse"]);

function read(file) {
  return fs.readFileSync(file, "utf8").replace(/\r\n/g, "\n");
}

/** Wie read, aber "" wenn es die Datei noch nicht gibt - gleich gelesen statt vorher nachgesehen (#1408). */
function readIfPresent(file) {
  try {
    return read(file);
  } catch (error) {
    if (error.code === "ENOENT") return "";
    throw error;
  }
}

/** Die Elemente eines Fragments in Reihenfolge - Konstanten wie {LION_HEAD} werden eingesetzt. */
function parseFragment(fragment, constants, where) {
  const parts = [];
  const re = /\{([A-Z_]+)\}|<([a-zA-Z]+)\s([^>]*?)\/>/g;
  let match;
  while ((match = re.exec(fragment))) {
    if (match[1]) {
      if (!constants[match[1]]) throw new Error(`${where}: unbekannte Konstante ${match[1]}`);
      parts.push(...constants[match[1]]);
      continue;
    }
    const [, , tag, raw] = match;
    if (!TAGS.has(tag)) throw new Error(`${where}: Element <${tag}> kennt die App nicht`);
    if (/=\{/.test(raw)) throw new Error(`${where}: Ausdruck statt Text in <${tag}>`);
    const attrs = {};
    const attrRe = /([a-zA-Z]+)="([^"]*)"/g;
    let attr;
    while ((attr = attrRe.exec(raw))) attrs[attr[1]] = attr[2];
    parts.push([tag, attrs]);
  }
  const rest = fragment.replace(re, "").trim();
  if (rest) throw new Error(`${where}: unbekannter Inhalt „${rest.slice(0, 40)}“`);
  return parts;
}

function parseMotifs() {
  const motifs = {};
  for (const name of FILES) {
    const text = read(path.join(WEB, "motifs", `${name}.jsx`));
    const constants = {};
    for (const m of text.matchAll(/^const ([A-Z_]+) = \(\s*<>([\s\S]*?)<\/>\s*\);/gm)) {
      constants[m[1]] = parseFragment(m[2], constants, `${name}.jsx ${m[1]}`);
    }
    const entries = [...text.matchAll(/^ {2}(?:"([^"]+)"|([A-Za-z][\w-]*)): \(\s*<>([\s\S]*?)<\/>\s*\),?$/gm)];
    if (!entries.length) throw new Error(`${name}.jsx: keine Motive gefunden`);
    for (const m of entries) {
      const key = m[1] || m[2];
      if (motifs[key]) throw new Error(`${name}.jsx: Motiv „${key}“ doppelt`);
      motifs[key] = parseFragment(m[3], constants, `${name}.jsx ${key}`);
    }
  }
  return motifs;
}

function parseAliases() {
  const text = read(path.join(WEB, "badgeArt.jsx"));
  const block = text.split("export const ALIASES", 2)[1].split("});", 1)[0];
  const aliases = {};
  for (const m of block.matchAll(/(?:"([^"]*)"|([A-Za-z][\w-]*)):\s*"([^"]+)"/g)) {
    aliases[m[1] !== undefined ? m[1] : m[2]] = m[3];
  }
  return aliases;
}

function parseMaterials() {
  const text = read(path.join(WEB, "materials.js"));
  const start = text.indexOf("export const MATERIAL_LOOKS = {");
  const end = text.indexOf("\n};", start);
  if (start < 0 || end < 0) throw new Error("materials.js: MATERIAL_LOOKS nicht gefunden");
  const literal = text.slice(start + "export const MATERIAL_LOOKS = ".length, end + 2);
  // Reine Daten (Text und Zahlen) aus dem eigenen Repo.
  return Function(`"use strict"; return (${literal});`)();
}

/**
 * Der Wert einer Konstanten (`const NAME = …` oder `export const NAME = …`, auch in Object.freeze(…)) als Daten - Zahlen,
 * Texte, Listen und Objekte aus dem eigenen Repo. Gelesen wird nur das Literal selbst (Klammern gezählt), ein
 * angehängtes `.map(…)` gehört nicht dazu.
 */
function literal(text, name, where) {
  const match = new RegExp(`^(?:export )?const ${name} = (?:Object\\.freeze\\()?`, "m").exec(text);
  if (!match) throw new Error(`${where}: ${name} nicht gefunden`);
  let i = match.index + match[0].length;
  const first = text[i];
  if (first === '"') {
    const end = text.indexOf('"', i + 1);
    return JSON.parse(text.slice(i, end + 1));
  }
  if (/[0-9]/.test(first)) return Number(/^[0-9.]+/.exec(text.slice(i))[0]);
  if (first !== "[" && first !== "{") throw new Error(`${where}: ${name} ist kein Literal`);
  let depth = 0;
  let quote = null;
  const start = i;
  for (; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (ch === quote && text[i - 1] !== "\\") quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") quote = ch;
    else if (ch === "[" || ch === "{") depth += 1;
    else if (ch === "]" || ch === "}") {
      depth -= 1;
      if (depth === 0) break;
    }
  }
  return Function(`"use strict"; return (${text.slice(start, i + 1)});`)();
}

function all(text, re, where, count) {
  const found = [...text.matchAll(re)];
  if (count !== undefined && found.length !== count) throw new Error(`${where}: ${count} erwartet, ${found.length} gefunden (${re})`);
  if (!found.length) throw new Error(`${where}: nichts gefunden (${re})`);
  return found;
}

/**
 * Die Maße der Medaillen aus dem Markup von Medal.jsx (Review #2742): Sterne (Lage und Größe, erst die Münze, dann der
 * Brillant), Breite des Glanzbalkens, Nieten (Abstand und Größe) und die Kreise der Münze (Bögen, Rand, Ring, Fläche,
 * Fortschritt) - nicht von Hand abgeschrieben.
 */
function parseGeometry(medal) {
  const where = "Medal.jsx";
  const glints = all(medal, /<Glint x=\{([\d.]+)\} y=\{([\d.]+)\} r=\{([\d.]+)\}/g, where, 6).map((m) => [Number(m[1]), Number(m[2]), Number(m[3])]);
  const sheen = all(medal, /tls-badge__sheen-bar" x="0" y="-20" width="([\d.]+)"/g, where, 2).map((m) => Number(m[1]));
  const rivetRadius = Number(all(medal, /at\(deg, ([\d.]+)\)/g, where, 1)[0][1]);
  const rivetSize = Number(all(medal, /tls-badge__rivet"[^>]*?r="([\d.]+)"/g, where, 1)[0][1]);
  const coin = medal.slice(medal.indexOf("function CoinMedal"), medal.indexOf("function SheenGradient"));
  const radii = [...new Set(all(coin, /<circle cx="50" cy="50" r="([\d.]+)"/g, `${where} CoinMedal`).map((m) => Number(m[1])))].sort((a, b) => b - a);
  if (radii.length !== 4) throw new Error(`${where}: vier Kreise der Münze erwartet, ${radii.join(", ")} gefunden`);
  const ring = medal.slice(medal.indexOf("function ProgressRing"), medal.indexOf("function GemMedal"));
  const progress = Number(all(ring, /<circle[^>]*?r="([\d.]+)"/g, `${where} ProgressRing`)[0][1]);
  return {
    coinGlints: glints.slice(0, 3),
    gemGlints: glints.slice(3),
    sheenWidth: { coin: sheen[0], gem: sheen[1] },
    rivetRadius,
    rivetSize,
    orbit: radii[0],
    rim: radii[1],
    ring: radii[2],
    face: radii[3],
    progress,
  };
}

/**
 * Erfolge neu, Stufe 4 (#2742): was die Medaillen der App über das Material hinaus brauchen - die Töne je Material
 * (MEDAL_TONES), die Details der Münzen und des Brillanten (Medal.jsx), der Einschlag in der Verleihung (IMPACTS) und
 * das Antippen (CHOREOGRAPHY, LEGENDARY_TAP). Alles reine Daten aus dem Web, damit App und Web gleich aussehen.
 */
function parseMedals() {
  const materials = read(path.join(WEB, "materials.js"));
  const medal = read(path.join(WEB, "Medal.jsx"));
  const burst = read(path.join(WEB, "medalBurst.js"));
  const select = read(path.join(WEB, "ceremony", "select.js"));
  const tap = read(path.join(WEB, "tap.js"));
  const art = {};
  for (const name of ["COIN_FX", "GEM_OUTLINE", "GEM_FACETS", "GEM_SHADES", "GEM_HUES", "GEM_TABLE", "GEM_ENGRAVING", "GEM_FLASH_GROUPS", "GEM_LOCKED", "RIVET_ANGLES"]) {
    art[name] = literal(medal, name, "Medal.jsx");
  }
  // Die Facetten stehen im Web als Punkte und werden dort erst zu "x,y x,y x,y" - hier gleich als Text.
  art.GEM_FACETS = art.GEM_FACETS.map((facet) => facet.map((point) => point.join(",")).join(" "));
  return {
    tones: literal(materials, "MEDAL_TONES", "materials.js"),
    art,
    geometry: parseGeometry(medal),
    choreography: literal(burst, "CHOREOGRAPHY", "medalBurst.js"),
    impacts: literal(select, "IMPACTS", "ceremony/select.js"),
    legendaryImpactMs: literal(select, "LEGENDARY_IMPACT_MS", "ceremony/select.js"),
    stackMin: literal(select, "STACK_MIN", "ceremony/select.js"),
    legendaryTap: literal(tap, "LEGENDARY_TAP", "tap.js"),
  };
}

function build() {
  const motifs = parseMotifs();
  const aliases = parseAliases();
  const materials = parseMaterials();
  const medals = parseMedals();
  const json = (value) => JSON.stringify(value);
  for (const [from, to] of Object.entries(aliases)) {
    if (!motifs[to]) throw new Error(`badgeArt.jsx: Verwandter „${from}“ zeigt auf das fehlende Motiv „${to}“`);
  }
  const lines = [
    "// Erzeugt von scripts/sync-badge-art.js aus frontend/src/components/achievements – nicht von Hand ändern.",
    "// Erfolge II (E13, #623): dieselben Motive, Verwandten und Material-Looks wie im Web; seit Stufe 4 (#2742) auch die",
    "// Medaillen je Material, der Einschlag der Verleihung und das Antippen.",
    "",
    'export type MotifTag = "path" | "circle" | "rect" | "ellipse";',
    "export type MotifPart = [MotifTag, Record<string, string>];",
    "export type MaterialLook = {",
    "  name: string; rank: number; base: string; light: string; dark: string; rim: string; ink: string; glow: string;",
    "  accent?: string; texture: string; motion: string;",
    "};",
    "",
    "export const MOTIFS: Record<string, MotifPart[]> = {",
    ...Object.entries(motifs).map(([key, parts]) => `  ${JSON.stringify(key)}: ${JSON.stringify(parts)},`),
    "};",
    "",
    "export const ALIASES: Record<string, string> = {",
    ...Object.entries(aliases).map(([key, value]) => `  ${JSON.stringify(key)}: ${JSON.stringify(value)},`),
    "};",
    "",
    "export const MATERIAL_LOOKS: Record<string, MaterialLook> = {",
    ...Object.entries(materials).map(([key, look]) => `  ${JSON.stringify(key)}: ${JSON.stringify(look)},`),
    "};",
    "",
    "// Erfolge neu, Stufe 4 (#2742): Medaillen je Material (Medal.jsx, materials.js), Einschlag (ceremony/select.js) und",
    "// Antippen (medalBurst.js, tap.js) - wie im Web.",
    "export type MedalTone = {",
    "  light?: string; base?: string; dark?: string; text?: string;",
    "  flame?: string[]; ring?: { base: string; hot: string; spark: string };",
    "};",
    "export type CoinFx = { texture?: string; sheen?: string; glints?: boolean; rivets?: boolean; arcs?: boolean };",
    "export type Impact = { step: number; fall: number; squash: number; rings: number; shake: number; flash: number; glow: boolean; calm: number; drop: number };",
    "export type Choreography = { move: string; parts: Array<[string, number]>; waves?: number; glow?: boolean; flash?: boolean; prism?: number; length: number };",
    "",
    "export const MEDAL_TONES: Record<string, MedalTone> = {",
    ...Object.entries(medals.tones).map(([key, tone]) => `  ${json(key)}: ${json(tone)},`),
    "};",
    "",
    `export const COIN_FX: Record<string, CoinFx> = ${json(medals.art.COIN_FX)};`,
    `export const GEM_OUTLINE = ${json(medals.art.GEM_OUTLINE)};`,
    `export const GEM_FACETS: string[] = ${json(medals.art.GEM_FACETS)};`,
    `export const GEM_SHADES: string[] = ${json(medals.art.GEM_SHADES)};`,
    `export const GEM_HUES: string[] = ${json(medals.art.GEM_HUES)};`,
    `export const GEM_TABLE = ${json(medals.art.GEM_TABLE)};`,
    `export const GEM_ENGRAVING = ${json(medals.art.GEM_ENGRAVING)};`,
    `export const GEM_FLASH_GROUPS: number[][] = ${json(medals.art.GEM_FLASH_GROUPS)};`,
    `export const GEM_LOCKED: string[] = ${json(medals.art.GEM_LOCKED)};`,
    `export const RIVET_ANGLES: number[] = ${json(medals.art.RIVET_ANGLES)};`,
    "export type MedalGeometry = {",
    "  coinGlints: Array<[number, number, number]>; gemGlints: Array<[number, number, number]>; sheenWidth: { coin: number; gem: number };",
    "  rivetRadius: number; rivetSize: number; orbit: number; rim: number; ring: number; face: number; progress: number;",
    "};",
    `export const MEDAL_GEOMETRY: MedalGeometry = ${json(medals.geometry)};`,
    "",
    "export const IMPACTS: Record<string, Impact> = {",
    ...Object.entries(medals.impacts).map(([key, impact]) => `  ${json(key)}: ${json(impact)},`),
    "};",
    `export const LEGENDARY_IMPACT_MS = ${json(medals.legendaryImpactMs)};`,
    `export const STACK_MIN = ${json(medals.stackMin)};`,
    "",
    "export const CHOREOGRAPHY: Record<string, Choreography> = {",
    ...Object.entries(medals.choreography).map(([key, choreo]) => `  ${json(key)}: ${json(choreo)},`),
    "};",
    `export const LEGENDARY_TAP: { reach: number; more: number } = ${json(medals.legendaryTap)};`,
    "",
  ];
  return lines.join("\n");
}

module.exports = { build, OUT };

if (require.main === module) {
  // Seit Teil B (#2742) auch die Wappen und Bewegungen der Szenen (scene-art.js) - eine eigene Datei, gleich geprüft.
  const sceneArt = require("./scene-art");
  const outputs = [[OUT, build()], [sceneArt.OUT, sceneArt.build()]];
  if (process.argv.includes("--check")) {
    const stale = outputs.filter(([file, next]) => readIfPresent(file) !== next).map(([file]) => path.basename(file));
    if (stale.length) {
      console.error(`${stale.join(", ")} passt nicht mehr zum Web – bitte \`npm run sync:badge-art\` ausführen.`);
      process.exit(1);
    }
    console.log("Abzeichen-Kunst der App ist aktuell.");
  } else {
    for (const [file, next] of outputs) {
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(file, next, "utf8");
      console.log(`geschrieben: ${path.relative(process.cwd(), file)}`);
    }
  }
}

#!/usr/bin/env node
// Geheime Erfolge bleiben geheim (#2741): Im ausgelieferten Code (dist/) darf weder der Code noch der Name eines geheimen
// Erfolgs stehen. Die Szenen laden über neutrale Kennungen (scene_id) - wer das Bundle liest, erfährt nicht, welche Erfolge
// es gibt und wie sie heißen.
//
// Codes und Namen kommen aus dem Katalog im Backend (backend/achievement_catalog/catalog_d.py, female_names.py) - so
// fällt ein neuer geheimer Erfolg sofort auf. Gesucht wird:
//   - der Code als Zeichenkette ("konami", 'lost', `echo`),
//   - der Name und die weibliche Form als ganzes Wort in einer Zeichenkette.
//
//   yarn build && node scripts/check-secret-bundle.mjs           prüfen (Exit 1 bei Funden)
//   node scripts/check-secret-bundle.mjs --dist <ordner>          anderer Build-Ordner

import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const FRONTEND = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const REPO = path.resolve(FRONTEND, "..");

/** Die geheimen Gruppen aus dem Katalog: [{ code, names: [...] }]. */
export function secretCatalog(repo = REPO) {
  const catalog = readFileSync(path.join(repo, "backend/achievement_catalog/catalog_d.py"), "utf8");
  const female = readFileSync(path.join(repo, "backend/achievement_catalog/female_names.py"), "utf8");
  const femaleNames = {};
  for (const hit of female.matchAll(/^\s*"([a-z0-9_]+)":\s*"([^"]+)",/gm)) femaleNames[hit[1]] = hit[2];
  const secrets = [];
  for (const hit of catalog.matchAll(/_hidden\(\s*"([a-z0-9_]+)",\s*"([^"]+)"/g)) {
    const names = [hit[2], femaleNames[hit[1]]].filter(Boolean);
    secrets.push({ code: hit[1], names });
  }
  return [...secrets, ...secretNegatives(repo, femaleNames)];
}

/**
 * Die geheimen Negativ-Erfolge (#2741, Teil B): „Geheime Fun-Awards“ und „Geheime Patzer“ - Gruppen und Stufen samt
 * weiblicher Form, aus backend/achievement_catalog/legacy.py. Für sie gilt dieselbe Regel wie für die Geheimen.
 */
export function secretNegatives(repo = REPO, femaleNames = {}) {
  const legacy = readFileSync(path.join(repo, "backend/achievement_catalog/legacy.py"), "utf8");
  const out = [];
  for (const hit of legacy.matchAll(/\{"code": "(neg_fun|neg_secret_fun)", "name": "([^"]+)"/g)) out.push({ code: hit[1], names: [hit[2]] });
  // Fun-Awards: _t("neg_…", "neg_fun", 1, "Name", …)
  for (const hit of legacy.matchAll(/_t\("(neg_[a-z0-9_]+)", "neg_fun", \d+, "([^"]+)"/g)) {
    out.push({ code: hit[1], names: [hit[2], femaleNames[hit[1]]].filter(Boolean) });
  }
  // Patzer: ("neg_…", "Name", "Beschreibung", "symbol") in negative_specs - die Stufen der Gruppe neg_secret_fun.
  const block = legacy.slice(legacy.indexOf("negative_specs = ["), legacy.indexOf('"neg_secret_fun", 1'));
  for (const hit of block.matchAll(/\("(neg_[a-z0-9_]+)", "([^"]+)", "[^"]*", "[a-z0-9-]+"\)/g)) {
    out.push({ code: hit[1], names: [hit[2], femaleNames[hit[1]]].filter(Boolean) });
  }
  return out;
}

// Begründete Ausnahmen: Wörter, die als Code eines geheimen Erfolgs gelten, im Bundle aber etwas anderes bedeuten - oder
// deren Umbau Server und App mit ändern müsste. Jede neue Ausnahme braucht eine Begründung im PR.
export const ALLOWED = {
  lost: "Ergebnis eines Matches („won“/„lost“) in Liga und Tabellen - kein Bezug zum Erfolg „Verlaufen“.",
  konami: "Name des Signals, das die Tastenfolge an den Server meldet (seasons/secretFinds.js, Server und App zählen danach), "
    + "und Schlüssel des Motivs in badgeArt.jsx (die App erzeugt ihre Motive daraus) - Umbenennen erst mit dem App-Paket (Stufe 4).",
};

const escape = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Funde in einem Text: [{ code, word, kind }]. */
export function findSecrets(text, secrets) {
  const hits = [];
  for (const { code, names } of secrets) {
    if (new RegExp(`["'\`]${escape(code)}["'\`]`).test(text)) hits.push({ code, word: code, kind: "Code" });
    for (const name of names) {
      // Ein ganzes Wort in einer Zeichenkette - „Echo“ in „Echolot“ zählt nicht.
      if (new RegExp(`(?<![\\p{L}\\p{N}_-])${escape(name)}(?![\\p{L}\\p{N}_-])`, "u").test(text)) hits.push({ code, word: name, kind: "Name" });
    }
  }
  return hits;
}

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) return files(full);
    return /\.(js|mjs|css|html|json|map)$/.test(name) && !name.endsWith(".map") ? [full] : [];
  });
}

function main() {
  const index = process.argv.indexOf("--dist");
  const dist = index > 0 ? path.resolve(process.argv[index + 1]) : path.join(FRONTEND, "dist");
  if (!existsSync(dist)) {
    console.error(`Kein Build unter ${dist} - erst „yarn build“.`);
    process.exit(2);
  }
  const secrets = secretCatalog();
  if (secrets.length < 10) {
    console.error(`Nur ${secrets.length} geheime Erfolge im Katalog gefunden - liest das Skript den Katalog noch richtig?`);
    process.exit(2);
  }
  const found = [];
  const known = new Set();
  for (const file of files(dist)) {
    for (const hit of findSecrets(readFileSync(file, "utf8"), secrets)) {
      if (ALLOWED[hit.word]) known.add(hit.word);
      else found.push({ file: path.relative(FRONTEND, file), ...hit });
    }
  }
  for (const word of known) console.log(`bekannt: „${word}“ - ${ALLOWED[word]}`);
  if (found.length) {
    for (const hit of found) console.log(`${hit.file}: ${hit.kind} „${hit.word}“ (${hit.code})`);
    console.error(`\n${found.length} Funde: Codes und Namen geheimer Erfolge gehören nicht ins Bundle (#2741) - Szenen nur über scene_id.`);
    process.exit(1);
  }
  console.log(`Geheime Erfolge: ${secrets.length} Codes und ihre Namen kommen in ${files(dist).length} Dateien nicht vor – ok`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}

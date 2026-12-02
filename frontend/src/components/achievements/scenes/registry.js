import { useEffect, useState } from "react";

// Erfolge neu, Stufe 3 (#2741): das Szenen-Register. Jede Szene (geheim) bzw. jedes Wappen (legendär) ist ein eigener
// Baustein unter sets/<scene_id>.jsx und wird erst geladen, wenn eine Medaille ihn braucht. Geschlüsselt ist nur nach der
// neutralen Kennung (`scene_id`), die der Server bei gefundenen Geheimen, bei Legendären und in der Verwaltung mitschickt -
// kein Rückfall über Code oder Motiv. So steht im ausgelieferten Code weder ein Code noch ein Name eines geheimen Erfolgs
// (scripts/check-secret-bundle.mjs prüft das am fertigen Build).

const LOADERS = import.meta.glob("./sets/*.jsx");
const ID_FROM_PATH = /\/(s[0-9a-f]{6})\.jsx$/;

const loaders = new Map();
for (const [path, load] of Object.entries(LOADERS)) {
  const hit = path.match(ID_FROM_PATH);
  if (hit) loaders.set(hit[1], load);
}
const cache = new Map();
const pending = new Map();

/** Alle bekannten Kennungen - nur für die Vorschau der Verwaltung. */
export function sceneIds() {
  return [...loaders.keys()];
}

/** Ist die Kennung eine Szene? */
export function hasScene(id) {
  return Boolean(id) && loaders.has(String(id));
}

/** Die Szene, wenn sie schon geladen ist - sonst null. */
export function peekScene(id) {
  return (id && cache.get(String(id))) || null;
}

/** Die Szene laden (einmal je Kennung). Unbekannt oder Fehler: null. */
export function loadScene(id) {
  const key = String(id || "");
  if (!loaders.has(key)) return Promise.resolve(null);
  if (cache.has(key)) return Promise.resolve(cache.get(key));
  if (!pending.has(key)) {
    pending.set(key, loaders.get(key)()
      .then((module) => {
        const entry = { ...module.default, id: key };
        cache.set(key, entry);
        return entry;
      })
      .catch(() => {
        pending.delete(key);
        return null;
      }));
  }
  return pending.get(key);
}

/**
 * Die Szene zu einer Kennung - mit `kind` („secret“ für Geheim, „legendary“ für Legendär) nur, wenn sie zur Art der
 * Medaille passt. Bis der Baustein da ist, liefert der Hook null (die Medaille zeigt solange ihr schlichtes Abzeichen).
 */
export function useScene(id, kind = null) {
  const key = hasScene(id) ? String(id) : null;
  const [, setLoaded] = useState(0);
  const entry = peekScene(key);
  useEffect(() => {
    if (!key || entry) return undefined;
    let live = true;
    loadScene(key).then((loaded) => { if (live && loaded) setLoaded((n) => n + 1); });
    return () => { live = false; };
  }, [key, entry]);
  if (!entry || (kind && entry.kind !== kind)) return null;
  return entry;
}

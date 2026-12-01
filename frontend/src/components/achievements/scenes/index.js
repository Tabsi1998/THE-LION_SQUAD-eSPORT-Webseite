import codes from "./sceneCodes.json";
import { SECRET_SCENES } from "./secretScenes";
import { LEGEND_CRESTS } from "./legendCrests";
import "./scenes.css";

// Erfolge neu, Stufe 3 (#2741): das Szenen-Register - je Gruppen-Code die Szene (geheim) bzw. das Wappen (legendär), die
// Bewegung in der Medaille und das Antippen. Welche Codes es geben muss, steht in sceneCodes.json; der Wächter im Backend
// (tests/test_achievement_scenes_flow.py) gleicht die Liste mit dem Katalog ab, Vitest prüft, dass jede Szene da ist.
// Ohne Gruppen-Code (Zeremonie, Teilen, Vorschau) findet sich die Szene über das Motiv (`art`) der Gruppe.

const BY_CODE = {};
const BY_ART = { secret: {}, legendary: {} };
for (const [code, entry] of Object.entries(SECRET_SCENES)) {
  BY_CODE[code] = { ...entry, code, kind: "secret" };
  BY_ART.secret[entry.art] ??= BY_CODE[code];
}
for (const [code, entry] of Object.entries(LEGEND_CRESTS)) {
  BY_CODE[code] = { ...entry, code, kind: "legendary" };
  BY_ART.legendary[entry.art] ??= BY_CODE[code];
}

export const SECRET_SCENE_CODES = Object.freeze([...codes.secret]);
export const LEGEND_SCENE_CODES = Object.freeze([...codes.legendary]);

/**
 * Die Szene zu einem Gruppen-Code - oder, mit `material` („hidden“, „legendary“), zum Motiv der Gruppe. So bekommt ein
 * Motiv nur die Szene seiner Art: ein legendärer Erfolg nie die eines geheimen.
 */
export function sceneFor(key, material = null) {
  const wanted = String(key || "");
  if (!wanted) return null;
  const byCode = BY_CODE[wanted];
  const kind = material === "hidden" ? "secret" : material === "legendary" ? "legendary" : null;
  if (byCode && (!kind || byCode.kind === kind)) return byCode;
  if (kind) return BY_ART[kind][wanted] || null;
  return null;
}

/** Alle Szenen einer Art in der Reihenfolge von sceneCodes.json - für die Vorschau der Verwaltung. */
export function scenesOf(kind) {
  return (kind === "secret" ? SECRET_SCENE_CODES : LEGEND_SCENE_CODES).map((code) => BY_CODE[code]).filter(Boolean);
}

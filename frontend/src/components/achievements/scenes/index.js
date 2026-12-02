import { MATERIAL_ORDER } from "../materials";
import { registerTapScene } from "../tap";
import { loadScene, sceneIds } from "./registry";
import { tapScene } from "./sceneBurst";
import "./scenes.css";

// Antippen (#2763): Geheim und Legendär spielen ihre eigene Szene - je Material angemeldet, gefunden über scene_id.
// Teil B: auch die Blechplaketten (Negativ und Fun). Ihre Stufen tragen noch ihr altes Material (meist Bronze, alte Vergaben
// Geheim) - darum hängt die Szene an jedem Material. Sie übernimmt nur, wenn die Vergabe eine passende Szene hat, sonst
// spielt die Animation des Materials. Ein Gruppen-Code taugt nicht: die geheimen Fun-Gruppen stehen nie im Bundle.
for (const material of MATERIAL_ORDER) registerTapScene({ material }, tapScene);

// Erfolge neu, Stufe 3 (#2741): Szenen der geheimen und Wappen der legendären Erfolge - der Zugang für Badge, Verleihung,
// Pfad und Vorschau. Geladen wird je Szene ein eigener Baustein (registry.js); Antippen steht in sceneBurst.js.
export { hasScene, loadScene, peekScene, sceneIds, useScene } from "./registry";

/** Alle Szenen einer Art, geladen - nur für die Vorschau der Verwaltung (die sieht alles). */
export async function loadScenesOf(kind) {
  const entries = await Promise.all(sceneIds().map((id) => loadScene(id)));
  return entries.filter((entry) => entry && entry.kind === kind);
}

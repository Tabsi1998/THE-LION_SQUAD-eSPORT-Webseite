import { loadScene, sceneIds } from "./registry";
import "./scenes.css";

// Erfolge neu, Stufe 3 (#2741): Szenen der geheimen und Wappen der legendären Erfolge - der Zugang für Badge, Verleihung,
// Pfad und Vorschau. Geladen wird je Szene ein eigener Baustein (registry.js); Antippen steht in sceneBurst.js.
export { hasScene, loadScene, peekScene, sceneIds, useScene } from "./registry";

/** Alle Szenen einer Art, geladen - nur für die Vorschau der Verwaltung (die sieht alles). */
export async function loadScenesOf(kind) {
  const entries = await Promise.all(sceneIds().map((id) => loadScene(id)));
  return entries.filter((entry) => entry && entry.kind === kind);
}

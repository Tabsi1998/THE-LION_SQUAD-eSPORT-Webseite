import { MATERIAL_LOOKS } from "./materials";
import { tapMaterial } from "./tap";

// Die Stufe einer Vergabe als Wort (#2763): nur der Materialname - „Gold“, „Holz“, „Legendär“, „Geheim“. Keine Zahl dahinter
// (Fabian, 02.12.2026: „Gold“, nicht „Gold V“ - die Zahl steht schon im Namen der Stufe). Eigene kleine Datei, damit die
// Dashboard-Kachel nicht den ganzen Erfolge-Pfad lädt.

/** „Gold“, „Holz“ - der Name des Materials, wie das Abzeichen es zeichnet. */
export function stageLabel(award) {
  const material = tapMaterial(award);
  return award?.material_name || MATERIAL_LOOKS[material]?.name || award?.level_name || "";
}

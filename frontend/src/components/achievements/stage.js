import { MATERIAL_LOOKS } from "./materials";
import { tapMaterial } from "./tap";

// Die Stufe einer Vergabe als Wort (#2763): Material und Rang wie in der Demo - „Gold V“, „Holz I“. Legendär und Geheim
// tragen nur ihren Namen. Eigene kleine Datei, damit die Dashboard-Kachel nicht den ganzen Erfolge-Pfad lädt.

const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII"];

/** „Gold V“, „Holz I“ - Legendär und Geheim nur mit ihrem Namen (kein Rang). */
export function stageLabel(award) {
  const material = tapMaterial(award);
  const name = award?.material_name || MATERIAL_LOOKS[material]?.name || award?.level_name || "";
  // Ohne Rang aus dem Material - nur, wenn das Material auch wirklich mitkommt (nicht aus einem alten Level geraten).
  const rank = Number(award?.rank || (award?.material ? MATERIAL_LOOKS[material]?.rank : 0) || 0);
  return rank >= 1 && rank <= 7 && material !== "legendary" && material !== "hidden" ? `${name} ${ROMAN[rank]}` : name;
}

import { ALIASES, MATERIAL_LOOKS, MEDAL_TONES, MOTIFS, type MaterialLook } from "./badgeArt.generated";

// Erfolge II (E13, #623): Zugriff auf die Abzeichen-Kunst der App - dieselben Regeln wie badgeArt.jsx und
// materials.js im Web (Motiv der Gruppe, sonst ein Verwandter; Material aus dem neuen Feld, sonst aus dem
// alten Level 1–5).

export const MATERIAL_ORDER = Object.keys(MATERIAL_LOOKS);
export const BADGE_ART_KEYS = Object.keys(MOTIFS);

export function resolveArt(key?: string | null): string | null {
  const wanted = String(key || "").trim();
  if (MOTIFS[wanted]) return wanted;
  const alias = ALIASES[wanted];
  return alias && MOTIFS[alias] ? alias : null;
}

export function hasMotif(key?: string | null): boolean {
  return resolveArt(key) !== null;
}

/** Altes Level 1–5 → Material, wie im Backend (5 ist Legendär, bei Negativ Geheim; eine Sonderauszeichnung auch Legendär). */
export function materialForLevel(level?: number | null, { negative = false }: { negative?: boolean; special?: boolean } = {}): string {
  const n = Number(level || 1);
  if (n >= 5) return negative ? "hidden" : "legendary";
  return ({ 1: "bronze", 2: "silver", 3: "gold", 4: "platinum" } as Record<number, string>)[n] || "bronze";
}

export type Look = MaterialLook & { key: string };

export function lookFor(material?: string | null, level?: number | null, options: { negative?: boolean; special?: boolean } = {}): Look {
  const key = material && MATERIAL_LOOKS[material] ? material : materialForLevel(level, options);
  return { key, ...MATERIAL_LOOKS[key] };
}

/** Hat das Material eine Medaille (Holz bis Diamant)? Legendär und Geheim nicht - wie isMedalMaterial im Web. */
export function isMedalMaterial(material?: string | null): boolean {
  return Boolean(material && material !== "locked" && MEDAL_TONES[material]?.base);
}

/**
 * Schriftfarbe eines Materials für Namen und Etiketten (wie medalTextColor im Web) - offene Stufen grau, unbekannte im
 * Vereinsblau. Jede Schrift liegt über 4,5 : 1 auf den dunklen Karten.
 */
export function medalTextColor(material?: string | null, { earned = true }: { earned?: boolean } = {}): string {
  if (!earned) return "rgba(255,255,255,0.6)";
  return (material && (MEDAL_TONES[material]?.text || MATERIAL_LOOKS[material]?.rim)) || "#23AAE1";
}

export type StageAward = { material?: string | null; material_name?: string | null; level?: number | null; level_name?: string | null; negative?: boolean; is_negative?: boolean; special?: boolean };

/** Das Material einer Vergabe, wie das Abzeichen es zeichnet (tapMaterial im Web) - mit Sonderauszeichnung und Negativ wie dort. */
export function stageMaterial(award?: StageAward | null): string {
  return lookFor(award?.material, award?.level, { special: Boolean(award?.special), negative: Boolean(award?.negative ?? award?.is_negative) }).key;
}

/**
 * Die Stufe als Wort (#2768, wie stageLabel im Web): nur der Materialname - „Gold“, nicht „Gold V“; die Zahl steht
 * schon im Namen der Stufe.
 */
export function stageLabel(award?: StageAward | null): string {
  return award?.material_name || MATERIAL_LOOKS[stageMaterial(award)]?.name || award?.level_name || "";
}

/** Name des Materials einer Stufe: neues Feld, sonst der Name zum alten Level. */
export function materialName(tier?: { material?: string | null; material_name?: string | null; level?: number | null } | null): string {
  if (tier?.material && MATERIAL_LOOKS[tier.material]) return MATERIAL_LOOKS[tier.material].name;
  if (tier?.material_name) return tier.material_name;
  return lookFor(null, tier?.level).name;
}

/** Leitfarbe des Materials (Rand) - für Texte und Ränder neben dem Abzeichen. */
export function materialColor(tier?: { material?: string | null; level?: number | null } | null): string {
  return lookFor(tier?.material, tier?.level).rim;
}

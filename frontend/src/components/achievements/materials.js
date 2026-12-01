// Erfolge II (E8, #618): die neun Material-Looks als Farben und Eigenheiten. Jedes Material hat einen
// eigenen Charakter (Holz mit Maserung, Eisen gebürstet, Bronze mit Glanzlauf, Silber mit Spiegelblitz,
// Gold geprägt, Platin mit Eiskristallen, Diamant mit Facetten und Prisma, Legendär rot mit Löwenrelief,
// Geheim violett mit Fragezeichen). Das Abzeichen (Badge.jsx) baut daraus Verläufe, Rand und Effekte.

export const MATERIAL_LOOKS = {
  wood: {
    name: "Holz", rank: 1,
    base: "#7A5330", light: "#C08A55", dark: "#3E2914", rim: "#A0703C", ink: "#F3DDC0", glow: "#A0703C",
    texture: "grain", motion: "none",
  },
  iron: {
    name: "Eisen", rank: 2,
    base: "#6B7178", light: "#B4BAC0", dark: "#2E3237", rim: "#9AA0A6", ink: "#F1F3F5", glow: "#9AA0A6",
    texture: "brushed", motion: "spark",
  },
  bronze: {
    name: "Bronze", rank: 3,
    base: "#9A5E22", light: "#E3A25C", dark: "#4A2B0E", rim: "#CD7F32", ink: "#FFE7C8", glow: "#CD7F32",
    texture: "gloss", motion: "sheen",
  },
  silver: {
    name: "Silber", rank: 4,
    base: "#8E9296", light: "#E8EAEC", dark: "#3F4245", rim: "#C0C0C0", ink: "#FFFFFF", glow: "#C0C0C0",
    texture: "mirror", motion: "flash",
  },
  gold: {
    name: "Gold", rank: 5,
    base: "#B8900B", light: "#FFE066", dark: "#5C4706", rim: "#FFD700", ink: "#FFF6CC", glow: "#FFD700",
    texture: "emboss", motion: "sparkle",
  },
  platinum: {
    name: "Platin", rank: 6,
    base: "#20617A", light: "#85DAFC", dark: "#0B2530", rim: "#23AAE1", ink: "#E6F9FF", glow: "#23AAE1",
    texture: "ice", motion: "crystals",
  },
  diamond: {
    name: "Diamant", rank: 7,
    base: "#5CB8CF", light: "#E9FCFF", dark: "#1C5563", rim: "#B9F2FF", ink: "#FFFFFF", glow: "#B9F2FF",
    texture: "facets", motion: "prism",
  },
  legendary: {
    name: "Legendär", rank: 8,
    base: "#9E1A12", light: "#FF7A6E", dark: "#3E0905", rim: "#FF3B30", ink: "#FFE8E5", glow: "#FF3B30", accent: "#FFD700",
    texture: "lion", motion: "flame",
  },
  hidden: {
    name: "Geheim", rank: 9,
    base: "#5B2A8F", light: "#C79BFF", dark: "#22103A", rim: "#A855F7", ink: "#F3E8FF", glow: "#A855F7",
    texture: "veil", motion: "turn",
  },
};

export const MATERIAL_ORDER = Object.keys(MATERIAL_LOOKS);

// Erfolge neu, Stufe 1 (#2739): die Medaillen Holz bis Diamant in den Tönen der abgenommenen Demo vom 01.12.2026 -
// hell (Glanzkante, Motiv), Grund, dunkel (Schatten), Schrift (Materialname auf dunklem Grund, WCAG AA). „locked“ ist
// die graue Silhouette. Bewusst neben MATERIAL_LOOKS: die App liest nur MATERIAL_LOOKS (sync-badge-art) und bekommt die
// Medaillen erst mit ihrem eigenen Paket (Stufe 4). Legendär und Geheim behalten bis Stufe 3 ihr altes Abzeichen.
export const MEDAL_TONES = {
  wood: { light: "#E6B07A", base: "#A8693A", dark: "#4E2A11", text: "#D4914F" },
  iron: { light: "#D3D8DF", base: "#7D848E", dark: "#33373D", text: "#B4BBC4" },
  bronze: { light: "#F3BB86", base: "#C27531", dark: "#5C3010", text: "#E08A3C" },
  silver: { light: "#FFFFFF", base: "#BCC5D0", dark: "#5F6873", text: "#DCE3EA" },
  gold: { light: "#FFF0B0", base: "#E3B23C", dark: "#7A560A", text: "#F5C842" },
  platinum: { light: "#D4F2FF", base: "#23AAE1", dark: "#0C3F57", text: "#5CC6F0" },
  diamond: { light: "#FFFFFF", base: "#B9F2FF", dark: "#3F8FB0", text: "#B9F2FF" },
  locked: { light: "#50545B", base: "#2C2F34", dark: "#18191C", text: "#70757E" },
  // Legendär und Geheim haben (noch) keine Medaille, nur ihre Schrift (#2740): ihre Randfarbe (rim oben) liegt als Text zu
  // knapp an 4,5 : 1 auf dem dunklen Grund, das hellere Rot und Violett mit Luft darüber.
  // Angeheftete Karte (#2763) wie die Demo: der Name im Flammen-Verlauf (hell → Gold → Rot, wie `.legend-title`) und der
  // drehende Rahmen (Glut, heißer Bogen, Lichtpunkt). Jede Flammenfarbe liegt über 4,5 : 1 auf dem Grund der Karte
  // (materials.test.js rechnet nach).
  legendary: {
    text: "#FF7A6E",
    flame: ["#FFF2B8", "#FFD27A", "#FF6B5E"],
    ring: { base: "#E0362C", hot: "#FF5A4E", spark: "#FFC2A8" },
  },
  hidden: { text: "#C79BFF" },
};

/** Hat das Material eine Medaille (Holz bis Diamant)? Legendär und Geheim nicht - sie tragen hier nur ihre Schrift. */
export function isMedalMaterial(material) {
  return Boolean(material && material !== "locked" && MEDAL_TONES[material]?.base);
}

/**
 * Schriftfarbe eines Materials für Namen und Etiketten - offene Stufen grau, unbekannte im Vereinsblau. Jede Schrift liegt
 * über 4,5 : 1 auf den dunklen Karten (Legendär und Geheim mit eigenem, hellerem Ton statt der Randfarbe, #2740).
 */
export function medalTextColor(material, { earned = true } = {}) {
  if (!earned) return "rgba(255,255,255,0.6)";
  return MEDAL_TONES[material]?.text || MATERIAL_LOOKS[material]?.rim || "#23AAE1";
}

// Alte Clients / alte Vergaben tragen nur ein Level 1–5: daraus das Material, wie im Backend.
export function materialForLevel(level, { special = false, negative = false } = {}) {
  const n = Number(level || 1);
  if (n >= 5) return negative ? "hidden" : special ? "legendary" : "legendary";
  return { 1: "bronze", 2: "silver", 3: "gold", 4: "platinum" }[n] || "bronze";
}

export function lookFor(material, level, options) {
  const key = material && MATERIAL_LOOKS[material] ? material : materialForLevel(level, options);
  return { key, ...MATERIAL_LOOKS[key] };
}

export function rankNotches(rank, material) {
  const n = Number(rank || 0);
  if (n >= 1 && n <= 7) return n;
  return MATERIAL_LOOKS[material]?.rank <= 7 ? MATERIAL_LOOKS[material].rank : 0;
}

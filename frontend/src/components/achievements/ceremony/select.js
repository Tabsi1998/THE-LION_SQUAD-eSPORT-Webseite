// Erfolge II (E8, #618): welcher Ablauf für welches Paket. Reine Funktionen ohne DOM, damit die Auswahl
// testbar bleibt: Material und Kategorie der höchsten Stufe bestimmen Look und Bewegung, das Paket und
// sein Kontext den Sonderablauf. Negatives bekommt nie eine Zeremonie.

import { MATERIAL_LOOKS, materialForLevel } from "../materials";

import { ROLE_COLORS } from "@/lib/categoryColors";

// Erfolge neu, Stufe 2 (#2740): Wie die Medaille auf die Bühne kommt, hängt am Material, nicht mehr an der Kategorie.
// Holz bis Diamant schlagen ein - jede Stufe etwas größer: höher der Fall (vh), stärker das Stauchen beim Aufsetzen,
// mehr Bodenwellen, ein Rütteln der Bühne (px), ein Lichtblitz (Deckkraft) und mehr Teilchen (calm, wie medalBurst.js).
// `drop` ist die Dauer des Falls in ms, aufgesetzt wird bei 60 %. Legendär rollt Banner ab, Geheim kommt aus dem Rauch.
export const IMPACTS = Object.freeze({
  wood: { step: 1, fall: 34, squash: 0.05, rings: 1, shake: 0, flash: 0, glow: false, calm: 0.5, drop: 640 },
  iron: { step: 2, fall: 42, squash: 0.07, rings: 1, shake: 2, flash: 0, glow: false, calm: 0.6, drop: 680 },
  bronze: { step: 3, fall: 50, squash: 0.08, rings: 1, shake: 2, flash: 0.08, glow: true, calm: 0.7, drop: 720 },
  silver: { step: 4, fall: 58, squash: 0.09, rings: 2, shake: 3, flash: 0.12, glow: true, calm: 0.8, drop: 760 },
  gold: { step: 5, fall: 66, squash: 0.1, rings: 2, shake: 4, flash: 0.18, glow: true, calm: 0.9, drop: 800 },
  platinum: { step: 6, fall: 70, squash: 0.11, rings: 3, shake: 5, flash: 0.22, glow: true, calm: 1, drop: 840 },
  diamond: { step: 7, fall: 74, squash: 0.12, rings: 3, shake: 6, flash: 0.28, glow: true, calm: 1.15, drop: 880 },
});
/** Wann Legendär (Banner, dann Aufschlag) und Geheim (Rauch) aufsetzen - danach kommt der Text. */
export const LEGENDARY_IMPACT_MS = 900;
export const HIDDEN_IMPACT_MS = 1150;

/** Der Auftritt eines Materials: „impact“ (Holz bis Diamant), „banners“ (Legendär) oder „reveal“ (Geheim). */
export function entranceOf(material) {
  if (material === "legendary") return "banners";
  if (material === "hidden") return "reveal";
  return "impact";
}

/** Ab wann aufgesetzt ist (ms) - ab da Teilchen, Wellen und der Text. */
export function impactAt(material) {
  if (material === "legendary") return LEGENDARY_IMPACT_MS;
  if (material === "hidden") return HIDDEN_IMPACT_MS;
  const impact = IMPACTS[material] || IMPACTS.wood;
  return Math.round(impact.drop * 0.6);
}

// Ab so vielen Erfolgen kommt immer erst die Sammel-Verleihung - alle Medaillen gemeinsam, dazu „Einzeln ansehen“.
export const STACK_MIN = 2;

export const SEQUENCES = Object.freeze({
  single: { duration: 7000, label: "Neues Achievement" },
  stack: { duration: 3000, perItem: 2500, label: "Sammel-Verleihung" },
  first: { duration: 13000, label: "Dein erster Erfolg" },
  group: { duration: 11000, label: "Gruppe abgeschlossen" },
  category: { duration: 9500, label: "Kategorie abgeschlossen" },
  diamond: { duration: 12000, label: "Diamant" },
  // Legendär (#2740): Banner rollen ab, die Medaille schlägt ein - kürzer als die 10 s davor.
  legendary: { duration: 7000, label: "Legendär" },
  levelup: { duration: 9000, label: "Level-Aufstieg" },
  // Neuberechnung (#2340): alle nachgerechneten Stufen auf einmal, je gezeigtem Abzeichen etwas länger.
  recount: { duration: 6500, perItem: 150, label: "Nachträglich bekommen" },
});
// So viele Abzeichen zeigt die Sammel-Zeremonie der Neuberechnung; der Rest steht als „+ n weitere“ daneben.
export const RECOUNT_SHOWN = 12;
export const SEQUENCE_KEYS = Object.freeze(Object.keys(SEQUENCES));

const LEGACY_CATEGORY = { content: "creator", progression: "profile" };

export function categoryOf(tier) {
  const raw = tier?.category || tier?.group_category || "special";
  return LEGACY_CATEGORY[raw] || raw;
}

export function materialOf(tier) {
  if (tier?.material && MATERIAL_LOOKS[tier.material]) return tier.material;
  return materialForLevel(tier?.level, { negative: Boolean(tier?.is_negative), special: categoryOf(tier) === "special" });
}

export function rankOf(tier) {
  const rank = Number(tier?.rank || 0);
  if (rank > 0) return rank;
  return MATERIAL_LOOKS[materialOf(tier)]?.rank || 1;
}

// Höchste Stufe zuerst: Rang, dann Punkte, dann Name - die steht vorne auf der Bühne.
export function sortByRank(tiers) {
  return [...tiers].sort((a, b) => rankOf(b) - rankOf(a) || Number(b.points || 0) - Number(a.points || 0) || String(a.name || "").localeCompare(String(b.name || ""), "de"));
}

function isNegative(tier) {
  return Boolean(tier?.is_negative || categoryOf(tier) === "negative");
}

/**
 * Das Paket beschreiben: aus dem frischen Katalog (/achievements/me) und den neuen Stufen ergibt sich,
 * ob es der erste Erfolg überhaupt ist, ob eine Gruppe oder eine Kategorie damit vollständig wurde.
 */
export function describePackage(groups = [], fresh = []) {
  const freshCodes = new Set(fresh.map((t) => t.code));
  let earnedTotal = 0;
  let groupCompleted = null;
  let categoryCompleted = null;
  const byCategory = {};
  for (const group of groups) {
    if (group.is_negative) continue;
    const tiers = group.tiers || [];
    const earned = tiers.filter((t) => t.earned);
    earnedTotal += earned.length;
    const touched = tiers.some((t) => freshCodes.has(t.code));
    const measurable = tiers.filter((t) => !t.manual_only && t.condition_status !== "planned");
    const complete = measurable.length > 0 && measurable.every((t) => t.earned);
    const cat = categoryOf(group);
    const row = (byCategory[cat] ||= { groups: 0, complete: 0, touched: false });
    row.groups += 1;
    if (complete) row.complete += 1;
    if (touched) row.touched = true;
    if (touched && complete && tiers.length >= 3 && !groupCompleted) groupCompleted = group.code;
  }
  for (const [cat, row] of Object.entries(byCategory)) {
    if (row.touched && row.groups > 0 && row.complete === row.groups && row.groups >= 3) { categoryCompleted = cat; break; }
  }
  return { firstEver: earnedTotal > 0 && earnedTotal === fresh.length, groupCompleted, categoryCompleted };
}

/**
 * Der Plan für ein Paket: Sonderablauf, Material, Bewegung, Dauer, Klang und die Stufen in Bühnenfolge.
 * Gibt null zurück, wenn es nichts zu feiern gibt (leer oder nur Negatives).
 */
/**
 * Texte für den Level-Teil einer Zeremonie: ein Aufstieg („Level 12 erreicht“, darunter der Titel) oder ein Prestige
 * („Prestige“, n. Stern, Neustart bei Level 1). `heading`/`sub` gelten für eine reine Level-Zeremonie, `phaseSub`/
 * `phaseHeading` für die Level-Phase nach den Abzeichen.
 */
export function levelTexts(levelUp) {
  const level = Number(levelUp?.level || 1);
  const stars = Number(levelUp?.prestige || 0);
  if (levelUp?.prestigeGained && stars > 0) {
    const line = `${stars}. Stern · Neustart bei Level 1`;
    return { heading: "Prestige", sub: line, phaseSub: line, phaseHeading: "Prestige" };
  }
  return { heading: `Level ${level} erreicht`, sub: "Level-Aufstieg", phaseSub: `Level ${level} erreicht`, phaseHeading: levelUp?.title || "Aufstieg" };
}

/** Texte der Sammel-Zeremonie nach der Neuberechnung (#2340). */
export function recountTexts(count) {
  const n = Number(count || 0);
  return { heading: n === 1 ? "Du hast einen Erfolg nachträglich bekommen" : `Du hast ${n} Erfolge nachträglich bekommen`, sub: "Erfolge neu berechnet" };
}

export function planCeremony(pkg) {
  // Turnier-Platz (#1180): feierlich, aber ruhig - eigener Ablauf ohne Partikel (components/tls/podium/PlacementMoment).
  if (pkg?.placement) {
    return { id: pkg.id || `placement-${pkg.placement.key}`, sequence: "placement", placement: pkg.placement, particles: 0, tiers: [], levelUp: null };
  }
  // Saisonende-Moment (#1639): Aufstieg, Abstieg oder Meister - ruhig, ohne Partikel (components/tls/league/moment/SeasonMoment). Der
  // Meister bringt seine Belohnungen als zweite Karte mit (Fabian 26.11., A).
  if (pkg?.moments?.length) {
    return { id: pkg.id || `moments-${pkg.moments[0].id}`, sequence: "season", moment: pkg.moments[0], moments: pkg.moments,
      rewards: pkg.rewards || [], onRewardsShown: pkg.onRewardsShown || null, particles: 0, tiers: [], levelUp: null };
  }
  // Belohnungen der Liga (F.4, #2214): ruhig wie der Sieger-Moment - eigener Ablauf ohne Partikel (components/tls/rewards/RewardMoment).
  // Auch, wenn ein anderes Gerät den Moment davor schon hatte: Die Belohnungen bleiben.
  if (pkg?.rewards?.length) {
    return { id: pkg.id || `rewards-${pkg.rewards[0].id}`, sequence: "reward", rewards: pkg.rewards, particles: 0, tiers: [], levelUp: null };
  }
  // Hat die Prüfung vor dem Anzeigen keinen Moment übrig gelassen (ein anderes Gerät war schneller) und nichts mitgebracht: nichts zu zeigen.
  if (pkg?.moments) return null;
  const levelUp = pkg?.levelUp || null;
  const tiers = sortByRank((pkg?.tiers || []).filter((t) => !isNegative(t)));
  if (!tiers.length && !levelUp) return null;
  const context = pkg?.context || {};
  const top = tiers[0] || null;
  const material = top ? materialOf(top) : "gold";

  let sequence = "single";
  if (levelUp && !tiers.length) sequence = "levelup";
  else if (context.recount) sequence = "recount";
  // Ab zwei Erfolgen immer die Sammel-Verleihung (#2740) - erster Erfolg, Gruppe und Kategorie stehen dort in der Zeile darüber.
  else if (tiers.length >= STACK_MIN) sequence = "stack";
  else if (context.firstEver) sequence = "first";
  else if (context.categoryCompleted) sequence = "category";
  else if (context.groupCompleted) sequence = "group";
  else if (material === "legendary") sequence = "legendary";
  else if (material === "diamond") sequence = "diamond";

  const meta = SEQUENCES[sequence];
  let duration = meta.duration;
  if (sequence === "stack") duration = meta.duration + meta.perItem * tiers.length;
  if (sequence === "recount") duration = meta.duration + meta.perItem * Math.min(tiers.length, RECOUNT_SHOWN);
  const look = MATERIAL_LOOKS[material];
  return {
    id: pkg?.id || `${sequence}-${top?.code || "level"}-${Date.now()}`,
    sequence,
    label: meta.label,
    material,
    entrance: entranceOf(material),
    category: top ? categoryOf(top) : "profile",
    accent: look?.rim || ROLE_COLORS.honor,
    duration,
    tiers,
    top,
    // „Einzeln ansehen“ (#2740): je Erfolg ein eigener Auftritt in Bühnenfolge.
    items: sequence === "stack" ? tiers.map((tier) => planItem(tier)) : [],
    firstEver: Boolean(context.firstEver),
    categoryCompleted: context.categoryCompleted || null,
    // Die Gruppe, die das Paket vollständig macht - Sockel und Überschrift zeigen sie, nicht die höchste Stufe.
    groupCompleted: context.groupCompleted || null,
    points: tiers.reduce((sum, t) => sum + Number(t.points || 0), 0),
    levelUp,
    catchUp: Boolean(context.catchUp),
    heading: context.heading || null,
    sub: context.sub || null,
    // Geheime Erfolge haben keine Teilen-Karte: wer sie nicht gefunden hat, soll weder Namen noch Hinweis sehen.
    shareId: top && !(top.hidden || categoryOf(top) === "hidden") ? top.award_id || null : null,
    hidden: Boolean(top?.hidden || (top && categoryOf(top) === "hidden")),
    sound: { material, special: ["single", "stack", "recount"].includes(sequence) ? null : sequence },
    particles: particleBudget(sequence, material),
  };
}

// Partikelbudget je Ablauf: höchstens 160 am PC, 60 auf dem Handy (Ceremony.jsx halbiert bei schmalen Fenstern).
export function particleBudget(sequence, material) {
  const base = { single: 40, stack: 60, recount: 60, first: 80, group: 110, category: 120, diamond: 160, legendary: 160, levelup: 120 }[sequence] || 40;
  const bonus = material === "gold" ? 20 : material === "diamond" ? 30 : material === "legendary" ? 30 : 0;
  return Math.min(160, base + bonus);
}

/** Die Stufe, die für die abgeschlossene Gruppe steht - sonst die höchste. */
export function groupTier(plan) {
  return (plan?.groupCompleted && (plan.tiers || []).find((t) => t.group_code === plan.groupCompleted)) || plan?.top || null;
}

/**
 * Ein Erfolg in „Einzeln ansehen“ (#2740): sein eigener Auftritt (Legendär mit Bannern, Diamant mit Prisma, sonst der
 * Einschlag seines Materials), seine Dauer, sein Klang und seine Teilen-Karte.
 */
export function planItem(tier) {
  const material = materialOf(tier);
  const sequence = material === "legendary" ? "legendary" : material === "diamond" ? "diamond" : "single";
  const look = MATERIAL_LOOKS[material];
  const hidden = Boolean(tier?.hidden || categoryOf(tier) === "hidden");
  return {
    tier,
    code: tier?.code,
    sequence,
    material,
    entrance: entranceOf(material),
    accent: look?.rim || ROLE_COLORS.honor,
    duration: SEQUENCES[sequence].duration,
    sound: { material, special: sequence === "single" ? null : sequence },
    particles: particleBudget(sequence, material),
    shareId: hidden ? null : tier?.award_id || null,
  };
}

const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII"];

/** Material und Rang als Wort: „Gold V“, „Diamant VII“ - Legendär und Geheim ohne Zahl. */
export function materialLabel(tier, material = materialOf(tier)) {
  const look = MATERIAL_LOOKS[material] || MATERIAL_LOOKS.gold;
  const rank = rankOf(tier);
  const name = tier?.material_name || look.name;
  return material !== "legendary" && material !== "hidden" && rank >= 1 && rank <= 7 ? `${name} ${ROMAN[rank]}` : name;
}

/** Die kleine Zeile über dem Namen eines Erfolgs. */
export function itemEyebrow(tier, sequence, plan = {}) {
  const material = materialOf(tier);
  if (sequence === "first") return "Dein erster Erfolg";
  if (sequence === "group") return `${groupTier(plan)?.group_name || "Gruppe"} vollständig`;
  if (sequence === "category") return "Kategorie abgeschlossen";
  if (material === "legendary") return "Legendär";
  if (material === "hidden") return "Geheimnis gelüftet";
  return `Neue Stufe · ${materialLabel(tier, material)}`;
}

/** Texte der Sammel-Verleihung: Zeile darüber und Überschrift. */
export function stackTexts(plan) {
  const n = plan?.tiers?.length || 0;
  let eyebrow = "Neue Erfolge";
  if (plan?.catchUp) eyebrow = "Während du weg warst";
  else if (plan?.firstEver) eyebrow = "Deine ersten Erfolge";
  else if (plan?.categoryCompleted) eyebrow = "Kategorie abgeschlossen";
  else if (plan?.groupCompleted) eyebrow = `${groupTier(plan)?.group_name || "Gruppe"} vollständig`;
  return { eyebrow, heading: `${n} neue Erfolge` };
}

/** Der Zähler in „Einzeln ansehen“: „2 von 5“. */
export function counterText(index, total) {
  return `${index + 1} von ${total}`;
}

export function particleKind(material) {
  return { wood: "leaf", iron: "spark", bronze: "ember", silver: "glint", gold: "confetti", platinum: "crystal", diamond: "prism", legendary: "flame", hidden: "wisp" }[material] || "confetti";
}

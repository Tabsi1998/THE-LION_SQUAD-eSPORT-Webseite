// Erfolge II (E8, #618): welcher Ablauf für welches Paket. Reine Funktionen ohne DOM, damit die Auswahl
// testbar bleibt: Material und Kategorie der höchsten Stufe bestimmen Look und Bewegung, das Paket und
// sein Kontext den Sonderablauf. Negatives bekommt nie eine Zeremonie.

import { MATERIAL_LOOKS, materialForLevel } from "../materials";

import { ROLE_COLORS } from "@/lib/categoryColors";
// Kategorie → Bewegung, mit der das Abzeichen auf die Bühne kommt.
export const MOTIONS = {
  match: "impact",        // Einschlag von oben mit Bodenwelle
  tournament: "lift",     // Pokalhebung mit Konfetti
  fastlap: "driveby",     // Vorbeifahrt mit Bremsspur und Geschwindigkeitslinien
  season: "flip",         // Kalenderblätter, die sich umblättern
  team: "merge",          // Zusammenschieben aus zwei Hälften
  community: "bubbles",   // Sprechblasen, die sich zum Abzeichen sammeln
  creator: "live",        // „LIVE“-Schild, Scanlines
  profile: "card",        // Karte, die sich ausfüllt
  club: "banner",         // Löwenwappen mit Fahnenschwung
  special: "curtain",     // Vorhang und Scheinwerfer
  hidden: "smoke",        // Enthüllung aus Rauch
};
export const MOTION_KEYS = Object.freeze([...new Set(Object.values(MOTIONS))]);

export const SEQUENCES = Object.freeze({
  single: { duration: 7000, label: "Neues Achievement" },
  stack: { duration: 3000, perItem: 2500, label: "Sammel-Zeremonie" },
  first: { duration: 13000, label: "Dein erster Erfolg" },
  group: { duration: 11000, label: "Gruppe abgeschlossen" },
  category: { duration: 9500, label: "Kategorie abgeschlossen" },
  diamond: { duration: 12000, label: "Diamant" },
  legendary: { duration: 10000, label: "Legendär" },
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
  const motion = top ? (MOTIONS[categoryOf(top)] || "curtain") : "impact";

  let sequence = "single";
  if (levelUp && !tiers.length) sequence = "levelup";
  else if (context.recount) sequence = "recount";
  else if (context.firstEver) sequence = "first";
  else if (context.categoryCompleted) sequence = "category";
  else if (context.groupCompleted) sequence = "group";
  else if (material === "legendary") sequence = "legendary";
  else if (material === "diamond") sequence = "diamond";
  else if (tiers.length > 1) sequence = "stack";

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
    motion,
    category: top ? categoryOf(top) : "profile",
    accent: look?.rim || ROLE_COLORS.honor,
    duration,
    autoAdvanceMs: sequence === "stack" ? meta.perItem : 0,
    tiers,
    top,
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

export function particleKind(material) {
  return { wood: "leaf", iron: "spark", bronze: "ember", silver: "glint", gold: "confetti", platinum: "crystal", diamond: "prism", legendary: "flame", hidden: "wisp" }[material] || "confetti";
}

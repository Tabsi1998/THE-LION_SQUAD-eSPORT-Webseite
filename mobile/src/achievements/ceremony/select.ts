import { IMPACTS, LEGENDARY_IMPACT_MS, MATERIAL_LOOKS, STACK_MIN } from "../badgeArt.generated";
import { materialForLevel } from "../badgeArt";

// Erfolge II (E13, #623): welcher Ablauf für welches Paket - dieselben Regeln wie im Web
// (frontend/src/components/achievements/ceremony/select.js). Reine Funktionen, damit die Auswahl testbar
// bleibt. Seit „Erfolge neu, Stufe 4“ (#2742, wie Stufe 2 im Web #2740): wie die Medaille auf die Bühne kommt, hängt am
// Material, nicht mehr an der Kategorie - Holz bis Diamant schlagen ein (IMPACTS aus dem Web), Legendär rollt Banner ab,
// Geheim kommt aus dem Rauch. Ab zwei Erfolgen immer erst die Sammel-Verleihung mit „Einzeln ansehen“. Negatives bekommt
// nie eine Zeremonie.

export { IMPACTS, STACK_MIN };

/** Wann Geheim aus dem Rauch aufsetzt - danach kommt der Text (HIDDEN_IMPACT_MS im Web). */
export const HIDDEN_IMPACT_MS = 1150;

export type CeremonyTier = {
  code?: string;
  name?: string;
  description?: string;
  /** „Wofür“ (#2740): warum es diese Stufe gab - vom Server; fehlt sie, entfällt die Zeile still. */
  reason_text?: string | null;
  material_name?: string | null;
  earned_at?: string | null;
  /** Neutrale Kennung der Gruppe für Szenen und Wappen (Teil B). */
  scene_id?: string | null;
  band_year?: string | number | null;
  material?: string | null;
  rank?: number | null;
  level?: number | null;
  points?: number | null;
  category?: string | null;
  group_category?: string | null;
  group_name?: string;
  group_code?: string | null;
  art?: string | null;
  icon?: string | null;
  group_art?: string | null;
  group_icon?: string | null;
  is_negative?: boolean;
  hidden?: boolean;
  award_id?: string | null;
};

export type LevelUp = { level: number; previous?: number; title?: string; titleChanged?: boolean; prestige?: number; prestigeGained?: boolean };

/**
 * Texte für den Level-Teil einer Zeremonie (wie im Web): ein Aufstieg („Level 12 erreicht“, darunter der Titel) oder
 * ein Prestige („Prestige“, n. Stern, Neustart bei Level 1). `heading`/`sub` gelten für eine reine Level-Zeremonie,
 * `phaseSub`/`phaseHeading` für die Level-Phase nach den Abzeichen.
 */
export function levelTexts(levelUp?: LevelUp | null) {
  const level = Number(levelUp?.level || 1);
  const stars = Number(levelUp?.prestige || 0);
  if (levelUp?.prestigeGained && stars > 0) {
    const line = `${stars}. Stern · Neustart bei Level 1`;
    return { heading: "Prestige", sub: line, phaseSub: line, phaseHeading: "Prestige" };
  }
  return { heading: `Level ${level} erreicht`, sub: "Level-Aufstieg", phaseSub: `Level ${level} erreicht`, phaseHeading: levelUp?.title || "Aufstieg" };
}

/**
 * Ein Aufstieg: mehr Prestige-Sterne, oder gleich viele Sterne und ein höheres Level. Wer ein Prestige zurücknimmt,
 * hat einen Stern weniger und wieder Level 60 - das ist nichts zum Feiern.
 */
export function isLevelGain(prev?: { level?: number; prestige?: number } | null, next?: { level?: number; prestige?: number } | null): boolean {
  const prevStars = Number(prev?.prestige || 0);
  const nextStars = Number(next?.prestige || 0);
  if (nextStars !== prevStars) return nextStars > prevStars;
  return Number(next?.level || 0) > Number(prev?.level || 0);
}

export type LevelState = { level: number; title: string; prestige: number };

/**
 * Das Paket für die Zeremonie, wenn seit dem zuletzt gesehenen Stand (`prev`) ein Aufstieg dazukam - sonst null. Ohne
 * gemerkten Stand (erster Start) wird nichts gefeiert. Weil der neue Stand gleich danach gemerkt wird, feiert die App
 * jeden Aufstieg genau einmal - auch den Aufstiegs-Moment des Löwen-Rangs (#1456), der an diesem Paket hängt.
 */
export function levelUpFrom(prev: Partial<LevelState> | null | undefined, next: LevelState): LevelUp | null {
  if (!prev || !Number(prev.level) || !isLevelGain(prev, next)) return null;
  return {
    level: next.level,
    previous: Number(prev.level),
    title: next.title,
    titleChanged: Boolean(next.title) && next.title !== String(prev.title || "") && next.prestige <= Number(prev.prestige || 0),
    prestige: next.prestige,
    prestigeGained: next.prestige > Number(prev.prestige || 0),
  };
}
export type CeremonyContext = { firstEver?: boolean; groupCompleted?: string | null; categoryCompleted?: string | null; catchUp?: boolean; heading?: string | null; sub?: string | null };
export type CeremonyPackage = { id?: string; tiers?: CeremonyTier[]; context?: CeremonyContext; levelUp?: LevelUp | null };

/** Der Auftritt eines Materials: „impact“ (Holz bis Diamant), „banners“ (Legendär) oder „reveal“ (Geheim). */
export function entranceOf(material: string): "impact" | "banners" | "reveal" {
  if (material === "legendary") return "banners";
  if (material === "hidden") return "reveal";
  return "impact";
}

/** Ab wann aufgesetzt ist (ms) - ab da Teilchen, Wellen, Stoß und der Text. */
export function impactAt(material: string): number {
  if (material === "legendary") return LEGENDARY_IMPACT_MS;
  if (material === "hidden") return HIDDEN_IMPACT_MS;
  const impact = IMPACTS[material] || IMPACTS.wood;
  return Math.round(impact.drop * 0.6);
}

export const SEQUENCES = Object.freeze({
  single: { duration: 7000, perItem: 0, label: "Neues Achievement" },
  stack: { duration: 3000, perItem: 2500, label: "Sammel-Verleihung" },
  first: { duration: 13000, perItem: 0, label: "Dein erster Erfolg" },
  group: { duration: 11000, perItem: 0, label: "Gruppe abgeschlossen" },
  category: { duration: 9500, perItem: 0, label: "Kategorie abgeschlossen" },
  diamond: { duration: 12000, perItem: 0, label: "Diamant" },
  // Legendär (#2740): Banner rollen ab, die Medaille schlägt ein - kürzer als die 10 s davor.
  legendary: { duration: 7000, perItem: 0, label: "Legendär" },
  levelup: { duration: 9000, perItem: 0, label: "Level-Aufstieg" },
});
export type Sequence = keyof typeof SEQUENCES;
export const SEQUENCE_KEYS = Object.freeze(Object.keys(SEQUENCES) as Sequence[]);

const LEGACY_CATEGORY: Record<string, string> = { content: "creator", progression: "profile" };

export function categoryOf(tier?: CeremonyTier | null): string {
  const raw = tier?.category || tier?.group_category || "special";
  return LEGACY_CATEGORY[raw] || raw;
}

export function materialOf(tier?: CeremonyTier | null): string {
  if (tier?.material && MATERIAL_LOOKS[tier.material]) return tier.material;
  return materialForLevel(tier?.level, { negative: Boolean(tier?.is_negative) });
}

export function rankOf(tier?: CeremonyTier | null): number {
  const rank = Number(tier?.rank || 0);
  if (rank > 0) return rank;
  return MATERIAL_LOOKS[materialOf(tier)]?.rank || 1;
}

/** Höchste Stufe zuerst: Rang, dann Punkte, dann Name - die steht vorne auf der Bühne. */
export function sortByRank<T extends CeremonyTier>(tiers: T[]): T[] {
  return [...tiers].sort((a, b) => rankOf(b) - rankOf(a) || Number(b.points || 0) - Number(a.points || 0) || String(a.name || "").localeCompare(String(b.name || ""), "de"));
}

function isNegative(tier: CeremonyTier): boolean {
  return Boolean(tier?.is_negative || categoryOf(tier) === "negative");
}

type GroupLike = { code: string; category?: string | null; is_negative?: boolean; tiers?: Array<{ code: string; earned?: boolean; manual_only?: boolean; condition_status?: string | null }> };

/**
 * Das Paket beschreiben: aus dem frischen Katalog (/achievements/me) und den neuen Stufen ergibt sich,
 * ob es der erste Erfolg überhaupt ist, ob eine Gruppe oder eine Kategorie damit vollständig wurde.
 */
export function describePackage(groups: GroupLike[] = [], fresh: Array<{ code?: string }> = []): Required<Pick<CeremonyContext, "firstEver" | "groupCompleted" | "categoryCompleted">> {
  const freshCodes = new Set(fresh.map((t) => t.code));
  let earnedTotal = 0;
  let groupCompleted: string | null = null;
  let categoryCompleted: string | null = null;
  const byCategory: Record<string, { groups: number; complete: number; touched: boolean }> = {};
  for (const group of groups) {
    if (group.is_negative) continue;
    const tiers = group.tiers || [];
    const earned = tiers.filter((t) => t.earned);
    earnedTotal += earned.length;
    const touched = tiers.some((t) => freshCodes.has(t.code));
    const measurable = tiers.filter((t) => !t.manual_only && t.condition_status !== "planned");
    const complete = measurable.length > 0 && measurable.every((t) => t.earned);
    const cat = categoryOf({ category: group.category });
    const row = (byCategory[cat] ||= { groups: 0, complete: 0, touched: false });
    row.groups += 1;
    if (complete) row.complete += 1;
    if (touched) row.touched = true;
    if (touched && complete && tiers.length >= 3 && !groupCompleted) groupCompleted = group.code;
  }
  for (const [cat, row] of Object.entries(byCategory)) {
    if (row.touched && row.groups > 0 && row.complete === row.groups && row.groups >= 3) {
      categoryCompleted = cat;
      break;
    }
  }
  return { firstEver: earnedTotal > 0 && earnedTotal === fresh.length, groupCompleted, categoryCompleted };
}

/** Ein Erfolg in „Einzeln ansehen“: sein eigener Auftritt, seine Dauer, sein Klang und seine Teilen-Karte. */
export type CeremonyItem = {
  tier: CeremonyTier;
  code?: string;
  sequence: Sequence;
  material: string;
  entrance: "impact" | "banners" | "reveal";
  accent: string;
  duration: number;
  sound: { material: string; special: Sequence | null };
  particles: number;
  shareId: string | null;
};

export type CeremonyPlan = {
  id: string;
  sequence: Sequence;
  label: string;
  material: string;
  entrance: "impact" | "banners" | "reveal";
  category: string;
  accent: string;
  duration: number;
  tiers: CeremonyTier[];
  top: CeremonyTier | null;
  /** „Einzeln ansehen“ (#2740): je Erfolg ein eigener Auftritt in Bühnenfolge - nur bei der Sammel-Verleihung. */
  items: CeremonyItem[];
  firstEver: boolean;
  categoryCompleted: string | null;
  /** Die Gruppe, die dieses Paket vollständig macht - Sockel und Überschrift zeigen sie, nicht die höchste Stufe. */
  groupCompleted: string | null;
  points: number;
  levelUp: LevelUp | null;
  catchUp: boolean;
  heading: string | null;
  sub: string | null;
  shareId: string | null;
  hidden: boolean;
  sound: { material: string; special: Sequence | null };
  particles: number;
};

function isHiddenTier(tier?: CeremonyTier | null): boolean {
  return Boolean(tier?.hidden || (tier && categoryOf(tier) === "hidden"));
}

/** Ein Erfolg in „Einzeln ansehen“ (planItem im Web). */
export function planItem(tier: CeremonyTier): CeremonyItem {
  const material = materialOf(tier);
  const sequence: Sequence = material === "legendary" ? "legendary" : material === "diamond" ? "diamond" : "single";
  return {
    tier,
    code: tier?.code,
    sequence,
    material,
    entrance: entranceOf(material),
    accent: MATERIAL_LOOKS[material]?.rim || "#FFD700",
    duration: SEQUENCES[sequence].duration,
    sound: { material, special: sequence === "single" ? null : sequence },
    particles: particleBudget(sequence, material),
    // Geheime Erfolge haben keine Teilen-Karte: wer sie nicht gefunden hat, soll weder Namen noch Hinweis sehen.
    shareId: isHiddenTier(tier) ? null : tier?.award_id || null,
  };
}

/**
 * Der Plan für ein Paket: Sonderablauf, Material, Auftritt, Dauer, Klang und die Stufen in Bühnenfolge.
 * Gibt null zurück, wenn es nichts zu feiern gibt (leer oder nur Negatives).
 */
export function planCeremony(pkg?: CeremonyPackage | null, now: () => number = Date.now): CeremonyPlan | null {
  const levelUp = pkg?.levelUp || null;
  const tiers = sortByRank((pkg?.tiers || []).filter((t) => !isNegative(t)));
  if (!tiers.length && !levelUp) return null;
  const context = pkg?.context || {};
  const top = tiers[0] || null;
  const material = top ? materialOf(top) : "gold";

  let sequence: Sequence = "single";
  if (levelUp && !tiers.length) sequence = "levelup";
  // Ab zwei Erfolgen immer die Sammel-Verleihung (#2740) - erster Erfolg, Gruppe und Kategorie stehen dort in der Zeile darüber.
  else if (tiers.length >= STACK_MIN) sequence = "stack";
  else if (context.firstEver) sequence = "first";
  else if (context.categoryCompleted) sequence = "category";
  else if (context.groupCompleted) sequence = "group";
  else if (material === "legendary") sequence = "legendary";
  else if (material === "diamond") sequence = "diamond";

  const meta = SEQUENCES[sequence];
  const duration = sequence === "stack" ? meta.duration + meta.perItem * tiers.length : meta.duration;
  return {
    id: pkg?.id || `${sequence}-${top?.code || "level"}-${now()}`,
    sequence,
    label: meta.label,
    material,
    entrance: entranceOf(material),
    category: top ? categoryOf(top) : "profile",
    accent: MATERIAL_LOOKS[material]?.rim || "#FFD700",
    duration,
    tiers,
    top,
    items: sequence === "stack" ? tiers.map((tier) => planItem(tier)) : [],
    firstEver: Boolean(context.firstEver),
    categoryCompleted: context.categoryCompleted || null,
    groupCompleted: context.groupCompleted || null,
    points: tiers.reduce((sum, t) => sum + Number(t.points || 0), 0),
    levelUp,
    catchUp: Boolean(context.catchUp),
    heading: context.heading || null,
    sub: context.sub || null,
    shareId: top && !isHiddenTier(top) ? top.award_id || null : null,
    hidden: isHiddenTier(top),
    sound: { material, special: sequence === "single" || sequence === "stack" ? null : sequence },
    particles: particleBudget(sequence, material),
  };
}

/** Die Stufe als Wort - seit #2768 nur das Material („Gold“, nicht „Gold V“), wie stageLabel im Web. */
export function materialLabel(tier?: CeremonyTier | null, material = materialOf(tier)): string {
  return tier?.material_name || (MATERIAL_LOOKS[material] || MATERIAL_LOOKS.gold).name;
}

/** Die kleine Zeile über dem Namen eines Erfolgs (itemEyebrow im Web). */
export function itemEyebrow(tier: CeremonyTier | null | undefined, sequence: Sequence, plan: Pick<CeremonyPlan, "tiers" | "top" | "groupCompleted">): string {
  const material = materialOf(tier);
  if (sequence === "first") return "Dein erster Erfolg";
  if (sequence === "group") return `${groupTier(plan)?.group_name || "Gruppe"} vollständig`;
  if (sequence === "category") return "Kategorie abgeschlossen";
  if (material === "legendary") return "Legendär";
  if (material === "hidden") return "Geheimnis gelüftet";
  return `Neue Stufe · ${materialLabel(tier, material)}`;
}

/** Texte der Sammel-Verleihung: Zeile darüber und Überschrift. */
export function stackTexts(plan: Pick<CeremonyPlan, "tiers" | "top" | "groupCompleted" | "catchUp" | "firstEver" | "categoryCompleted">): { eyebrow: string; heading: string } {
  const n = plan?.tiers?.length || 0;
  let eyebrow = "Neue Erfolge";
  if (plan?.catchUp) eyebrow = "Während du weg warst";
  else if (plan?.firstEver) eyebrow = "Deine ersten Erfolge";
  else if (plan?.categoryCompleted) eyebrow = "Kategorie abgeschlossen";
  else if (plan?.groupCompleted) eyebrow = `${groupTier(plan)?.group_name || "Gruppe"} vollständig`;
  return { eyebrow, heading: `${n} neue Erfolge` };
}

/** Der Zähler in „Einzeln ansehen“: „2 von 5“. */
export function counterText(index: number, total: number): string {
  return `${index + 1} von ${total}`;
}

/** Partikel je Ablauf - wie im Web, am Handy höchstens 60 (Abnahme E13: ohne Bildeinbrüche). */
export const PHONE_PARTICLE_CAP = 60;

export function particleBudget(sequence: string, material: string): number {
  const base = ({ single: 40, stack: 60, first: 80, group: 110, category: 120, diamond: 160, legendary: 160, levelup: 120 } as Record<string, number>)[sequence] || 40;
  const bonus = material === "gold" ? 20 : material === "diamond" ? 30 : material === "legendary" ? 30 : 0;
  return Math.min(PHONE_PARTICLE_CAP, Math.round(Math.min(160, base + bonus) * 0.375));
}

/** Die Stufe, die für die abgeschlossene Gruppe steht - sonst die höchste. */
export function groupTier(plan: Pick<CeremonyPlan, "tiers" | "top" | "groupCompleted">): CeremonyTier | null {
  return (plan.groupCompleted && plan.tiers.find((t) => t.group_code === plan.groupCompleted)) || plan.top;
}

export function particleKind(material: string): string {
  return ({ wood: "leaf", iron: "spark", bronze: "ember", silver: "glint", gold: "confetti", platinum: "crystal", diamond: "prism", legendary: "flame", hidden: "wisp" } as Record<string, string>)[material] || "confetti";
}

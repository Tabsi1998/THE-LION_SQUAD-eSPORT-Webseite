import type { AchievementGroup, AchievementTier } from "../../lib/achievements";
import { dayNoon, viennaDate, viennaDay } from "../../lib/vienna";
import { MATERIAL_LOOKS, MEDAL_TONES } from "../badgeArt.generated";
import { lookFor } from "../badgeArt";

// Erfolge neu, Stufe 4 (#2742): der Pfad einer Gruppe wie im Web (AchievementGroups.jsx, Stufe 1 #2739) - reine
// Rechnungen ohne Ansicht: welche Stufe erreicht ist, welche als Nächstes kommt, wie weit die Linie gefüllt ist und
// wie ein Tag mit Jahr geschrieben wird.

const WEEKDAYS = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];

/** Der Tag einer Vergabe mit Jahr: „Sa 31. Oktober 2026“ (Monat österreichisch, „Jänner“) - wie fullDay im Web. */
export function fullDay(value?: string | null): string {
  if (!value) return "";
  const day = viennaDay(value);
  if (!day) return "";
  const noon = dayNoon(day);
  const [year, , date] = day.split("-").map(Number);
  return `${WEEKDAYS[noon.getUTCDay()]} ${date}. ${viennaDate(noon, { month: "long" })} ${year}`;
}

/** Das Material einer Stufe - Altdaten ohne `material` leiten es aus dem Level ab (tierMaterial im Web). */
export function tierMaterial(tier?: AchievementTier | null, group?: Pick<AchievementGroup, "is_negative"> | null): string {
  return lookFor(tier?.material, tier?.level, { negative: Boolean(group?.is_negative) }).key;
}

/** Die Farbe einer Stufe auf der Linie und im Detail (tierTone im Web). */
export function tierTone(tier?: AchievementTier | null, group?: Pick<AchievementGroup, "is_negative"> | null): string {
  const key = tierMaterial(tier, group);
  return MEDAL_TONES[key]?.base || MATERIAL_LOOKS[key]?.rim || "#23AAE1";
}

export const measurable = (tier?: AchievementTier | null) => Number(tier?.target || 0) > 0 && !tier?.manual_only && tier?.condition_status !== "planned";
export const missing = (tier?: AchievementTier | null) => Math.max(0, Number(tier?.target || 0) - Number(tier?.current || 0));
export const number = (value: unknown) => Number(value || 0).toLocaleString("de-DE");

/** Ab wo der Weg zur nächsten Stufe zählt: ab der Schwelle der letzten erreichten Stufe, sonst ab null (stepStart im Web). */
export function stepStart(previous: AchievementTier | null | undefined, next: AchievementTier | null | undefined): number {
  const target = Number(next?.target || 0);
  const current = Number(next?.current || 0);
  const before = Number(previous?.target || 0);
  return previous && before < target && current >= before ? before : 0;
}

/** Wie weit der Weg zur nächsten Stufe ist (0–1). */
export function stepFraction(previous: AchievementTier | null | undefined, next: AchievementTier | null | undefined): number {
  if (!next || !measurable(next)) return 0;
  const target = Number(next.target);
  const from = stepStart(previous, next);
  return Math.max(0, Math.min(1, (Number(next.current || 0) - from) / (target - from)));
}

export type PathState = { last: number; nextIndex: number; next: AchievementTier | null; frac: number; fill: number; selected: number };

/** Stand des Pfads: erreichte Stufen, die nächste offene, Füllung der Linie (0–1) und die vorgewählte Stufe. */
export function pathState(tiers: AchievementTier[]): PathState {
  const n = tiers.length;
  let last = -1;
  tiers.forEach((tier, index) => { if (tier.earned) last = index; });
  const nextIndex = tiers.findIndex((tier, index) => !tier.earned && index > last);
  const next = nextIndex >= 0 ? tiers[nextIndex] : null;
  const frac = next && nextIndex === last + 1 ? stepFraction(tiers[last], next) : 0;
  const fill = last < 0 || n < 2 ? 0 : Math.min(1, (last + frac) / (n - 1));
  return { last, nextIndex, next, frac, fill, selected: last >= 0 ? last : Math.max(0, nextIndex) };
}

/**
 * „Alle N Stufen geschafft“ stimmt nur, wenn wirklich alle Stufen der Gruppe da sind: nicht bei geheimen Gruppen (der
 * Server schickt dort nur Erhaltenes) und nicht, solange ein Filter Stufen ausblendet.
 */
export function showsAllDone(group: Pick<AchievementGroup, "hidden" | "all_tiers" | "tiers">, tiers: AchievementTier[]): boolean {
  if (group?.hidden) return false;
  if (group?.all_tiers && group.all_tiers.length !== tiers.length) return false;
  return tiers.length > 0 && tiers.every((tier) => tier.earned);
}

/** Das Neueste oben: die erreichten Stufen für den Verlauf. */
export function pathHistory(tiers: AchievementTier[]): AchievementTier[] {
  return tiers.filter((tier) => tier.earned).sort((a, b) => String(b.earned_at || "").localeCompare(String(a.earned_at || "")));
}

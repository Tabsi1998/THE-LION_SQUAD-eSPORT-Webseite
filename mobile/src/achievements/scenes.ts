import type { ComponentType } from "react";
import type { MedalMotionLevel } from "./Medal";

// Erfolge neu, Stufe 4 (#2742): die Stelle, an der Teil B eigene Szenen einhängt - wie scenes/registry.js im Web. Ein
// gefundener geheimer Erfolg zeigt seine Szene, ein legendärer sein Wappen, eine Negativ-Plakette ihre Szene; alles über
// die neutrale Kennung der Gruppe (`scene_id`). Ohne Eintrag zeichnet Badge.tsx das bisherige Abzeichen.
// Teil A meldet hier noch nichts an.

export type SceneKind = "secret" | "legendary" | "negative";

export type BadgeSceneProps = {
  /** Eindeutiger Präfix für Verläufe und Ausschnitte im <Svg>. */
  uid: string;
  sceneId: string;
  size: number;
  motion: MedalMotionLevel;
  /** Jahr der Saison für das Band (`band_year`) und Jahr der Vergabe - wie im Web. */
  year?: string | number | null;
  awardYear?: string | null;
};

/** Das Jahr einer Vergabe nach Wiener Uhr (viennaYear im Web). */
export function viennaYear(value?: string | null): string | undefined {
  if (!value) return undefined;
  const when = new Date(value);
  if (Number.isNaN(when.getTime())) return undefined;
  return new Intl.DateTimeFormat("de-AT", { timeZone: "Europe/Vienna", year: "numeric" }).format(when);
}

export type SceneAward = { scene_id?: string | null; band_year?: string | number | null; earned_at?: string | null; is_negative?: boolean; negative?: boolean };

/**
 * Was eine Medaille für Szene bzw. Wappen braucht (sceneProps im Web, scenes/band.js): die neutrale Kennung, das Jahr der
 * Saison für das Band, das Jahr der Vergabe und ob es eine Negativ- bzw. Fun-Plakette ist. Für jede Stelle, an der eine
 * Medaille eine Vergabe zeigt: <Badge {...sceneProps(award)} />.
 */
export function sceneProps(award?: SceneAward | null): { scene: string | null; year: string | number | null; awardYear: string | null; negative: boolean } {
  return {
    scene: award?.scene_id || null,
    year: award?.band_year ?? null,
    awardYear: viennaYear(award?.earned_at) || null,
    negative: Boolean(award?.is_negative || award?.negative),
  };
}

const registry = new Map<string, ComponentType<BadgeSceneProps>>();
const keyOf = (kind: SceneKind, sceneId: string) => `${kind}:${sceneId}`;

/** Eine Szene für (Art, scene_id) anmelden; gibt eine Funktion zum Abmelden zurück. */
export function registerBadgeScene(kind: SceneKind, sceneId: string, scene: ComponentType<BadgeSceneProps>): () => void {
  const key = keyOf(kind, String(sceneId || "").trim());
  registry.set(key, scene);
  return () => {
    if (registry.get(key) === scene) registry.delete(key);
  };
}

/** Die angemeldete Szene - oder null, dann bleibt das bisherige Abzeichen. */
export function badgeSceneFor(kind: SceneKind | null, sceneId?: string | null): ComponentType<BadgeSceneProps> | null {
  if (!kind || !sceneId) return null;
  return registry.get(keyOf(kind, String(sceneId).trim())) || null;
}

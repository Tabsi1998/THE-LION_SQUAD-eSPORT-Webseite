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
};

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

import * as Haptics from "expo-haptics";
import { vibrateImpact, vibrateNotify } from "../lib/vibration";
import { CHOREOGRAPHY, LEGENDARY_TAP } from "./badgeArt.generated";
import { type StageAward, stageMaterial } from "./badgeArt";
import { particleKind } from "./ceremony/select";

// Erfolge neu, Stufe 4 (#2742): Antippen einer erreichten Medaille - wie tap.js im Web (#2768). Überall in der App
// (Profil, Erfolge-Pfad, Angeheftet, Erfolg der Woche) spielt dieselbe Animation je Material (CHOREOGRAPHY aus dem Web):
// die Medaille bewegt sich, Teilchen fliegen in einer Ebene über allem (MedalBurstLayer), dazu ein Stoß wie sonst in der
// App. Legendär fliegt doppelt so weit. Bei „Bewegung reduzieren“ leuchtet die Medaille nur kurz auf.
//
// Einhängepunkt für eigene Klick-Szenen (Teil B): registerTapScene(schlüssel, szene) - je Gruppe (Text oder { group })
// oder je Material ({ material }). Gefragt wird Gruppe → Material → Standard; gibt die Szene etwas zurück, hat sie
// übernommen (gern mit `lifetime` in ms), sonst ist die nächste dran.

export type TapAward = StageAward & {
  name?: string | null;
  earned?: boolean;
  locked?: boolean;
  found?: boolean;
  group_code?: string | null;
  code?: string | null;
};

export type TapContext = { material: string; origin: { x: number; y: number; size: number } | null };
export type TapScene = (award: TapAward, context: TapContext) => { lifetime?: number } | null | undefined | false;

/** So lange gilt eine Szene als laufend, wenn sie selbst keine Dauer nennt. */
export const SCENE_GUARD_MS = 1500;
/** Wie ruhig das Antippen sprüht (calm in medalBurst.js). */
export const TAP_CALM = 0.55;
/** Am Handy höchstens so viele Teilchen je Antippen. */
export const TAP_PARTICLE_CAP = 48;
const SLOW = 420;

const scenes = { group: new Map<string, TapScene>(), material: new Map<string, TapScene>() };

function sceneKey(key: string | { group?: string; material?: string }): { kind: "group" | "material"; name: string } {
  if (typeof key === "string") return { kind: "group", name: key.trim() };
  if (key?.group) return { kind: "group", name: String(key.group).trim() };
  if (key?.material) return { kind: "material", name: String(key.material).trim() };
  return { kind: "group", name: "" };
}

/** Eine eigene Klick-Szene anmelden; gibt eine Funktion zum Abmelden zurück. */
export function registerTapScene(key: string | { group?: string; material?: string }, scene: TapScene): () => void {
  const { kind, name } = sceneKey(key);
  if (!name || typeof scene !== "function") throw new TypeError("registerTapScene braucht eine Gruppe oder ein Material und eine Funktion.");
  scenes[kind].set(name, scene);
  return () => {
    if (scenes[kind].get(name) === scene) scenes[kind].delete(name);
  };
}

/** Die Szene, die für diese Vergabe übernimmt (Gruppe vor Material) - oder null. */
export function tapSceneFor(award: TapAward, material = tapMaterial(award)): TapScene[] {
  const group = award?.group_code ? scenes.group.get(String(award.group_code)) : undefined;
  return [group, scenes.material.get(material)].filter(Boolean) as TapScene[];
}

/**
 * Stufe und Gruppe aus dem Erfolge-Pfad als Vergabe (tapAward im Web): Gruppen-Code für die Szene, Sonderauszeichnung und
 * Negativ für das Material alter Stufen.
 */
export function tapAward<T extends TapAward>(tier: T, group?: { code?: string; is_negative?: boolean; is_special?: boolean; category?: string } | null): TapAward {
  return {
    ...tier,
    group_code: tier?.group_code || group?.code || null,
    special: Boolean(group?.is_special || group?.category === "special"),
    negative: Boolean(group?.is_negative),
  };
}

export const tapMaterial = (award?: TapAward | null): string => stageMaterial(award);

/** Darf diese Medaille feiern? Nur erreichte Stufen - offene Stufen und ungefundene Geheime bleiben still. */
export function canPlayTap(award?: TapAward | null): boolean {
  if (!award) return false;
  if (award.earned === false || award.locked === true) return false;
  if (award.found === false) return false;
  return true;
}

/** „<Name> feiern“ - bei Negativ- und Fun-Plaketten „<Name> antippen“, denn ein Missgeschick feiert man nicht. */
export function tapLabel(award?: TapAward | null, name = award?.name || "Medaille"): string {
  return award?.negative || award?.is_negative ? `${name} antippen` : `${name} feiern`;
}

/** Der Stoß zum Antippen - einer je Antippen, im selben Moment wie die Bewegung: Holz bis Bronze leicht, Silber und Gold mittel, Platin und Diamant schwer, Legendär als Erfolg. */
export function tapHaptic(material: string): "light" | "medium" | "heavy" | "success" {
  if (material === "legendary") return "success";
  if (material === "platinum" || material === "diamond") return "heavy";
  if (material === "silver" || material === "gold" || material === "hidden") return "medium";
  return "light";
}

export function playTapHaptic(material: string): void {
  const kind = tapHaptic(material);
  if (kind === "success") vibrateNotify(Haptics.NotificationFeedbackType.Success);
  else vibrateImpact(kind === "heavy" ? Haptics.ImpactFeedbackStyle.Heavy : kind === "medium" ? Haptics.ImpactFeedbackStyle.Medium : Haptics.ImpactFeedbackStyle.Light);
}

export type TapPlan = { material: string; move: string; length: number; kind: string; count: number; reach: number; lifetime: number };

/**
 * Was das Antippen einer Medaille spielt (wie playMedalBurst im Web): Bewegung, Art und Zahl der Teilchen, Reichweite
 * und wie lange die Ebene lebt. Legendär: doppelt so weit, 1,6-mal so viele (LEGENDARY_TAP aus dem Web).
 */
export function tapPlan(material: string): TapPlan {
  const choreo = CHOREOGRAPHY[material] || CHOREOGRAPHY.wood;
  const legendary = material === "legendary";
  const more = legendary ? LEGENDARY_TAP.more : 1;
  const reach = legendary ? LEGENDARY_TAP.reach : 1;
  const count = choreo.parts.reduce((sum, [, total]) => sum + Math.max(4, Math.round(total * TAP_CALM * more)), 0);
  return {
    material,
    move: choreo.move,
    length: choreo.length * SLOW,
    kind: particleKind(material),
    count: Math.min(TAP_PARTICLE_CAP, count),
    reach,
    // Die Ebene lebt so lange wie die Bewegung oder das längste Teilchen (1,4 s), plus ein Atemzug.
    lifetime: Math.round(Math.max(choreo.length * 1000, 1400) + SLOW),
  };
}

/** Eine Szene fragen - eine kaputte Szene darf das Antippen nicht verschlucken, dann eben der Standard. */
export function tryTapScenes(award: TapAward, context: TapContext): number | null {
  for (const scene of tapSceneFor(award, context.material)) {
    try {
      const played = scene(award, context);
      if (played) return Number(played.lifetime) || SCENE_GUARD_MS;
    } catch (error) {
      console.error("Erfolge: Klick-Szene fehlgeschlagen, Standard läuft.", error);
    }
  }
  return null;
}

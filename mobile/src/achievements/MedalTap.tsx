import React, { useCallback, useRef } from "react";
import { Pressable, type StyleProp, StyleSheet, View, type ViewStyle } from "react-native";
import Animated, { Easing, type SharedValue, useAnimatedStyle, useSharedValue, withSequence, withTiming } from "react-native-reanimated";
import { MICRO } from "../lib/motion";
import { burstStore } from "./MedalBurstLayer";
import { useMedalReducedMotion } from "./medalMotion";
import { PlaqueTapContext } from "./plaqueTap";
import { PLAQUE_SHAKES, type PlaqueShake } from "./sceneArt.generated";
import { shakeAt } from "./sceneMotion";
import { hasPlaque, plaqueShake, plaqueTapEnd } from "./SceneArt";
import { sceneBurstOf, scenePlan } from "./sceneBurst";
import { type TapAward, canPlayTap, playTapHaptic, tapLabel, tapMaterial, tapPlan, tryTapScenes } from "./tap";

// Erfolge neu, Stufe 4 (#2742): Antipp-Fläche um eine Medaille, wie MedalTap im Web (#2768). Wer eine erreichte Medaille
// antippt, sieht sie sich je Material bewegen (fallen, scheppern, heben, steigen, drehen - MOVES aus medalBurst.js),
// Teilchen fliegen in der Ebene über allem (MedalBurstLayer), dazu ein Stoß. Alles auf dem UI-Thread, nur transform.
// „Bewegung reduzieren“: nur ein kurzes Aufleuchten (Deckkraft), keine Teilchen. Doppeltippen startet keine zweite
// Animation, solange die erste läuft. Offene Stufen bleiben still.
// Teil B3: eine Blechplakette (Negativ und Fun) wackelt als Ganzes auf ihre Art (PLAQUE_SHAKES), und die Teile ihrer Szene
// spielen ihren Moment (plaqueTap.ts) - wie im Web, ohne die Bewegung des Materials. Teil B3b: Geheim, Legendär und
// Plaketten mit eigener Szene heben sich und lassen ihre eigenen Bilder und Teilchen fliegen (sceneBurst.tsx).

const EASE = Easing.bezier(0.23, 1, 0.32, 1);
// Das Wackeln der Plakette läuft im Web mit MOTION.ease über die ganze Dauer (Web Animations), die Stationen dazwischen gerade.
const SHAKE_EASE = Easing.bezier(0.2, 0.7, 0.2, 1);

/**
 * Die eigene Szene, die beim Antippen dieser Vergabe herausfliegt (Teil B3b, tapScene im Web): Geheim und Legendär nur auf
 * ihrem eigenen Material, eine Plakette bei jedem Material. Sonst null - dann spielt die Animation des Materials.
 */
export function tapSceneOf(award: TapAward | null | undefined, material: string): string | null {
  const sceneId = (award as { scene_id?: string | null } | null | undefined)?.scene_id;
  const burst = sceneBurstOf(sceneId);
  if (!burst) return null;
  if (burst.kind === "negative") return plaqueOf(award);
  const own = material === "hidden" ? "secret" : material === "legendary" ? "legendary" : null;
  return burst.kind === own ? String(sceneId) : null;
}

/** Die Plakette, die diese Vergabe zeigt - nur Negativ und Fun mit eigener Szene. */
export function plaqueOf(award?: TapAward | null): string | null {
  const sceneId = (award as { scene_id?: string | null } | null | undefined)?.scene_id;
  if (!(award?.negative || award?.is_negative) || !hasPlaque(sceneId)) return null;
  return String(sceneId);
}
/** So lange wartet das Antippen höchstens auf die Lage der Medaille im Fenster. */
export const MEASURE_WAIT_MS = 120;

type Frame = { at: number; y?: number; s?: number; r?: number; ry?: number };

// Die Bewegungen je Material wie MOVES in medalBurst.js (Versatz in px, Maßstab, Drehung, Drehung um die Hochachse).
export const MOVES: Record<string, Frame[]> = {
  drop: [{ at: 0, y: -22, s: 0.9 }, { at: 0.45, y: 0, s: 1.05 }, { at: 0.7, y: -5, s: 1 }, { at: 1, y: 0, s: 1 }],
  clang: [{ at: 0, s: 1.12, r: 0 }, { at: 0.2, s: 1.1, r: -9 }, { at: 0.4, s: 1.08, r: 7 }, { at: 0.6, s: 1.04, r: -4 }, { at: 0.8, s: 1.02, r: 2 }, { at: 1, s: 1, r: 0 }],
  lift: [{ at: 0, y: 0, s: 1 }, { at: 0.35, y: -12, s: 1.12 }, { at: 1, y: 0, s: 1 }],
  rise: [{ at: 0, y: 0, s: 1 }, { at: 0.3, y: -18, s: 1.2 }, { at: 0.6, y: -14, s: 1.18 }, { at: 1, y: 0, s: 1 }],
  spin: [{ at: 0, ry: 0, s: 1 }, { at: 0.55, ry: 360, s: 1.25 }, { at: 0.75, ry: 360, s: 1.2 }, { at: 1, ry: 360, s: 1 }],
};

type Key = "y" | "s" | "r" | "ry";
const REST: Record<Key, number> = { y: 0, s: 1, r: 0, ry: 0 };

/** Die Schritte eines Werts über die Bewegung: Startwert und je Abschnitt Ziel und Dauer. */
export function track(frames: Frame[], key: Key, duration: number): { from: number; steps: Array<{ to: number; ms: number }> } {
  const points = frames.filter((frame) => frame[key] !== undefined) as Array<Frame & Record<Key, number>>;
  if (!points.length) return { from: REST[key], steps: [] };
  const steps = points.slice(1).map((frame, i) => ({ to: frame[key], ms: Math.max(1, Math.round((frame.at - points[i].at) * duration)) }));
  return { from: points[0][key], steps };
}

/** Die Bewegung einer Medaille beim Antippen - der Rückgabewert `play` spielt sie ab. */
export function useMedalTap(award: TapAward | null | undefined) {
  const ref = useRef<View>(null);
  const reduced = useMedalReducedMotion();
  const y = useSharedValue(0);
  const s = useSharedValue(1);
  const r = useSharedValue(0);
  const ry = useSharedValue(0);
  const glow = useSharedValue(0);
  // Plakette (Teil B3): Fortschritt des Wackelns (0–1), welches Wackeln, und die Zeit seit dem Antippen (-1: ruht).
  const shakeT = useSharedValue(0);
  const shake = useSharedValue<PlaqueShake | null>(null);
  const tapped = useSharedValue(-1);
  const busyUntil = useRef(0);

  const style = useAnimatedStyle(() => {
    const current = shake.get();
    const wobble = current ? shakeAt(current, shakeT.get()) : { x: 0, y: 0, r: 0, s: 1 };
    return {
      transform: [
        { perspective: 400 },
        { translateX: wobble.x },
        { translateY: y.get() + wobble.y },
        { scale: s.get() * wobble.s },
        { rotate: `${r.get() + wobble.r}deg` },
        { rotateY: `${ry.get()}deg` },
      ],
    };
  });
  const glowStyle = useAnimatedStyle(() => ({ opacity: glow.get() }));

  const play = useCallback(() => {
    if (!award || !canPlayTap(award)) return false;
    const now = Date.now();
    if (now < busyUntil.current) return false;
    const material = tapMaterial(award);
    // Der Stoß kommt im selben Moment wie die Bewegung - auch bei „Bewegung reduzieren“ (ein Stoß ist keine Bewegung).
    if (reduced) {
      playTapHaptic(material);
      busyUntil.current = now + MICRO.glow;
      glow.set(withSequence(withTiming(0.45, { duration: MICRO.glow * 0.3 }), withTiming(0, { duration: MICRO.glow * 0.7 })));
      return true;
    }
    const node = ref.current;
    // Wo die Medaille im Fenster steht - antwortet das Gerät nicht (Ansicht gerade weg), spielt die Bewegung nach kurzer
    // Zeit trotzdem, nur ohne Teilchen.
    const measure = (done: (origin: { x: number; y: number; size: number } | null) => void) => {
      let settled = false;
      const once = (origin: { x: number; y: number; size: number } | null) => {
        if (settled) return;
        settled = true;
        done(origin);
      };
      setTimeout(() => once(null), MEASURE_WAIT_MS);
      if (node && typeof node.measureInWindow === "function") node.measureInWindow((x, top, width, height) => once(width ? { x: x + width / 2, y: top + height / 2, size: width } : null));
      else once(null);
    };
    const startScene = (sceneId: string, origin: { x: number; y: number } | null, tapEnd = 0): number => {
      const burst = sceneBurstOf(sceneId);
      if (!burst) return 0;
      const plan = scenePlan(burst, tapEnd);
      if (origin) {
        const count = plan.parts.reduce((sum, part) => sum + part.count, 0);
        burstStore.start({ x: origin.x, y: origin.y, kind: plan.parts[0]?.kind || "glint", count, reach: plan.reach, lifetime: plan.lifetime, parts: plan.parts, fx: plan.fx, scale: plan.scale });
      }
      return plan.lifetime;
    };
    const plaque = plaqueOf(award);
    if (plaque) {
      const name = plaqueShake(plaque) || "wobble";
      const wobble = PLAQUE_SHAKES[name] || PLAQUE_SHAKES.wobble;
      const end = Math.max(wobble.ms, plaqueTapEnd(plaque));
      const burst = sceneBurstOf(plaque);
      // Wie im Web: ein zweites Antippen startet nichts, solange die Ebene der Szene lebt.
      busyUntil.current = now + Math.max(end, burst ? scenePlan(burst, end).lifetime : 0);
      playTapHaptic(material);
      shake.set(wobble);
      shakeT.set(0);
      shakeT.set(withSequence(withTiming(1, { duration: wobble.ms, easing: SHAKE_EASE }), withTiming(0, { duration: 0 })));
      tapped.set(0);
      tapped.set(withSequence(withTiming(end, { duration: end, easing: Easing.linear }), withTiming(-1, { duration: 0 })));
      // Bilder und Teilchen der Plakette, sobald ihre Lage im Fenster bekannt ist.
      measure((origin) => {
        startScene(plaque, origin, end);
      });
      return true;
    }
    const own = tapSceneOf(award, material);
    if (own) {
      // Geheim und Legendär mit eigener Szene: die Medaille hebt sich (LIFT im Web, Legendär länger), die Szene fliegt heraus.
      const length = 420 * (material === "legendary" ? 2 : 1.7);
      const burst = sceneBurstOf(own);
      busyUntil.current = now + Math.max(length, burst ? scenePlan(burst).lifetime : 0);
      measure((origin) => {
        playTapHaptic(material);
        const values = { y, s, r, ry };
        (Object.keys(values) as Key[]).forEach((key) => {
          const { from, steps } = track(MOVES.lift, key, length);
          if (!steps.length) return;
          values[key].set(from);
          values[key].set(withSequence(...steps.map((step) => withTiming(step.to, { duration: step.ms, easing: EASE })), withTiming(REST[key], { duration: 0 })));
        });
        startScene(own, origin);
      });
      return true;
    }
    const plan = tapPlan(material);
    busyUntil.current = now + plan.lifetime;
    measure((origin) => {
      playTapHaptic(material);
      const scene = tryTapScenes(award, { material, origin });
      if (scene !== null) {
        busyUntil.current = Date.now() + scene;
        return;
      }
      const frames = MOVES[plan.move] || MOVES.lift;
      const values = { y, s, r, ry };
      (Object.keys(values) as Key[]).forEach((key) => {
        const { from, steps } = track(frames, key, plan.length);
        const value = values[key];
        if (!steps.length) return;
        value.set(from);
        value.set(withSequence(...steps.map((step) => withTiming(step.to, { duration: step.ms, easing: EASE })), withTiming(REST[key], { duration: 0 })));
      });
      if (origin) burstStore.start({ x: origin.x, y: origin.y, kind: plan.kind, count: plan.count, reach: plan.reach, lifetime: plan.lifetime });
    });
    return true;
  }, [award, reduced, y, s, r, ry, glow, shake, shakeT, tapped]);

  return { ref, style, glowStyle, play, tapped };
}

/** Die Medaille mit Bewegung und Aufleuchten - ohne eigenes Antippen (das übernimmt der Aufrufer, z. B. der Pfad). */
export function MedalMotionFrame({ tap, children, round = true }: { tap: ReturnType<typeof useMedalTap>; children: React.ReactNode; round?: boolean }) {
  return (
    <Animated.View ref={tap.ref} style={tap.style} collapsable={false}>
      <PlaqueTapContext.Provider value={tap.tapped as SharedValue<number>}>{children}</PlaqueTapContext.Provider>
      <Animated.View pointerEvents="none" style={[StyleSheet.absoluteFill, styles.glow, round && styles.round, tap.glowStyle]} />
    </Animated.View>
  );
}

/**
 * Antipp-Fläche um eine Medaille: mindestens 44 pt, „<Name> feiern“ (Plaketten: „antippen“). Offene Stufen und ungefundene
 * Geheime bleiben eine stille Ansicht.
 */
export function MedalTap({ award, children, testID, label, style }: { award: TapAward | null | undefined; children: React.ReactNode; testID?: string; label?: string; style?: StyleProp<ViewStyle> }) {
  const tap = useMedalTap(award);
  if (!award || !canPlayTap(award)) {
    return <View style={style} testID={testID}>{children}</View>;
  }
  return (
    <Pressable
      onPress={() => tap.play()}
      style={[styles.target, style]}
      hitSlop={8}
      pressRetentionOffset={12}
      accessibilityRole="button"
      accessibilityLabel={label || tapLabel(award)}
      testID={testID}
    >
      <MedalMotionFrame tap={tap}>{children}</MedalMotionFrame>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  target: { minWidth: 44, minHeight: 44, alignItems: "center", justifyContent: "center" },
  glow: { backgroundColor: "#FFFFFF", opacity: 0 },
  round: { borderRadius: 999 },
});

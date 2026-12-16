import React, { useEffect } from "react";
import { StyleSheet } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withTiming } from "react-native-reanimated";
import { SvgXml } from "react-native-svg";
import { BURST_MORE, BURST_REACH, BURST_SLOW, FX_MOTIONS, FX_SVGS, SCENE_BURSTS, SCENE_FAST_MS, type SceneBurst, type SceneFx, type SceneMotion } from "./sceneArt.generated";
import { sample } from "./sceneMotion";

// Erfolge neu, Stufe 4 Teil B3b (#2742): was beim Antippen aus einer geheimen Szene, einem Wappen oder einer Blechplakette
// herausfliegt - wie sceneBurst.js im Web: die eigenen kleinen Bilder der Szene (FX_SVGS) mit ihrer Bewegung (FX_MOTIONS,
// aus scenes.css) und Teilchen in den Farben der Szene. Legendär reicht doppelt so weit, die Bilder sind doppelt so groß.
// Bewegt wird nur transform und opacity auf dem UI-Thread; bei „Bewegung reduzieren“ fragt MedalTap gar nicht erst.

const SLOW_MS = 420;
/** Am Handy höchstens so viele Teilchen je Antippen einer Szene (wie TAP_PARTICLE_CAP bei den Medaillen). */
export const SCENE_PARTICLE_CAP = 48;

// Teilchen des Webs → Art der Teilchen in der App (ceremony/particles.tsx): fallen, steigen oder platzen.
const FALLING = new Set(["coin", "confetti", "chip", "shard", "flake", "feather", "page", "bean", "pixel"]);
const RISING = new Set(["wisp", "bubble", "heart"]);

export function particleKindOf(type: string): string {
  if (type === "ember") return "flame";
  if (type === "leaf") return "leaf";
  if (RISING.has(type)) return "wisp";
  if (FALLING.has(type)) return "confetti";
  return "glint";
}

export type BurstPart = { kind: string; count: number; colors: string[] };
export type ScenePlan = { kind: SceneBurst["kind"]; parts: BurstPart[]; fx: SceneFx[]; scale: number; reach: number; lifetime: number };

/** Die Szene, die beim Antippen herausfliegt - oder null (keine eigene Szene zu dieser Kennung). */
export function sceneBurstOf(sceneId?: string | null): SceneBurst | null {
  return (sceneId && SCENE_BURSTS[String(sceneId)]) || null;
}

/**
 * Was das Antippen einer Szene spielt (playSceneBurst im Web): Teilchen je Art (mindestens 4, Legendär 1,6-mal so viele,
 * zusammen höchstens SCENE_PARTICLE_CAP), die Bilder, wie groß sie sind und wie lange die Ebene lebt - mindestens bis das
 * letzte Bild samt Verzögerung durch ist, plus ein Atemzug. `tapEnd` ist das Ende des Moments einer Plakette.
 */
export function scenePlan(burst: SceneBurst, tapEnd = 0): ScenePlan {
  const kind = burst.kind;
  let left = SCENE_PARTICLE_CAP;
  const parts: BurstPart[] = [];
  burst.parts.forEach(([type, total], index) => {
    const count = Math.min(left, Math.max(4, Math.round(total * (BURST_MORE[kind] || 1))));
    left -= count;
    if (count > 0) {
      // Je Art beginnen die Farben an einer anderen Stelle (im Web: Farbe je Teilchen reihum).
      const colors = burst.colors.slice(index % burst.colors.length).concat(burst.colors.slice(0, index % burst.colors.length));
      parts.push({ kind: particleKindOf(type), count, colors });
    }
  });
  const fxEnd = Math.max(0, ...burst.fx.map((item) => (FX_MOTIONS[item.motion]?.ms || 0) + item.i * SCENE_FAST_MS));
  const particles = SLOW_MS * 3.4 * (BURST_SLOW[kind] || 1);
  return {
    kind,
    parts,
    fx: burst.fx,
    scale: kind === "legendary" ? 2 : 1,
    reach: BURST_REACH[kind] || 1,
    lifetime: Math.round(Math.max(particles, fxEnd, tapEnd, SLOW_MS * 3.3) + SLOW_MS),
  };
}

function aspect(svg: string): number {
  const box = /viewBox="([\d.\s-]+)"/.exec(svg);
  if (!box) return 1;
  const [, , w, h] = box[1].trim().split(/\s+/).map(Number);
  return w > 0 && h > 0 ? h / w : 1;
}

/** Ein Bild der Szene: an seiner Stelle um den Mittelpunkt, mit seiner Bewegung aus scenes.css, einmal. */
export function FxImage({ item, x, y, scale }: { item: SceneFx; x: number; y: number; scale: number }) {
  const motion = FX_MOTIONS[item.motion];
  const svg = FX_SVGS[item.svg] || "";
  const width = item.w * scale;
  const height = width * aspect(svg);
  const ms = useSharedValue(-1);
  useEffect(() => {
    if (!motion) return;
    ms.set(withDelay(item.i * SCENE_FAST_MS, withTiming(motion.ms, { duration: motion.ms, easing: Easing.linear })));
  }, [ms, motion, item.i]);
  // Im Web wächst die ganze Hülle der Bilder um `scale` - Wege werden darum unten mit `scale` gerechnet, auch der Bogen (dx).
  const vars = item.dx !== undefined ? { dx: item.dx } : undefined;
  const style = useAnimatedStyle(() => {
    const t = ms.get();
    if (!motion || t < 0) return { opacity: 0 };
    const p = motion.ms > 0 ? Math.min(1, t / motion.ms) : 1;
    const as = motion as unknown as SceneMotion;
    const get = (key: "o" | "tx" | "ty" | "r" | "sx" | "sy", fallback: number) => {
      const track = motion.tracks[key];
      return track ? sample(track, p, as, vars) : fallback;
    };
    return {
      opacity: get("o", 1),
      transform: [
        { translateX: get("tx", 0) * scale },
        { translateY: get("ty", 0) * scale },
        { rotate: `${(item.rotate || 0) + get("r", 0)}deg` },
        { scaleX: get("sx", 1) },
        { scaleY: get("sy", 1) },
      ],
    };
  });
  if (!motion || !svg) return null;
  const at = motion.at ? `${motion.at[0] * 100}% ${motion.at[1] * 100}%` : "50% 50%";
  return (
    <Animated.View
      pointerEvents="none"
      style={[styles.fx, { left: x + item.x * scale - width / 2, top: y + item.y * scale - height / 2, width, height, transformOrigin: at }, style]}
      testID={`scene-fx-${item.motion}`}
    >
      <SvgXml xml={svg} width={width} height={height} />
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  fx: { position: "absolute" },
});

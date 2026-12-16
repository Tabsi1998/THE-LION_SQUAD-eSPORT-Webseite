import React, { useEffect, useRef } from "react";
import { StyleSheet, View, useWindowDimensions } from "react-native";
import Animated, { Easing, type SharedValue, useAnimatedStyle, useSharedValue, withDelay, withRepeat, withSequence, withTiming } from "react-native-reanimated";
import Svg, { Defs, RadialGradient, Circle, Stop } from "react-native-svg";
import { LionArt } from "../../components/LionArt";
import { Badge } from "../Badge";
import { CrestEmblem, hasCrest } from "../SceneArt";
import { CHOREOGRAPHY, IMPACTS, MATERIAL_LOOKS } from "../badgeArt.generated";
import type { BurstStore } from "../MedalBurstLayer";
import { sceneProps } from "../scenes";
import { type CeremonyTier, impactAt, particleKind } from "./select";

// Erfolge neu, Stufe 4 (#2742): wie eine Medaille in der Verleihung auf die Bühne kommt - wie stages.jsx im Web (#2740).
// Holz bis Diamant schlagen ein, jede Stufe größer (IMPACTS aus dem Web): Fall, Stauchen beim Aufsetzen, Bodenwellen,
// Rütteln, Schein und beim Aufsetzen die Teilchen der Medaille. Legendär: zwei Banner rollen ab, die Medaille schlägt mit
// Wucht ein. Geheim: die Medaille kommt aus dem Rauch. Bewegt wird nur transform und opacity, alles mit Reanimated auf dem
// UI-Thread - kein Blur, die Rauchwolken sind weiche Verläufe. Bei „Bewegung reduzieren“ blendet die Medaille nur ein.
// Teil B hängt Szene und Wappen über `scene_id` ein (Badge, scenes.ts) - Ablauf, Warteschlange und „gesehen“ bleiben.

const EASE = Easing.bezier(0.23, 1, 0.32, 1);
// Der Fall beschleunigt (am Boden am schnellsten) - erst ab dem Aufsetzen läuft er aus, wie --cer-fall-ease im Web.
const FALL = Easing.bezier(0.55, 0, 1, 0.45);
const SWING = Easing.bezier(0.45, 0, 0.55, 1);
const SLOW = 420;
const STEP = 90;
const RING_MS = 900;
const RING_STEP = 140;
const GLOW_MS = 1200;
const FLASH_MS = 700;
const SLAM_MS = 1150;
const REVEAL_MS = 1500;
const SMOKE_MS = 1600;
/** Am Handy höchstens so viele Teilchen beim Aufsetzen. */
export const IMPACT_PARTICLE_CAP = 48;

type Key = { at: number; v: number; ease?: typeof EASE };

/** Keyframes wie in CSS als Folge von Zeitabschnitten auf dem UI-Thread; `delay` wartet vorher. */
export function play(value: SharedValue<number>, keys: Key[], duration: number, delay = 0) {
  value.set(keys[0].v);
  const steps = keys.slice(1).map((key, i) => withTiming(key.v, { duration: Math.max(1, Math.round((key.at - keys[i].at) * duration)), easing: key.ease || EASE }));
  if (!steps.length) return;
  const run = steps.length === 1 ? steps[0] : withSequence(...steps);
  value.set(delay > 0 ? withDelay(delay, run) : run);
}

/** Wie viele Teilchen eine Medaille beim Aufsetzen sprüht (calm je Material wie medalBurst.js). */
export function impactParticles(material: string, calm: number): number {
  const choreo = CHOREOGRAPHY[material] || CHOREOGRAPHY.wood;
  const total = choreo.parts.reduce((sum, [, n]) => sum + Math.max(4, Math.round(n * calm)), 0);
  return Math.min(IMPACT_PARTICLE_CAP, total);
}

/** Beim Aufsetzen: Teilchen an der Stelle der Medaille (in der Ebene der Verleihung) und der Stoß. */
function useImpact(medal: React.RefObject<View | null>, { material, calm, hit, reduced, bursts, onImpact }: { material: string; calm: number; hit: number; reduced: boolean; bursts?: BurstStore | null; onImpact?: () => void }) {
  const impact = useRef(onImpact);
  impact.current = onImpact;
  useEffect(() => {
    if (reduced) return undefined;
    const timer = setTimeout(() => {
      impact.current?.();
      const node = medal.current;
      if (!bursts || !node || typeof node.measureInWindow !== "function") return;
      node.measureInWindow((x, y, width, height) => {
        if (!width) return;
        bursts.start({ x: x + width / 2, y: y + height / 2, kind: particleKind(material), count: impactParticles(material, calm), reach: 1, lifetime: 1800 });
      });
    }, hit);
    return () => clearTimeout(timer);
  }, [medal, material, calm, hit, reduced, bursts]);
}

export function StageBadge({ tier, material, size, animate }: { tier?: CeremonyTier | null; material: string; size: number; animate: boolean }) {
  return (
    <Badge
      material={material}
      level={tier?.level}
      art={tier?.art || tier?.group_art}
      icon={tier?.group_icon || tier?.icon}
      size={size}
      animate={animate}
      featured
      {...sceneProps(tier)}
      title={tier?.name}
      testID="ceremony-badge"
    />
  );
}

/** Der Schein hinter der Medaille - ein weicher Verlauf, kein Unschärfe-Filter. */
function Glow({ size, color, hit }: { size: number; color: string; hit: number }) {
  const o = useSharedValue(0);
  const s = useSharedValue(0.6);
  useEffect(() => {
    play(o, [{ at: 0, v: 0 }, { at: 0.3, v: 1 }, { at: 1, v: 0.55 }], GLOW_MS, hit);
    play(s, [{ at: 0, v: 0.6 }, { at: 0.3, v: 1.05 }, { at: 1, v: 1 }], GLOW_MS, hit);
  }, [o, s, hit]);
  const style = useAnimatedStyle(() => ({ opacity: o.get(), transform: [{ scale: s.get() }] }));
  const d = size * 1.7;
  return (
    <Animated.View pointerEvents="none" style={[styles.center, { width: d, height: d, marginLeft: -d / 2, marginTop: -d / 2 }, style]}>
      <Svg width={d} height={d}>
        <Defs>
          <RadialGradient id="cer-glow" cx="50%" cy="50%" r="50%">
            <Stop offset="0" stopColor={color} stopOpacity={0.45} />
            <Stop offset="1" stopColor={color} stopOpacity={0} />
          </RadialGradient>
        </Defs>
        <Circle cx={d / 2} cy={d / 2} r={d / 2} fill="url(#cer-glow)" />
      </Svg>
    </Animated.View>
  );
}

/** Bodenwelle: eine Ellipse unter der Medaille, die sich ausbreitet und verblasst. */
function Ring({ index, size, color, hit }: { index: number; size: number; color: string; hit: number }) {
  const o = useSharedValue(0);
  const s = useSharedValue(0.2);
  useEffect(() => {
    const delay = hit + index * RING_STEP;
    play(o, [{ at: 0, v: 0 }, { at: 0.12, v: 0.9 }, { at: 1, v: 0 }], RING_MS, delay);
    play(s, [{ at: 0, v: 0.2 }, { at: 1, v: 2.4 }], RING_MS, delay);
  }, [o, s, hit, index]);
  const style = useAnimatedStyle(() => ({ opacity: o.get(), transform: [{ scale: s.get() }] }));
  return <Animated.View pointerEvents="none" testID="ceremony-ring" style={[styles.ring, { borderColor: color, top: "50%", marginTop: size * 0.44 - 11 }, style]} />;
}

/** Der Lichtblitz beim Aufsetzen - über den ganzen Schirm, nur Deckkraft. */
export function HitFlash({ material, color }: { material: string; color: string }) {
  const impact = IMPACTS[material];
  const o = useSharedValue(0);
  const peak = impact?.flash || 0;
  useEffect(() => {
    if (peak > 0) play(o, [{ at: 0, v: 0 }, { at: 0.15, v: peak }, { at: 1, v: 0 }], FLASH_MS, impactAt(material));
  }, [o, peak, material]);
  const style = useAnimatedStyle(() => ({ opacity: o.get() }));
  if (!(peak > 0)) return null;
  return <Animated.View pointerEvents="none" testID="ceremony-hitflash" style={[StyleSheet.absoluteFill, { backgroundColor: color }, style]} />;
}

function useShake(strength: number, hit: number) {
  const x = useSharedValue(0);
  const y = useSharedValue(0);
  useEffect(() => {
    if (!strength) return;
    play(x, [{ at: 0, v: 0 }, { at: 0.2, v: -strength }, { at: 0.4, v: strength }, { at: 0.6, v: -strength * 0.5 }, { at: 1, v: 0 }], SLOW, hit);
    play(y, [{ at: 0, v: 0 }, { at: 0.2, v: strength * 0.6 }, { at: 0.4, v: -strength * 0.7 }, { at: 0.6, v: strength * 0.3 }, { at: 1, v: 0 }], SLOW, hit);
  }, [x, y, strength, hit]);
  return useAnimatedStyle(() => ({ transform: [{ translateX: x.get() }, { translateY: y.get() }] }));
}

type StageProps = { tier?: CeremonyTier | null; material: string; size: number; reduced: boolean; bursts?: BurstStore | null; onImpact?: () => void };

/** Bei „Bewegung reduzieren“: die Medaille blendet nur ein. */
function StillStage({ tier, material, size }: StageProps) {
  const o = useSharedValue(0);
  useEffect(() => { o.set(withTiming(1, { duration: 240, easing: EASE })); }, [o]);
  const style = useAnimatedStyle(() => ({ opacity: o.get() }));
  return (
    <View style={styles.entrance} testID="ceremony-still">
      <Animated.View style={style}><StageBadge tier={tier} material={material} size={size} animate={false} /></Animated.View>
    </View>
  );
}

/** Holz bis Diamant: der Einschlag. */
function ImpactStage({ tier, material, size, reduced, bursts, onImpact }: StageProps) {
  const { height } = useWindowDimensions();
  const impact = IMPACTS[material] || IMPACTS.wood;
  const hit = impactAt(material);
  const medal = useRef<View>(null);
  const y = useSharedValue(-(impact.fall / 100) * height);
  const sx = useSharedValue(1.25);
  const sy = useSharedValue(1.25);
  const o = useSharedValue(0);
  useEffect(() => {
    const fallPx = (impact.fall / 100) * height;
    play(y, [{ at: 0, v: -fallPx }, { at: 0.6, v: 0, ease: FALL }], impact.drop);
    play(sx, [{ at: 0, v: 1.25 }, { at: 0.6, v: 1, ease: FALL }, { at: 0.72, v: 1 + impact.squash }, { at: 1, v: 1 }], impact.drop);
    play(sy, [{ at: 0, v: 1.25 }, { at: 0.6, v: 1, ease: FALL }, { at: 0.72, v: 1 - impact.squash }, { at: 1, v: 1 }], impact.drop);
    play(o, [{ at: 0, v: 0 }, { at: 0.12, v: 1 }], impact.drop);
  }, [y, sx, sy, o, impact, height]);
  useImpact(medal, { material, calm: impact.calm, hit, reduced, bursts, onImpact });
  const shake = useShake(impact.shake, hit);
  const style = useAnimatedStyle(() => ({ opacity: o.get(), transform: [{ translateY: y.get() }, { scaleX: sx.get() }, { scaleY: sy.get() }] }));
  const color = MATERIAL_LOOKS[material]?.rim || "#23AAE1";
  return (
    <View style={styles.entrance} testID="ceremony-impact">
      <Animated.View style={[styles.entrance, shake]}>
        {impact.glow ? <Glow size={size} color={color} hit={hit} /> : null}
        <Animated.View ref={medal} collapsable={false} style={[{ transformOrigin: "50% 100%" }, style]}>
          <StageBadge tier={tier} material={material} size={size} animate />
        </Animated.View>
        {Array.from({ length: impact.rings }, (_, i) => <Ring key={i} index={i} size={size} color={color} hit={hit} />)}
      </Animated.View>
    </View>
  );
}

/** Legendär: die Medaille wartet, bis die Banner abrollen, dann stürzt sie herab und federt aus. */
function SlamStage({ tier, material, size, reduced, bursts, onImpact }: StageProps) {
  const { height } = useWindowDimensions();
  const hit = impactAt(material);
  const medal = useRef<View>(null);
  const y = useSharedValue(-0.4 * height);
  const s = useSharedValue(2);
  const o = useSharedValue(0);
  useEffect(() => {
    play(y, [{ at: 0, v: -0.4 * height }, { at: 0.45, v: -0.4 * height }, { at: 0.78, v: 0, ease: FALL }, { at: 1, v: 0 }], SLAM_MS);
    play(s, [{ at: 0, v: 2 }, { at: 0.45, v: 2 }, { at: 0.78, v: 0.92, ease: FALL }, { at: 1, v: 1 }], SLAM_MS);
    play(o, [{ at: 0, v: 0 }, { at: 0.45, v: 0 }, { at: 0.52, v: 1 }], SLAM_MS);
  }, [y, s, o, height]);
  useImpact(medal, { material, calm: 1, hit, reduced, bursts, onImpact });
  const shake = useShake(7, hit);
  const style = useAnimatedStyle(() => ({ opacity: o.get(), transform: [{ translateY: y.get() }, { scale: s.get() }] }));
  return (
    <View style={styles.entrance} testID="ceremony-slam">
      <Animated.View style={[styles.entrance, shake]}>
        <Glow size={size} color={MATERIAL_LOOKS.legendary.rim} hit={hit} />
        <Animated.View ref={medal} collapsable={false} style={style}>
          <StageBadge tier={tier} material={material} size={size} animate />
        </Animated.View>
      </Animated.View>
    </View>
  );
}

const PUFFS: Array<[number, number, number]> = [[-70, 10, 120], [40, -20, 150], [-10, 30, 170], [70, 20, 110], [0, -10, 140]];

function Puff({ index, x, y, size, color }: { index: number; x: number; y: number; size: number; color: string }) {
  const o = useSharedValue(0);
  const s = useSharedValue(0.4);
  const ty = useSharedValue(30);
  useEffect(() => {
    const delay = index * STEP;
    play(o, [{ at: 0, v: 0 }, { at: 0.35, v: 0.9 }, { at: 1, v: 0 }], SMOKE_MS, delay);
    play(s, [{ at: 0, v: 0.4 }, { at: 1, v: 1.9 }], SMOKE_MS, delay);
    play(ty, [{ at: 0, v: 30 }, { at: 1, v: -60 }], SMOKE_MS, delay);
  }, [o, s, ty, index]);
  const style = useAnimatedStyle(() => ({ opacity: o.get(), transform: [{ translateY: ty.get() }, { scale: s.get() }] }));
  const id = `cer-smoke-${index}`;
  return (
    <Animated.View pointerEvents="none" style={[styles.center, { width: size, height: size, marginLeft: x - size / 2, marginTop: y - size / 2 }, style]}>
      <Svg width={size} height={size}>
        <Defs>
          <RadialGradient id={id} cx="50%" cy="50%" r="50%">
            <Stop offset="0" stopColor={color} stopOpacity={0.55} />
            <Stop offset="0.6" stopColor={color} stopOpacity={0.15} />
            <Stop offset="1" stopColor={color} stopOpacity={0} />
          </RadialGradient>
        </Defs>
        <Circle cx={size / 2} cy={size / 2} r={size / 2} fill={`url(#${id})`} />
      </Svg>
    </Animated.View>
  );
}

/** Geheim: Rauch zieht ab, darin wird die Medaille sichtbar. */
function RevealStage({ tier, material, size, reduced, bursts, onImpact }: StageProps) {
  const hit = impactAt(material);
  const medal = useRef<View>(null);
  const o = useSharedValue(0);
  const s = useSharedValue(0.7);
  const r = useSharedValue(-14);
  useEffect(() => {
    play(o, [{ at: 0, v: 0 }, { at: 0.55, v: 0 }, { at: 0.85, v: 1 }], REVEAL_MS);
    play(s, [{ at: 0, v: 0.7 }, { at: 0.55, v: 0.7 }, { at: 0.85, v: 1.08 }, { at: 1, v: 1 }], REVEAL_MS);
    play(r, [{ at: 0, v: -14 }, { at: 0.55, v: -14 }, { at: 0.85, v: 3 }, { at: 1, v: 0 }], REVEAL_MS);
  }, [o, s, r]);
  useImpact(medal, { material, calm: 0.8, hit, reduced, bursts, onImpact });
  const style = useAnimatedStyle(() => ({ opacity: o.get(), transform: [{ scale: s.get() }, { rotate: `${r.get()}deg` }] }));
  const color = MATERIAL_LOOKS.hidden.rim;
  return (
    <View style={styles.entrance} testID="ceremony-reveal">
      {PUFFS.map(([x, y, d], i) => <Puff key={i} index={i} x={x} y={y} size={d} color={color} />)}
      <Animated.View ref={medal} collapsable={false} style={style}>
        <StageBadge tier={tier} material={material} size={size} animate />
      </Animated.View>
    </View>
  );
}

/** Der Auftritt der Medaille - je nach Material; bei „Bewegung reduzieren“ nur Einblenden. */
export function MedalEntrance(props: StageProps) {
  if (props.reduced) return <StillStage {...props} />;
  if (props.material === "legendary") return <SlamStage {...props} />;
  if (props.material === "hidden") return <RevealStage {...props} />;
  return <ImpactStage {...props} />;
}

function Banner({ side, height, sceneId }: { side: "l" | "r"; height: number; sceneId?: string | null }) {
  const look = MATERIAL_LOOKS.legendary;
  const trim = look.accent || look.light;
  const late = side === "r" ? 260 : 0;
  const dir = side === "r" ? -1 : 1;
  const rod = useSharedValue(0);
  const unroll = useSharedValue(0);
  const roll = useSharedValue(1);
  const crest = useSharedValue(0);
  const swing = useSharedValue(0);
  useEffect(() => {
    play(rod, [{ at: 0, v: 0 }, { at: 1, v: 1 }], 300, late * 0.3);
    play(unroll, [{ at: 0, v: 0 }, { at: 1, v: 1 }], 700, 180 + late);
    play(roll, [{ at: 0, v: 1 }, { at: 1, v: 0 }], 240, 880 + late);
    play(crest, [{ at: 0, v: 0 }, { at: 1, v: 1 }], SLOW, 760 + late);
    // Ausschwingen nach dem Abrollen, dann ein leises Wehen, solange die Verleihung steht.
    swing.set(0);
    swing.set(withDelay(820 + late, withSequence(
      withTiming(3 * dir, { duration: 440, easing: SWING }),
      withTiming(-2 * dir, { duration: 550, easing: SWING }),
      withTiming(1 * dir, { duration: 550, easing: SWING }),
      withTiming(0, { duration: 660, easing: SWING }),
      withRepeat(withSequence(withTiming(-1, { duration: 1100, easing: SWING }), withTiming(1, { duration: 2200, easing: SWING }), withTiming(0, { duration: 1100, easing: SWING })), -1, false),
    )));
  }, [rod, unroll, roll, crest, swing, late, dir]);
  const rodStyle = useAnimatedStyle(() => ({ opacity: rod.get(), transform: [{ translateY: -20 * (1 - rod.get()) }] }));
  const maskStyle = useAnimatedStyle(() => ({ transform: [{ translateY: -height * (1 - unroll.get()) }] }));
  const clothStyle = useAnimatedStyle(() => ({ transform: [{ translateY: height * (1 - unroll.get()) }] }));
  const rollStyle = useAnimatedStyle(() => ({ opacity: roll.get(), transform: [{ translateY: (height - 12) * unroll.get() }] }));
  const crestStyle = useAnimatedStyle(() => ({ opacity: crest.get(), transform: [{ translateY: 10 * (1 - crest.get()) }] }));
  const swingStyle = useAnimatedStyle(() => ({ transform: [{ rotate: `${swing.get()}deg` }] }));
  return (
    <Animated.View style={[styles.banner, side === "l" ? styles.bannerLeft : styles.bannerRight, { transformOrigin: "50% 0%" }, swingStyle]} testID={`ceremony-banner-${side}`}>
      <Animated.View style={[styles.rod, { backgroundColor: trim }, rodStyle]} />
      <Animated.View style={[styles.mask, { height }, maskStyle]}>
        <Animated.View style={[styles.cloth, { height, backgroundColor: look.base, borderColor: trim }, clothStyle]}>
          <View style={[StyleSheet.absoluteFill, { backgroundColor: look.dark, opacity: 0.35 }]} />
          {/* Teil B (#2742): das eigene Wappen des Erfolgs auf dem Tuch, wie im Web - ohne Wappen der Vereinslöwe. */}
          {hasCrest(sceneId) ? (
            <Animated.View style={[styles.crestOwn, crestStyle]} testID="ceremony-crest">
              <CrestEmblem sceneId={sceneId} size={50} />
            </Animated.View>
          ) : (
            <Animated.View style={[styles.crest, { borderColor: trim, backgroundColor: look.dark }, crestStyle]} testID="ceremony-crest">
              <LionArt art="plain" size={38} color={trim} />
            </Animated.View>
          )}
        </Animated.View>
      </Animated.View>
      <Animated.View style={[styles.roll, { backgroundColor: look.light, borderColor: trim }, rollStyle]} />
    </Animated.View>
  );
}

/**
 * Legendär: zwei Banner an goldenen Stangen links und rechts unter der Kopfzeile. Die Stange kommt, das Tuch rollt nach
 * unten ab (die Rolle läuft an der Unterkante mit), dann schwingt es aus; der Vereinslöwe steht auf dem Tuch, unten glüht
 * es. Seit Teil B1 trägt das Tuch das eigene Wappen des Erfolgs (`sceneId`). Bei „Bewegung reduzieren“ gibt es keine Banner.
 */
export function LegendBanners({ top = 68, sceneId = null }: { top?: number; sceneId?: string | null }) {
  const { height } = useWindowDimensions();
  const cloth = Math.round(height * 0.34);
  const fire = useSharedValue(0.55);
  useEffect(() => {
    fire.set(withRepeat(withTiming(1, { duration: 1600, easing: SWING }), -1, true));
  }, [fire]);
  const fireStyle = useAnimatedStyle(() => ({ opacity: fire.get() }));
  const look = MATERIAL_LOOKS.legendary;
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill} testID="ceremony-legendary-banner">
      <View style={[StyleSheet.absoluteFill, { top }]}>
        <Banner side="l" height={cloth} sceneId={sceneId} />
        <Banner side="r" height={cloth} sceneId={sceneId} />
      </View>
      <Animated.View style={[styles.fire, fireStyle]}>
        <Svg width="100%" height="100%">
          <Defs>
            <RadialGradient id="cer-fire" cx="50%" cy="100%" r="70%">
              <Stop offset="0" stopColor={look.light} stopOpacity={0.45} />
              <Stop offset="1" stopColor={look.light} stopOpacity={0} />
            </RadialGradient>
          </Defs>
          <Circle cx="50%" cy="100%" r="70%" fill="url(#cer-fire)" />
        </Svg>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  entrance: { alignItems: "center", justifyContent: "center", width: "100%", height: "100%" },
  center: { position: "absolute", left: "50%", top: "50%" },
  ring: { position: "absolute", left: "50%", width: 180, height: 22, marginLeft: -90, borderRadius: 90, borderWidth: 2 },
  banner: { position: "absolute", top: 0, width: 56, alignItems: "center" },
  bannerLeft: { left: 10 },
  bannerRight: { right: 10 },
  rod: { width: 72, height: 8, borderRadius: 4, zIndex: 2 },
  mask: { width: 56, overflow: "hidden", marginTop: -2 },
  cloth: { width: 56, borderLeftWidth: 3, borderRightWidth: 3, alignItems: "center", paddingTop: 18, overflow: "hidden", borderBottomLeftRadius: 2, borderBottomRightRadius: 2 },
  crestOwn: { width: 50, height: 50, alignItems: "center", justifyContent: "center" },
  crest: { width: 44, height: 44, borderRadius: 22, borderWidth: 2, alignItems: "center", justifyContent: "center" },
  roll: { position: "absolute", top: 6, width: 62, height: 14, borderRadius: 7, borderLeftWidth: 3, borderRightWidth: 3 },
  fire: { position: "absolute", left: 0, right: 0, bottom: 0, height: "45%" },
});

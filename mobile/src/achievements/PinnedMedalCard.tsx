import React, { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import Animated, { Easing, cancelAnimation, useAnimatedStyle, useSharedValue, withDelay, withRepeat, withTiming } from "react-native-reanimated";
import Svg, { Defs, Ellipse, LinearGradient, Path, RadialGradient, Stop, Text as SvgText } from "react-native-svg";
import { colors, typeScale } from "../theme";
import { Badge } from "./Badge";
import { MATERIAL_LOOKS, MEDAL_TONES } from "./badgeArt.generated";
import { medalTextColor, stageLabel, stageMaterial } from "./badgeArt";
import { MedalTap } from "./MedalTap";
import { useMedalMotion } from "./medalMotion";
import { fullDay } from "./path/model";
import { type SceneAward, sceneProps } from "./scenes";
import type { TapAward } from "./tap";

// Erfolge neu, Stufe 4 (#2742): angeheftete Erfolge wie PinnedMedalCard im Web (#2768) - Medaille (antippbar), Stufe
// („Gold“, ohne Zahl), Name und Datum. Legendär hebt sich ab: eigener Rahmen mit umlaufendem Lichtpunkt, Glut von unten,
// ein paar Funken, der Name im Flammen-Verlauf und eine größere Medaille - ohne Schriftzug „Legendär“. Alle Farben kommen
// aus dem Web (MEDAL_TONES). Rahmen und Funken bewegen sich nur, solange die Karte zu sehen ist, und nie bei
// „Bewegung reduzieren“ - gedreht wird eine Ebene hinter der Karte (transform, UI-Thread), nicht der Rand neu gezeichnet.

export type PinnedMedalAward = TapAward & SceneAward & {
  code: string;
  name: string;
  art?: string | null;
  icon?: string | null;
  group_icon?: string | null;
  earned_at?: string | null;
};

const RING_MS = 7000;
const EMBER_MS = 3780;
const EMBERS: Array<[number, number]> = [[0.08, 0], [0.22, 1400], [0.37, 600], [0.55, 2100], [0.71, 900], [0.88, 1800]];

function wedge(r: number, from: number, to: number): string {
  const p = (t: number) => {
    const a = t * 2 * Math.PI - Math.PI / 2;
    return `${(r + r * Math.cos(a)).toFixed(2)} ${(r + r * Math.sin(a)).toFixed(2)}`;
  };
  return `M ${r} ${r} L ${p(from)} A ${r} ${r} 0 0 1 ${p(to)} Z`;
}

/** Der Lichtpunkt, der um die Karte läuft: eine quadratische Ebene mit heißem Bogen, die sich hinter der Karte dreht. */
function RingSpin({ width, height, live, ring }: { width: number; height: number; live: boolean; ring: { base: string; hot: string; spark: string } }) {
  const turn = useSharedValue(0);
  useEffect(() => {
    if (!live) {
      cancelAnimation(turn);
      return undefined;
    }
    turn.set(withRepeat(withTiming(360, { duration: RING_MS, easing: Easing.linear }), -1, false));
    return () => cancelAnimation(turn);
  }, [live, turn]);
  const style = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get()}deg` }] }));
  const side = Math.max(width, height) * 1.5;
  const r = side / 2;
  return (
    <Animated.View pointerEvents="none" style={[styles.spin, { width: side, height: side, left: (width - side) / 2, top: (height - side) / 2 }, style]} testID="pinned-ring">
      <Svg width={side} height={side}>
        <Path d={wedge(r, 0.6, 0.74)} fill={ring.hot} opacity={0.55} />
        <Path d={wedge(r, 0.74, 0.79)} fill={ring.spark} />
        <Path d={wedge(r, 0.79, 0.92)} fill={ring.hot} opacity={0.45} />
      </Svg>
    </Animated.View>
  );
}

function Ember({ x, delay, live, color, glow }: { x: number; delay: number; live: boolean; color: string; glow: string }) {
  const t = useSharedValue(0);
  useEffect(() => {
    if (!live) {
      cancelAnimation(t);
      t.set(0);
      return undefined;
    }
    t.set(withDelay(delay, withRepeat(withTiming(1, { duration: EMBER_MS, easing: Easing.linear }), -1, false)));
    return () => cancelAnimation(t);
  }, [live, t, delay]);
  const style = useAnimatedStyle(() => {
    const p = t.get();
    const opacity = p < 0.15 ? (p / 0.15) * 0.9 : 0.9 * (1 - (p - 0.15) / 0.85);
    return { opacity: live ? opacity : 0, transform: [{ translateX: 6 * p }, { translateY: -96 * p }] };
  });
  return <Animated.View pointerEvents="none" style={[styles.ember, { left: `${x * 100}%`, backgroundColor: color, shadowColor: glow }, style]} />;
}

/**
 * Der Name im festen Flammen-Verlauf. Ob er in eine Zeile passt, misst ein unsichtbarer Zwilling in derselben Schrift
 * (onTextLayout) - nichts wird geschätzt und nichts abgeschnitten (Review #2742). Passt er nicht, bricht er um und steht
 * in der Flammenfarbe da; bis gemessen ist, ebenso.
 */
export function FlameName({ name, flame }: { name: string; flame: string[] }) {
  const [width, setWidth] = useState(0);
  const [lines, setLines] = useState<Array<{ width: number }> | null>(null);
  const size = 16;
  const fits = width > 0 && lines !== null && lines.length === 1 && lines[0].width <= width;
  return (
    <View onLayout={(event) => setWidth(event.nativeEvent.layout.width)} style={styles.flameBox} testID="pinned-flame-name" accessible accessibilityRole="text" accessibilityLabel={name}>
      {width > 0 ? (
        <Text
          style={[styles.legendName, styles.twin, { width }]}
          onTextLayout={(event) => setLines(event.nativeEvent.lines)}
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
          testID="pinned-flame-twin"
        >
          {name}
        </Text>
      ) : null}
      {fits ? (
        <Svg width={width} height={size * 1.35} testID="pinned-flame-gradient">
          <Defs>
            <LinearGradient id="pin-flame" x1="0" y1="0" x2="1" y2="0.2">
              <Stop offset="0" stopColor={flame[0]} />
              <Stop offset="0.45" stopColor={flame[1]} />
              <Stop offset="1" stopColor={flame[2]} />
            </LinearGradient>
          </Defs>
          <SvgText x={0} y={size} fontSize={size} fontWeight="700" fill="url(#pin-flame)">{name}</SvgText>
        </Svg>
      ) : (
        <Text style={[styles.legendName, { color: flame[2] }]} testID="pinned-flame-text">{name}</Text>
      )}
    </View>
  );
}

export function PinnedMedalCard({ award, testID, trailing = null }: { award: PinnedMedalAward; testID?: string; trailing?: React.ReactNode }) {
  const material = stageMaterial(award);
  const legendary = material === "legendary";
  const look = MATERIAL_LOOKS[material] || MATERIAL_LOOKS.gold;
  const tone = MEDAL_TONES[material] || {};
  const acc = tone.base || look.rim;
  // Rahmen und Funken nur, solange die Karte im Fenster steht (Review #2742).
  const card = useRef<View>(null);
  const live = useMedalMotion(legendary, { ref: card });
  const [box, setBox] = useState({ width: 0, height: 0 });
  const ring = tone.ring || { base: look.rim, hot: look.light, spark: "#FFFFFF" };
  const flame = tone.flame || [look.light, look.accent || look.light, look.rim];
  return (
    <View
      ref={card}
      collapsable={false}
      style={[styles.card, legendary ? [styles.legendCard, { backgroundColor: `${ring.base}33`, shadowColor: ring.base }] : null]}
      onLayout={legendary ? (event) => setBox({ width: event.nativeEvent.layout.width, height: event.nativeEvent.layout.height }) : undefined}
      testID={testID}
    >
      {legendary && box.width ? <RingSpin width={box.width} height={box.height} live={live} ring={ring} /> : null}
      <View style={[styles.inner, legendary ? [styles.legendInner, { backgroundColor: "#140504" }] : { borderColor: `${acc}61`, backgroundColor: `${acc}12` }]}>
        {legendary ? (
          <View pointerEvents="none" style={StyleSheet.absoluteFill} testID={testID ? `${testID}-fire` : undefined}>
            <Svg width="100%" height="100%">
              <Defs>
                <RadialGradient id="pin-fire" cx="16%" cy="100%" r="60%">
                  <Stop offset="0" stopColor={look.rim} stopOpacity={0.34} />
                  <Stop offset="1" stopColor={look.rim} stopOpacity={0} />
                </RadialGradient>
              </Defs>
              <Ellipse cx="16%" cy="100%" rx="45%" ry="75%" fill="url(#pin-fire)" />
            </Svg>
            {EMBERS.map(([x, delay]) => <Ember key={x} x={x} delay={delay} live={live} color={look.light} glow={look.rim} />)}
          </View>
        ) : null}
        <MedalTap award={award} testID={testID ? `${testID}-medal` : undefined}>
          <Badge material={award.material} level={award.level} art={award.art} icon={award.icon || award.group_icon} size={legendary ? 64 : 48} animate {...sceneProps(award)} title={award.name} />
        </MedalTap>
        <View style={styles.text}>
          {/* Legendär trägt keinen Schriftzug (Fabian, 02.12.2026) - Rahmen, Glut und der Name in Flammen sagen es. */}
          {!legendary ? <Text style={[styles.stage, { color: medalTextColor(material) }]} testID={testID ? `${testID}-stage` : undefined}>{stageLabel(award)}</Text> : null}
          {legendary ? <FlameName name={award.name} flame={flame} /> : <Text style={styles.name}>{award.name}</Text>}
          {award.earned_at ? <Text style={styles.date} testID={testID ? `${testID}-date` : undefined}>{fullDay(award.earned_at)}</Text> : null}
        </View>
        {trailing}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderRadius: 4 },
  legendCard: { overflow: "hidden", padding: 1.5, shadowOpacity: 0.6, shadowRadius: 18, shadowOffset: { width: 0, height: 0 }, elevation: 6 },
  spin: { position: "absolute" },
  inner: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 10, paddingLeft: 8, paddingRight: 12, borderWidth: 1, borderRadius: 4, overflow: "hidden" },
  legendInner: { borderWidth: 0, borderRadius: 3, paddingVertical: 12, paddingLeft: 6, paddingRight: 10, gap: 10 },
  text: { flex: 1, minWidth: 0, gap: 2 },
  stage: { fontSize: typeScale.label, fontWeight: "900", textTransform: "uppercase", letterSpacing: 1.2 },
  name: { color: colors.white, fontSize: 14, fontWeight: "700" },
  legendName: { fontSize: 16, fontWeight: "700" },
  flameBox: { width: "100%" },
  twin: { position: "absolute", left: 0, top: 0, opacity: 0 },
  date: { color: "rgba(255,255,255,0.5)", fontSize: typeScale.label, fontWeight: "700", letterSpacing: 0.8, fontVariant: ["tabular-nums"] },
  ember: { position: "absolute", bottom: -4, width: 3, height: 3, borderRadius: 1.5, shadowOpacity: 1, shadowRadius: 4, shadowOffset: { width: 0, height: 0 } },
});

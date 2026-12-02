import React, { useEffect } from "react";
import Animated, { Easing, cancelAnimation, useAnimatedProps, useSharedValue, withRepeat, withTiming, type SharedValue } from "react-native-reanimated";
import { Circle, ClipPath, Defs, G, Line, LinearGradient, Path, Polygon, RadialGradient, Rect, Stop } from "react-native-svg";
import { COIN_FX, GEM_ENGRAVING, MEDAL_GEOMETRY, GEM_FACETS, GEM_FLASH_GROUPS, GEM_HUES, GEM_LOCKED, GEM_OUTLINE, GEM_SHADES, GEM_TABLE, MEDAL_TONES, RIVET_ANGLES } from "./badgeArt.generated";
import { Motif } from "./Motif";

// Erfolge neu, Stufe 4 (#2742): die Medaillen Holz bis Diamant in der App - dieselben Ebenen wie Medal.jsx im Web
// (Stufe 1, #2739), die Daten kommen aus dem Web (badgeArt.generated.ts):
//   Holz     Maserung                                Eisen    gebürstet, Nieten blitzen nacheinander
//   Bronze   Patina-Flecken, langsamer Glanz         Silber   Glanzlauf
//   Gold     Glanz und funkelnde Sterne              Platin   Lichtbögen in Vereinsblau kreisen um den Rand
//   Diamant  Brillant ohne runden Rahmen, Facetten blitzen, Prisma, das Motiv als Gravur im Stein
// Offene Stufen sind graue Silhouetten derselben Form mit Fortschrittsbogen. Keine Kerben am Rand (#2756).
// Bewegt wird nur mit Reanimated auf dem UI-Thread und nur über Deckkraft, Versatz eines Glanzbalkens und den Lauf eines
// Strichmusters - nie über Filter oder Unschärfe, nie über das Layout. `motion` sagt, wie viel: „none“ (still), „sheen“
// (unter 64 px nur der Glanz, wie im Web) oder „full“. Ob sich eine Medaille bewegen darf, entscheidet Badge.tsx.

export type MedalMotionLevel = "none" | "sheen" | "full";

const AnimatedG = Animated.createAnimatedComponent(G);
const AnimatedRect = Animated.createAnimatedComponent(Rect);
const AnimatedCircle = Animated.createAnimatedComponent(Circle);

// Läufe wie in badge.css (Vielfache von 240 ms): Glanz 5 s, Bronze 8 s, Gold 4,2 s, Diamant 3,6 s, Sterne 2,6 s,
// Nieten 4 s, Bögen 6 s und 14 s, Prisma 6 s, Facetten 3,1 s.
const STEP = 240;
export const MEDAL_LOOPS = Object.freeze({
  sheen: { normal: STEP * 21, slow: STEP * 33, gold: STEP * 17.5, gem: STEP * 15 } as Record<string, number>,
  glint: STEP * 11,
  glintStep: STEP * 3.5,
  rivet: STEP * 17,
  rivetStep: STEP * 2,
  orbit: STEP * 25,
  orbitBack: STEP * 58,
  prism: STEP * 25,
  facet: STEP * 13,
  facetStep: STEP * 4.3,
});

// Maße aus Medal.jsx (sync-badge-art, Review #2742) - nicht von Hand abgeschrieben.
const GEO = MEDAL_GEOMETRY;
const ORBIT_R = GEO.orbit;
const ORBIT_C = 2 * Math.PI * ORBIT_R;

/** Eine Schleife 0 → 1, solange `running` - sonst steht sie auf 0. Läuft auf dem UI-Thread. */
function useLoop(period: number, running: boolean): SharedValue<number> {
  const t = useSharedValue(0);
  useEffect(() => {
    if (!running) {
      cancelAnimation(t);
      t.set(0);
      return undefined;
    }
    t.set(0);
    t.set(withRepeat(withTiming(1, { duration: period, easing: Easing.linear }), -1, false));
    return () => cancelAnimation(t);
  }, [period, running, t]);
  return t;
}

function phase(t: number, offset: number): number {
  "worklet";
  const p = t - offset;
  return p - Math.floor(p);
}

/** Weich an, weich ab (wie --tls-ease-move). */
function easeMove(t: number): number {
  "worklet";
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

function between(p: number, from: number, to: number): number {
  "worklet";
  return Math.max(0, Math.min(1, (p - from) / (to - from)));
}

/** Glanzbalken: steht bis 55 %, läuft bis 85 % von links nach rechts durch, dann Pause (tls-badge-sheen). */
export function sheenX(p: number): number {
  "worklet";
  return -70 + 220 * easeMove(between(p, 0.55, 0.85));
}

/** Stern: unsichtbar bis 60 %, voll bei 75 %, aus bei 100 % (tls-badge-twinkle). */
export function glintOpacity(p: number): number {
  "worklet";
  if (p < 0.6) return 0;
  if (p < 0.75) return easeMove(between(p, 0.6, 0.75));
  return 1 - easeMove(between(p, 0.75, 1));
}

/** Niete: 0,55, kurz hell bei 88 % (tls-badge-rivet). */
export function rivetOpacity(p: number): number {
  "worklet";
  if (p < 0.8) return 0.55;
  if (p < 0.88) return 0.55 + 0.45 * easeMove(between(p, 0.8, 0.88));
  return 1 - 0.45 * easeMove(between(p, 0.88, 1));
}

/** Auf und ab: 0 → peak bei 50 % → 0. */
function pulse(p: number, peak: number, eased: boolean): number {
  "worklet";
  const up = p < 0.5 ? p / 0.5 : (1 - p) / 0.5;
  return peak * (eased ? easeMove(up) : up);
}

function starPath(x: number, y: number, r: number): string {
  // Vierzackiger Stern, ruhend um 45° gedreht und auf 0,75 verkleinert (wie .tls-badge__glint ohne Bewegung).
  const k = r * 0.22;
  const pts: string[] = [];
  for (let i = 0; i < 8; i += 1) {
    const angle = (Math.PI / 4) * i + Math.PI / 4 - Math.PI / 2;
    const radius = i % 2 === 0 ? r * 0.75 : k * 0.75 * Math.SQRT2;
    pts.push(`${(x + radius * Math.cos(angle)).toFixed(2)} ${(y + radius * Math.sin(angle)).toFixed(2)}`);
  }
  return `M${pts.join("L")}Z`;
}

function at(deg: number, r: number): [number, number] {
  const rad = (deg * Math.PI) / 180;
  return [50 + r * Math.cos(rad), 50 + r * Math.sin(rad)];
}

// Maserung und Bürstung als je ein Pfad (im Web ein Muster) - ein Knoten statt vieler, auf der Münze ausgeschnitten.
const GRAIN = Array.from({ length: 14 }, (_, i) => {
  const y = 3.5 + i * 7;
  return `M0 ${y} Q 25 ${y - 2.5} 50 ${y} T 100 ${y}`;
}).join(" ");
const BRUSHED = Array.from({ length: 50 }, (_, i) => `M0 ${0.5 + i * 2} H100`).join(" ");

/** Arc von oben im Uhrzeigersinn. */
export function arcPath(cx: number, cy: number, r: number, from: number, to: number): string {
  const polar = (deg: number): [number, number] => {
    const rad = ((deg - 90) * Math.PI) / 180;
    return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)];
  };
  const [sx, sy] = polar(from);
  const [ex, ey] = polar(to);
  const large = to - from > 180 ? 1 : 0;
  return `M ${sx.toFixed(2)} ${sy.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${ex.toFixed(2)} ${ey.toFixed(2)}`;
}

function parsePoints(points: string): Array<[number, number]> {
  return points.split(" ").map((pair) => pair.split(",").map(Number) as [number, number]);
}

/** Der Umriss des Steins (um die Mitte auf `scale` gebracht) bis zum Anteil `fraction` - der Fortschritt um den Brillanten. */
export function partialOutline(points: string, fraction: number, scale = 1.1): string {
  const pts = parsePoints(points).map(([x, y]) => [50 + (x - 50) * scale, 50 + (y - 50) * scale] as [number, number]);
  // Wie im Web beginnt der Bogen an der oberen Kante (zweiter Punkt) und läuft im Uhrzeigersinn.
  const ring = [...pts.slice(1), ...pts.slice(0, 1), pts[1]];
  const lengths = ring.slice(1).map(([x, y], i) => Math.hypot(x - ring[i][0], y - ring[i][1]));
  let left = lengths.reduce((sum, l) => sum + l, 0) * Math.max(0, Math.min(1, fraction));
  let d = `M ${ring[0][0].toFixed(2)} ${ring[0][1].toFixed(2)}`;
  for (let i = 0; i < lengths.length && left > 0; i += 1) {
    const step = Math.min(left, lengths[i]);
    const k = step / lengths[i];
    const [x0, y0] = ring[i];
    const [x1, y1] = ring[i + 1];
    d += ` L ${(x0 + (x1 - x0) * k).toFixed(2)} ${(y0 + (y1 - y0) * k).toFixed(2)}`;
    left -= step;
  }
  return d;
}

const BRAND = "#23AAE1";

function SheenGradient({ id }: { id: string }) {
  return (
    <LinearGradient id={`${id}-sheen`} x1="0" y1="0" x2="1" y2="0">
      <Stop offset="0" stopColor="#FFFFFF" stopOpacity={0} />
      <Stop offset="0.5" stopColor="#FFFFFF" stopOpacity={0.55} />
      <Stop offset="1" stopColor="#FFFFFF" stopOpacity={0} />
    </LinearGradient>
  );
}

/** Der Glanzbalken, der über die Medaille läuft - nur während der Bewegung da (im Web ohne Bewegung unsichtbar). */
function Sheen({ id, clip, period, width, opacity }: { id: string; clip: string; period: number; width: number; opacity: number }) {
  const t = useLoop(period, true);
  const props = useAnimatedProps(() => ({ x: sheenX(t.get()) }));
  return (
    <G clipPath={`url(#${clip})`} testID="medal-sheen">
      <G transform="rotate(22 50 50)">
        <AnimatedRect animatedProps={props} x={-70} y={-20} width={width} height={140} fill={`url(#${id}-sheen)`} opacity={opacity} />
      </G>
    </G>
  );
}

const COIN_GLINTS = GEO.coinGlints;
const GEM_GLINTS = GEO.gemGlints;

function Glint({ t, index, d }: { t: SharedValue<number>; index: number; d: string }) {
  const offset = (index * MEDAL_LOOPS.glintStep) / MEDAL_LOOPS.glint;
  const props = useAnimatedProps(() => ({ opacity: glintOpacity(phase(t.get(), offset)) }));
  return (
    <AnimatedG animatedProps={props} opacity={0}>
      <Path d={d} fill="#FFFFFF" />
    </AnimatedG>
  );
}

/** Funkelnde Sterne - ohne Bewegung stehen sie still und leuchten ruhig. */
function Glints({ spots, running }: { spots: Array<[number, number, number]>; running: boolean }) {
  const t = useLoop(MEDAL_LOOPS.glint, running);
  return (
    <G testID="medal-glints">
      {spots.map(([x, y, r], i) => (running
        ? <Glint key={i} t={t} index={i} d={starPath(x, y, r)} />
        : <Path key={i} d={starPath(x, y, r)} fill="#FFFFFF" opacity={0.85} />))}
    </G>
  );
}

function Rivet({ t, index, cx, cy }: { t: SharedValue<number>; index: number; cx: number; cy: number }) {
  const offset = (index * MEDAL_LOOPS.rivetStep) / MEDAL_LOOPS.rivet;
  const props = useAnimatedProps(() => ({ opacity: rivetOpacity(phase(t.get(), offset)) }));
  return <AnimatedCircle animatedProps={props} cx={cx} cy={cy} r={GEO.rivetSize} opacity={0.55} />;
}

/** Eisen: acht Nieten im Rand, die nacheinander aufblitzen. */
function Rivets({ running }: { running: boolean }) {
  const t = useLoop(MEDAL_LOOPS.rivet, running);
  return (
    <G fill="#EEF1F4" testID="medal-rivets">
      {RIVET_ANGLES.map((deg, i) => {
        const [cx, cy] = at(deg, GEO.rivetRadius);
        return running ? <Rivet key={deg} t={t} index={i} cx={cx} cy={cy} /> : <Circle key={deg} cx={cx} cy={cy} r={GEO.rivetSize} opacity={0.55} />;
      })}
    </G>
  );
}

/**
 * Platin: zwei Lichtbögen kreisen außen um den Rand - als laufendes Strichmuster auf einem Kreis (gleich aussehend wie
 * die Drehung im Web, aber ohne Drehung einer Ebene).
 */
function Orbits({ running }: { running: boolean }) {
  const fast = useLoop(MEDAL_LOOPS.orbit, running);
  const slow = useLoop(MEDAL_LOOPS.orbitBack, running);
  const fastProps = useAnimatedProps(() => ({ strokeDashoffset: -ORBIT_C * fast.get() }));
  const slowProps = useAnimatedProps(() => ({ strokeDashoffset: ORBIT_C * slow.get() }));
  const unit = ORBIT_C / 100;
  return (
    <G testID="medal-arcs">
      <AnimatedCircle animatedProps={fastProps} cx={50} cy={50} r={ORBIT_R} fill="none" stroke="#9FE3FF" strokeWidth={1.6} strokeLinecap="round" strokeDasharray={`${9 * unit} ${41 * unit}`} strokeDashoffset={0} />
      <AnimatedCircle animatedProps={slowProps} cx={50} cy={50} r={ORBIT_R} fill="none" stroke={BRAND} strokeWidth={1} strokeDasharray={`${3 * unit} ${22 * unit}`} strokeDashoffset={0} opacity={0.8} />
    </G>
  );
}

function CoinProgress({ progress }: { progress: number }) {
  if (!(progress > 0)) return null;
  return (
    <G testID="medal-progress">
      <Circle cx={50} cy={50} r={GEO.progress} fill="none" stroke="rgba(255,255,255,0.09)" strokeWidth={2.4} />
      <Path testID="badge-progress" d={arcPath(50, 50, GEO.progress, 0, Math.max(3.6, (progress / 100) * 359.9))} fill="none" stroke={BRAND} strokeWidth={2.6} strokeLinecap="round" />
    </G>
  );
}

type MedalProps = { id: string; material: string; locked: boolean; art: string; progress: number; motion: MedalMotionLevel; small?: boolean };

function CoinMedal({ id, material, locked, art, progress, motion }: MedalProps) {
  const tone = (locked ? MEDAL_TONES.locked : MEDAL_TONES[material]) || MEDAL_TONES.locked;
  const fx = locked ? {} : COIN_FX[material] || {};
  const light = tone.light || "#FFFFFF";
  const dark = tone.dark || "#000000";
  const full = motion === "full";
  const ink = locked ? tone.text || "#70757E" : light;
  return (
    <>
      <Defs>
        <LinearGradient id={`${id}-rim`} x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor={light} />
          <Stop offset="0.45" stopColor={tone.base || dark} />
          <Stop offset="1" stopColor={dark} />
        </LinearGradient>
        <RadialGradient id={`${id}-face`} cx="38%" cy="30%" r="85%">
          <Stop offset="0" stopColor={tone.base || dark} stopOpacity={0.55} />
          <Stop offset="0.55" stopColor="#121316" />
          <Stop offset="1" stopColor="#0B0C0E" />
        </RadialGradient>
        <ClipPath id={`${id}-coin`}><Circle cx={50} cy={50} r={GEO.rim} /></ClipPath>
        {fx.sheen && motion !== "none" ? <SheenGradient id={id} /> : null}
      </Defs>

      {fx.arcs ? <Orbits running={full} /> : null}

      <G testID="medal-body">
        <Circle cx={50} cy={50} r={GEO.rim} fill={`url(#${id}-rim)`} />
        {fx.texture === "grain" ? <Path testID="medal-grain" clipPath={`url(#${id}-coin)`} d={GRAIN} fill="none" stroke="#2A1507" strokeOpacity={0.38} strokeWidth={1.1} /> : null}
        {fx.texture === "brushed" ? <Path testID="medal-brushed" clipPath={`url(#${id}-coin)`} d={BRUSHED} fill="none" stroke="#FFFFFF" strokeOpacity={0.07} strokeWidth={0.6} /> : null}
        {fx.texture === "patina" ? (
          <G testID="medal-patina" fill="#4F8A76" opacity={0.35}>
            <Circle cx={20} cy={66} r={4} /><Circle cx={26} cy={74} r={2.4} /><Circle cx={80} cy={30} r={3} /><Circle cx={74} cy={22} r={1.8} />
          </G>
        ) : null}
        <Circle cx={50} cy={50} r={GEO.ring} fill="none" stroke={dark} strokeOpacity={0.9} strokeWidth={1.5} />
        <Circle cx={50} cy={50} r={GEO.face} fill={`url(#${id}-face)`} />
        <Circle cx={50} cy={50} r={GEO.face} fill="none" stroke={light} strokeOpacity={locked ? 0.12 : 0.35} strokeWidth={1} />
        <Path d="M17 37 A 35 35 0 0 1 83 37" fill="none" stroke="#FFFFFF" strokeOpacity={locked ? 0.05 : 0.28} strokeWidth={1.4} />
        {fx.rivets ? <Rivets running={full} /> : null}
        <G testID="badge-motif">
          <Motif art={art} x={29} y={29} size={42} color={ink} />
        </G>
        {fx.sheen && motion !== "none" ? (
          <Sheen id={id} clip={`${id}-coin`} period={MEDAL_LOOPS.sheen[fx.sheen] || MEDAL_LOOPS.sheen.normal} width={GEO.sheenWidth.coin} opacity={fx.sheen === "slow" ? 0.5 : 0.9} />
        ) : null}
        {fx.glints ? <Glints spots={COIN_GLINTS} running={full} /> : null}
      </G>

      {locked ? <CoinProgress progress={progress} /> : null}
    </>
  );
}

const GEM_HUES_TURNED = GEM_HUES.map((_, i) => GEM_HUES[(i + 3) % GEM_HUES.length]);

function Facet({ t, group, points }: { t: SharedValue<number>; group: number; points: string[] }) {
  const offset = (group * MEDAL_LOOPS.facetStep) / MEDAL_LOOPS.facet;
  const props = useAnimatedProps(() => ({ opacity: pulse(phase(t.get(), offset), 0.55, true) }));
  return (
    <AnimatedG animatedProps={props} opacity={0} fill="#FFFFFF">
      {points.map((p) => <Polygon key={p} points={p} />)}
    </AnimatedG>
  );
}

/** Diamant ab 64 px: das zweite Prisma blendet ein und aus, Facetten blitzen in drei Gruppen. */
function GemLight() {
  const prism = useLoop(MEDAL_LOOPS.prism, true);
  const facets = useLoop(MEDAL_LOOPS.facet, true);
  const turned = useAnimatedProps(() => ({ opacity: pulse(prism.get(), 0.3, false) }));
  return (
    <G testID="medal-gem-light">
      <AnimatedG animatedProps={turned} opacity={0}>
        {GEM_FACETS.map((points, i) => <Polygon key={points} points={points} fill={GEM_HUES_TURNED[i]} />)}
      </AnimatedG>
      {GEM_FLASH_GROUPS.map((group, g) => <Facet key={g} t={facets} group={g} points={group.map((i) => GEM_FACETS[i])} />)}
    </G>
  );
}

function GemMedal({ id, locked, art, progress, motion, small = false }: MedalProps) {
  if (locked) {
    return (
      <>
        <G testID="medal-body">
          {GEM_FACETS.map((points, i) => <Polygon key={points} points={points} fill={GEM_LOCKED[i]} />)}
          <Line x1={6} y1={34} x2={94} y2={34} stroke="rgba(255,255,255,0.1)" strokeWidth={1} />
          <Polygon points={GEM_OUTLINE} fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth={1.3} strokeLinejoin="round" />
          <G testID="badge-motif">
            <Motif art={art} x={36} y={33} size={28} strokeWidth={6} color={MEDAL_TONES.locked?.text || "#70757E"} />
          </G>
        </G>
        {progress > 0 ? (
          <G testID="medal-progress">
            <Path d={partialOutline(GEM_OUTLINE, 1)} fill="none" stroke="rgba(255,255,255,0.09)" strokeWidth={2.2} strokeLinejoin="round" />
            <Path testID="badge-progress" d={partialOutline(GEM_OUTLINE, Math.max(1, progress) / 100)} fill="none" stroke={BRAND} strokeWidth={2.4} strokeLinejoin="round" strokeLinecap="round" />
          </G>
        ) : null}
      </>
    );
  }
  const full = motion === "full";
  return (
    <>
      <Defs>
        {motion !== "none" ? <SheenGradient id={id} /> : null}
        <ClipPath id={`${id}-gem`}><Polygon points={GEM_OUTLINE} /></ClipPath>
      </Defs>
      <G testID="medal-body">
        {GEM_FACETS.map((points, i) => <Polygon key={points} points={points} fill={GEM_SHADES[i]} />)}
        {/* Ab 64 px: Prisma und Facettenblitze. Kleiner würden sie nur hinter dem Motiv flimmern. */}
        {!small ? (
          <G testID="medal-prism" opacity={0.3}>
            {GEM_FACETS.map((points, i) => <Polygon key={points} points={points} fill={GEM_HUES[i]} />)}
          </G>
        ) : null}
        {!small && full ? <GemLight /> : null}
        <Line x1={6} y1={34} x2={94} y2={34} stroke="#FFFFFF" strokeOpacity={0.9} strokeWidth={1} />
        <Polygon points={GEM_OUTLINE} fill="none" stroke="#FFFFFF" strokeOpacity={0.9} strokeWidth={1.3} strokeLinejoin="round" />
        {motion !== "none" ? <Sheen id={id} clip={`${id}-gem`} period={MEDAL_LOOPS.sheen.gem} width={GEO.sheenWidth.gem} opacity={1} /> : null}
        {/* Das Motiv sitzt im Stein: eine ruhige Tafel, darauf das Motiv als dunkle Gravur mit heller Kante. */}
        <Polygon testID="medal-gem-table" points={GEM_TABLE} fill={MEDAL_TONES.diamond?.base || "#B9F2FF"} fillOpacity={0.92} stroke="#FFFFFF" strokeOpacity={0.7} strokeWidth={0.8} strokeLinejoin="round" />
        <G testID="badge-motif">
          <Motif art={art} x={33.6} y={28.7} size={34} strokeWidth={5} color="#FFFFFF" opacity={0.6} />
          <Motif art={art} x={33} y={28} size={34} strokeWidth={5} color={GEM_ENGRAVING} />
        </G>
        <Glints spots={GEM_GLINTS} running={full} />
      </G>
    </>
  );
}

/** Die Ebenen einer Medaille (Holz bis Diamant) im 100er-Raster; das <Svg> drumherum baut Badge.tsx. */
export function MedalArt(props: MedalProps) {
  if (props.material === "diamond") return <GemMedal {...props} />;
  return <CoinMedal {...props} />;
}

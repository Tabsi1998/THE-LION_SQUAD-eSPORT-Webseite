import React, { useEffect, useId } from "react";
import Animated, { useAnimatedProps, useFrameCallback, useSharedValue, type SharedValue } from "react-native-reanimated";
import Svg, { Circle, ClipPath, Defs, Ellipse, G, Line, LinearGradient, Path, Polygon, Polyline, RadialGradient, Rect, Stop, TSpan, Text } from "react-native-svg";
import type { MedalMotionLevel } from "./Medal";
import { usePlaqueTap } from "./plaqueTap";
import { CRESTS, PLAQUES, SCENE_FAST_MS, SCENE_MOTIONS, SCENE_PARTS, SCENE_UID, SEAL, SECRETS, TAP_MOTIONS, type SceneMove, type SceneNode } from "./sceneArt.generated";
import { restState, sceneState, tapState } from "./sceneMotion";
import { type BadgeSceneProps, registerBadgeScene } from "./scenes";

// Erfolge neu, Stufe 4 Teil B (#2742): zeichnet Szenen und Wappen aus den Daten des Webs (sceneArt.generated.ts) mit
// react-native-svg - dieselben Ebenen wie SceneArt.jsx. Bewegte Teile („move“) laufen über eine Uhr je Medaille auf dem
// UI-Thread (useFrameCallback) und nur, solange Badge.tsx Bewegung erlaubt: „full“ alles, „sheen“ (unter 64 px) nur der
// Glanz, „none“ das Ruhebild wie im Web ohne .tls-badge--animate. Teil B1: die Wappen der legendären Erfolge, Teil B2: die
// Szenen der geheimen Erfolge und das Siegel der noch nicht gefundenen, Teil B3: die Blechplaketten (Negativ und Fun), deren
// Teile beim Antippen ihren Moment spielen („tap“, Zeit aus plaqueTap.ts).

const AnimatedG = Animated.createAnimatedComponent(G);

const ELEMENTS: Record<string, React.ComponentType<any>> = {
  g: G,
  path: Path,
  circle: Circle,
  rect: Rect,
  ellipse: Ellipse,
  polygon: Polygon,
  polyline: Polyline,
  line: Line,
  text: Text,
  tspan: TSpan,
  defs: Defs,
  linearGradient: LinearGradient,
  radialGradient: RadialGradient,
  stop: Stop,
  clipPath: ClipPath,
};

/** Was beim Zeichnen gilt: Kennung für Verläufe, Uhr, wie viel sich bewegt, und die Platzhalter im Band. */
type Ctx = {
  uid: string;
  clock: SharedValue<number>;
  level: MedalMotionLevel;
  slots: Record<string, SceneNode[]>;
  text: Record<string, string>;
  /** Zeit seit dem Antippen einer Plakette in ms (-1: nicht angetippt) - nur innerhalb von MedalTap. */
  tap?: SharedValue<number> | null;
};

function fill(value: unknown, ctx: Ctx): unknown {
  if (typeof value !== "string") return value;
  let out = value.includes(SCENE_UID) ? value.split(SCENE_UID).join(ctx.uid) : value;
  for (const [token, replacement] of Object.entries(ctx.text)) {
    if (out.includes(token)) out = out.split(token).join(replacement);
  }
  return out;
}

function propsOf(attrs: Record<string, unknown>, ctx: Ctx): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [name, value] of Object.entries(attrs)) out[name] = fill(value, ctx);
  return out;
}

function moves(level: MedalMotionLevel, kind: string): boolean {
  if (level === "full") return true;
  return level === "sheen" && kind === "sheen";
}

/** Ein bewegtes Teil: Deckkraft und Matrix je Bild aus sceneMotion.ts. */
function MovingG({ move, clock, children }: { move: SceneMove; clock: SharedValue<number>; children: React.ReactNode }) {
  const motion = SCENE_MOTIONS[move.kind];
  const animated = useAnimatedProps(() => {
    const state = sceneState(motion, move, clock.get());
    return { opacity: state.opacity, matrix: state.matrix };
  });
  return <AnimatedG animatedProps={animated}>{children}</AnimatedG>;
}

/** Ein Teil der Plakette, das beim Antippen seinen Moment spielt (tls-tp-… im Web). */
function TappedG({ move, tap, children }: { move: SceneMove; tap: SharedValue<number>; children: React.ReactNode }) {
  const motion = TAP_MOTIONS[move.kind];
  const animated = useAnimatedProps(() => {
    const state = tapState(motion, move, tap.get());
    return { opacity: state.opacity, matrix: state.matrix };
  });
  return <AnimatedG animatedProps={animated}>{children}</AnimatedG>;
}

function renderNodes(nodes: SceneNode[] | undefined, ctx: Ctx, path: string): React.ReactNode[] {
  if (!nodes) return [];
  return nodes.map((node, i) => renderNode(node, ctx, `${path}.${i}`));
}

function renderNode(node: SceneNode, ctx: Ctx, key: string): React.ReactNode {
  if (typeof node === "string") return fill(node, ctx) as string;
  if (node[0] === "@") return renderNode(SCENE_PARTS[node[1] as number], ctx, key);
  const [tag, attrs, children] = node as [string, Record<string, any>, SceneNode[] | undefined];
  if (tag === "mark-slot") return <G key={key}>{renderNodes(ctx.slots.mark, ctx, key)}</G>;
  if (tag === "move" || tag === "tap") {
    const move = attrs as SceneMove;
    const inner = renderNodes(children, ctx, key);
    const motion = SCENE_MOTIONS[move.kind];
    if (tag === "move" && motion && moves(ctx.level, move.kind)) {
      return <MovingG key={key} move={move} clock={ctx.clock}>{inner}</MovingG>;
    }
    const tapMotion = tag === "tap" ? TAP_MOTIONS[move.kind] : undefined;
    if (tapMotion && ctx.tap) return <TappedG key={key} move={move} tap={ctx.tap}>{inner}</TappedG>;
    const rest = tapMotion ? tapState(tapMotion, move, -1) : restState(tag === "move" ? motion : undefined, move);
    return <G key={key} opacity={rest.opacity} matrix={rest.matrix}>{inner}</G>;
  }
  const Element = ELEMENTS[tag];
  if (!Element) return null;
  return <Element key={key} {...propsOf(attrs, ctx)}>{children && children.length ? renderNodes(children, ctx, key) : undefined}</Element>;
}

/** Eine Uhr je Medaille: läuft nur, solange sich etwas bewegt (sonst steht sie und kostet nichts). */
function useSceneClock(running: boolean): SharedValue<number> {
  const clock = useSharedValue(0);
  const frame = useFrameCallback((info) => {
    "worklet";
    clock.set(info.timeSinceFirstFrame);
  }, false);
  useEffect(() => {
    frame.setActive(running);
    if (!running) clock.set(0);
    return () => frame.setActive(false);
  }, [running, frame, clock]);
  return clock;
}

/** Die Zeichen im Band je nachdem, welche Jahre bekannt sind - wie Mark({ year, awardYear }) im Web. */
function markFor(sceneId: string, year?: string | number | null, awardYear?: string | null): SceneNode[] {
  const marks = CRESTS[sceneId]?.mark || {};
  return marks[`${year ? "y" : ""}${awardYear ? "a" : ""}`] || marks[""] || [];
}

/** Gibt es zu dieser Kennung ein Wappen? */
export function hasCrest(sceneId?: string | null): boolean {
  return Boolean(sceneId && CRESTS[String(sceneId)]);
}

/** Alle Kennungen der Wappen. */
export function crestIds(): string[] {
  return Object.keys(CRESTS);
}

/** Legendär: das eigene Wappen mit Lichtring, Flammen, Kranz, Stein, Band und Zeichen - wie LegendMedal im Web. */
export function LegendCrest({ uid, sceneId, motion, year, awardYear }: BadgeSceneProps) {
  const crest = CRESTS[sceneId];
  const clock = useSceneClock(motion !== "none");
  if (!crest) return null;
  const ctx: Ctx = {
    uid,
    clock,
    level: motion,
    slots: { mark: markFor(sceneId, year, awardYear) },
    text: { "@Y@": year ? String(year) : "", "@A@": awardYear ? String(awardYear) : "" },
  };
  return <G testID={`crest-${sceneId}`}>{renderNodes(crest.medal, ctx, "c")}</G>;
}

/** Gibt es zu dieser Kennung eine geheime Szene? */
export function hasSecretScene(sceneId?: string | null): boolean {
  return Boolean(sceneId && SECRETS[String(sceneId)]);
}

/** Alle Kennungen der geheimen Szenen - nur für Tests (die Kennungen verraten nichts). */
export function secretSceneIds(): string[] {
  return Object.keys(SECRETS);
}

/** Geheim, gefunden: Runenring, dunkles Glas mit der eigenen Szene, Glanz und zwei Sterne - wie SecretMedal im Web. */
export function SecretScene({ uid, sceneId, motion }: BadgeSceneProps) {
  const secret = SECRETS[sceneId];
  const clock = useSceneClock(motion !== "none");
  if (!secret) return null;
  const ctx: Ctx = { uid, clock, level: motion, slots: {}, text: {} };
  return <G testID={`secret-scene-${sceneId}`}>{renderNodes(secret.medal, ctx, "s")}</G>;
}

/**
 * Geheim, noch nicht gefunden: das violette Wachssiegel mit Fragezeichen - ohne jeden Hinweis auf den Erfolg (SealMedal im
 * Web). Es ruht; nur angetippt kreisen ein paar Sekunden die Runen und das Fragezeichen pulsiert (Badge `awake`).
 */
export function SealArt({ uid, motion }: { uid: string; motion: MedalMotionLevel }) {
  const clock = useSceneClock(motion !== "none");
  const ctx: Ctx = { uid, clock, level: motion, slots: {}, text: {} };
  return <G testID="badge-seal">{renderNodes(SEAL, ctx, "w")}</G>;
}

/** Gibt es zu dieser Kennung eine Blechplakette (Negativ und Fun)? */
export function hasPlaque(sceneId?: string | null): boolean {
  return Boolean(sceneId && PLAQUES[String(sceneId)]);
}

/** Alle Kennungen der Plaketten. */
export function plaqueIds(): string[] {
  return Object.keys(PLAQUES);
}

/** Wie die Plakette beim Antippen wackelt (SHAKE_FRAMES im Web). */
export function plaqueShake(sceneId?: string | null): string | null {
  return sceneId ? PLAQUES[String(sceneId)]?.shake || null : null;
}

const tapEnds = new Map<string, number>();

// Der längste Moment beim Antippen (im Web TAP_MOMENT_SLOW = 4 × 420 ms, dort gegen scenes.css geprüft).
const TAP_MOMENT_MS = Math.max(...Object.values(TAP_MOTIONS).map((motion) => motion.ms));

/**
 * Wann der letzte Moment in der Plakette fertig ist (ms): der längste Moment plus die größte Verzögerung eines Teils - wie
 * tapMomentEnd im Web, sonst verschwinden Teile mitten im Auftritt.
 */
export function plaqueTapEnd(sceneId: string): number {
  const cached = tapEnds.get(sceneId);
  if (cached !== undefined) return cached;
  let delay = 0;
  const walk = (nodes: SceneNode[] | undefined) => {
    for (const node of nodes || []) {
      if (typeof node === "string") continue;
      if (node[0] === "@") {
        walk([SCENE_PARTS[node[1] as number]]);
        continue;
      }
      const [tag, attrs, children] = node as [string, Record<string, any>, SceneNode[] | undefined];
      if (tag === "tap") delay = Math.max(delay, Number(attrs.w) || 0);
      walk(children);
    }
  };
  walk(PLAQUES[sceneId]?.medal);
  const end = TAP_MOMENT_MS + delay * SCENE_FAST_MS;
  tapEnds.set(sceneId, end);
  return end;
}

/**
 * Negativ und Fun: die verbeulte Blechplakette mit Klebeband, Nieten und der eigenen Szene im dunklen Feld - wie PlaqueMedal
 * im Web. In Ruhe bewegt sich die Szene wie die anderen; angetippt (innerhalb von MedalTap) spielen ihre Teile den Moment.
 */
export function PlaqueScene({ uid, sceneId, motion }: BadgeSceneProps) {
  const plaque = PLAQUES[sceneId];
  const clock = useSceneClock(motion !== "none");
  const tap = usePlaqueTap();
  if (!plaque) return null;
  const ctx: Ctx = { uid, clock, level: motion, slots: {}, text: {}, tap };
  return <G testID={`plaque-${sceneId}`}>{renderNodes(plaque.medal, ctx, "p")}</G>;
}

/** Nur das Wappen (ohne Rahmen) - für das Tuch der Banner in der Verleihung, wie CrestEmblem im Web. Still. */
export function CrestEmblem({ sceneId, size = 36 }: { sceneId?: string | null; size?: number }) {
  const uid = `crest${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const clock = useSharedValue(0);
  const crest = sceneId ? CRESTS[String(sceneId)] : undefined;
  if (!crest) return null;
  const ctx: Ctx = { uid, clock, level: "none", slots: {}, text: {} };
  return (
    <Svg viewBox={crest.emblem.viewBox} width={size} height={size} accessible={false} testID="crest-emblem">
      {renderNodes(crest.emblem.nodes, ctx, "e")}
    </Svg>
  );
}

// Jedes Wappen, jede geheime Szene und jede Plakette meldet sich im Register an (scenes.ts) - Badge.tsx findet es über die neutrale Kennung.
for (const id of Object.keys(CRESTS)) registerBadgeScene("legendary", id, LegendCrest);
for (const id of Object.keys(SECRETS)) registerBadgeScene("secret", id, SecretScene);
for (const id of Object.keys(PLAQUES)) registerBadgeScene("negative", id, PlaqueScene);

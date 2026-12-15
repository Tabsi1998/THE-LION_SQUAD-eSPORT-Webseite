import React, { useEffect, useId } from "react";
import Animated, { useAnimatedProps, useFrameCallback, useSharedValue, type SharedValue } from "react-native-reanimated";
import Svg, { Circle, ClipPath, Defs, Ellipse, G, Line, LinearGradient, Path, Polygon, Polyline, RadialGradient, Rect, Stop, TSpan, Text } from "react-native-svg";
import type { MedalMotionLevel } from "./Medal";
import { CRESTS, SCENE_MOTIONS, SCENE_PARTS, SCENE_UID, SEAL, SECRETS, type SceneMove, type SceneNode } from "./sceneArt.generated";
import { restState, sceneState } from "./sceneMotion";
import { type BadgeSceneProps, registerBadgeScene } from "./scenes";

// Erfolge neu, Stufe 4 Teil B (#2742): zeichnet Szenen und Wappen aus den Daten des Webs (sceneArt.generated.ts) mit
// react-native-svg - dieselben Ebenen wie SceneArt.jsx. Bewegte Teile („move“) laufen über eine Uhr je Medaille auf dem
// UI-Thread (useFrameCallback) und nur, solange Badge.tsx Bewegung erlaubt: „full“ alles, „sheen“ (unter 64 px) nur der
// Glanz, „none“ das Ruhebild wie im Web ohne .tls-badge--animate. Teil B1: die Wappen der legendären Erfolge, Teil B2: die
// Szenen der geheimen Erfolge und das Siegel der noch nicht gefundenen.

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
    const rest = restState(tag === "move" ? motion : undefined, move);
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

// Jedes Wappen und jede geheime Szene meldet sich im Register an (scenes.ts) - Badge.tsx findet es über die neutrale Kennung.
for (const id of Object.keys(CRESTS)) registerBadgeScene("legendary", id, LegendCrest);
for (const id of Object.keys(SECRETS)) registerBadgeScene("secret", id, SecretScene);

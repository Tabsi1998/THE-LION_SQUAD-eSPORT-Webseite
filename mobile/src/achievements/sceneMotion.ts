import type { PlaqueShake, SceneMotion, SceneMove, SceneTrack, SceneValue, TapMotion } from "./sceneArt.generated";
import { SCENE_FAST_MS, SCENE_STEP_MS } from "./sceneArt.generated";

// Erfolge neu, Stufe 4 Teil B (#2742): die Bewegungen der Szenen und Wappen - dieselben Stationen, Dauern und Verläufe
// wie scenes.css im Web (sceneArt.generated.ts, aus dem Web erzeugt). Alles reine Rechnung, damit sie auf dem UI-Thread
// (Reanimated-Worklet) und im Test gleich läuft. Bewegt werden nur Deckkraft und eine Matrix (Verschieben, Drehen,
// Skalieren um die Mitte des Teils bzw. den Drehpunkt aus dem Web) - nie Filter oder das Layout.

/** Was ein bewegtes Teil gerade zeigt: Deckkraft und Matrix [a b c d e f] (wie SVG matrix(…)). */
export type SceneState = { opacity: number; matrix: number[] };

const IDENTITY = [1, 0, 0, 1, 0, 0];

function value(v: SceneValue, vars: Record<string, number> | undefined): number {
  "worklet";
  if (typeof v === "number") return v;
  const given = vars ? vars[v[1]] : undefined;
  return (given === undefined ? v[2] : given) * v[3];
}

/** cubic-bezier(x1, y1, x2, y2) wie in CSS: zu t (Zeit) das y suchen. */
export function bezier(t: number, x1: number, y1: number, x2: number, y2: number): number {
  "worklet";
  if (t <= 0) return 0;
  if (t >= 1) return 1;
  const cx = 3 * x1;
  const bx = 3 * (x2 - x1) - cx;
  const ax = 1 - cx - bx;
  const cy = 3 * y1;
  const by = 3 * (y2 - y1) - cy;
  const ay = 1 - cy - by;
  // Newton, dann Halbieren, falls die Steigung zu flach ist.
  let u = t;
  for (let i = 0; i < 8; i += 1) {
    const x = ((ax * u + bx) * u + cx) * u - t;
    const dx = (3 * ax * u + 2 * bx) * u + cx;
    if (Math.abs(x) < 1e-5) break;
    if (Math.abs(dx) < 1e-6) break;
    u -= x / dx;
  }
  if (u < 0 || u > 1 || Math.abs(((ax * u + bx) * u + cx) * u - t) > 1e-4) {
    let lo = 0;
    let hi = 1;
    u = t;
    for (let i = 0; i < 30; i += 1) {
      const x = ((ax * u + bx) * u + cx) * u;
      if (Math.abs(x - t) < 1e-5) break;
      if (x < t) lo = u;
      else hi = u;
      u = (lo + hi) / 2;
    }
  }
  return ((ay * u + by) * u + cy) * u;
}

function ease(motion: SceneMotion, t: number): number {
  "worklet";
  const e = motion.ease;
  if (e === "linear") return t;
  if (e[0] === "steps") {
    const n = e[1] as number;
    return Math.min(1, Math.floor(t * n) / n);
  }
  return bezier(t, e[0] as number, e[1] as number, e[2] as number, e[3] as number);
}

/** Wert einer Eigenschaft bei Fortschritt p (0–1) - der Verlauf gilt je Abschnitt zwischen zwei Stationen, wie in CSS. */
export function sample(track: SceneTrack, p: number, motion: SceneMotion, vars?: Record<string, number>): number {
  "worklet";
  if (p <= track[0][0]) return value(track[0][1], vars);
  for (let i = 1; i < track.length; i += 1) {
    const [at, to] = track[i];
    if (p <= at) {
      const [from, start] = track[i - 1];
      const a = value(start, vars);
      const b = value(to, vars);
      const span = at - from;
      const local = span > 0 ? (p - from) / span : 1;
      return a + (b - a) * ease(motion, local);
    }
  }
  return value(track[track.length - 1][1], vars);
}

/** Drehpunkt des Teils: eigener aus dem Web (origin) oder die Mitte seiner Fläche (transform-box: fill-box). */
export function originOf(motion: SceneMotion | undefined, move: SceneMove): [number, number] {
  "worklet";
  if (move.origin && move.origin.length >= 2) return [move.origin[0], move.origin[1]];
  const box = move.box;
  if (!box) return [0, 0];
  const fx = motion && motion.at ? motion.at[0] : 0.5;
  const fy = motion && motion.at ? motion.at[1] : 0.5;
  return [box[0] - box[2] / 2 + fx * box[2], box[1] - box[3] / 2 + fy * box[3]];
}

/** Matrix aus Verschieben, Drehen (Grad) und Skalieren um (ox|oy) - wie CSS „translate() rotate() scale()“. */
export function matrixOf(ox: number, oy: number, tx: number, ty: number, r: number, sx: number, sy: number): number[] {
  "worklet";
  if (tx === 0 && ty === 0 && r === 0 && sx === 1 && sy === 1) return IDENTITY;
  const rad = (r * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const a = cos * sx;
  const b = sin * sx;
  const c = -sin * sy;
  const d = cos * sy;
  return [a, b, c, d, ox + tx - (a * ox + c * oy), oy + ty - (b * ox + d * oy)];
}

type Frame = { o?: SceneValue; tx?: SceneValue; ty?: SceneValue; r?: SceneValue; sx?: SceneValue; sy?: SceneValue };

function stateOf(frame: Frame, origin: [number, number], vars: Record<string, number> | undefined): SceneState {
  "worklet";
  const get = (v: SceneValue | undefined, fallback: number) => (v === undefined ? fallback : value(v, vars));
  return {
    opacity: get(frame.o, 1),
    matrix: matrixOf(origin[0], origin[1], get(frame.tx, 0), get(frame.ty, 0), get(frame.r, 0), get(frame.sx, 1), get(frame.sy, 1)),
  };
}

/** Das Ruhebild ohne Bewegung (z. B. Sterne halb hell, Funken unsichtbar) - wie die stillen Regeln in scenes.css. */
export function restState(motion: SceneMotion | undefined, move: SceneMove): SceneState {
  "worklet";
  if (!motion || !motion.rest) return { opacity: 1, matrix: IDENTITY };
  return stateOf(motion.rest, originOf(motion, move), move.vars);
}

/**
 * Das Teil zur Zeit `ms` seit dem Start: Dauer und Verzögerung sind Vielfache von 240 ms (`d`, `w` am Teil, sonst die
 * Vorgabe aus scenes.css). Vor einer positiven Verzögerung steht das Ruhebild; „alternate“ läuft jede zweite Runde
 * rückwärts.
 */
export function sceneState(motion: SceneMotion, move: SceneMove, ms: number): SceneState {
  "worklet";
  const duration = (move.d !== undefined ? move.d : motion.d) * SCENE_STEP_MS;
  const delay = (move.w || 0) * SCENE_STEP_MS;
  const elapsed = ms - delay;
  if (elapsed < 0 || duration <= 0) return restState(motion, move);
  const runs = elapsed / duration;
  const round = Math.floor(runs);
  let p = runs - round;
  if (motion.alt && round % 2 === 1) p = 1 - p;
  const origin = originOf(motion, move);
  const vars = move.vars;
  const rest = motion.rest || {};
  const t = motion.tracks;
  const at = (key: "o" | "tx" | "ty" | "r" | "sx" | "sy", fallback: number): number => {
    const track = t[key];
    if (track) return sample(track, p, motion, vars);
    // Bewegt die Animation transform, gilt das Ruhebild für transform nicht (wie in CSS); Deckkraft bleibt ihr Ruhewert.
    if (key === "o" || !motion.tf) {
      const still = rest[key];
      return still === undefined ? fallback : value(still, vars);
    }
    return fallback;
  };
  return {
    opacity: at("o", 1),
    matrix: matrixOf(origin[0], origin[1], at("tx", 0), at("ty", 0), at("r", 0), at("sx", 1), at("sy", 1)),
  };
}

// ------------------------------------------------------------------ Antippen einer Plakette (Teil B3)

const LINEAR = { ease: "linear" } as unknown as SceneMotion;

/**
 * Ein Teil der Plakette `ms` nach dem Antippen (tls-tp-… in scenes.css): läuft einmal, mit Verzögerung `w` in Vielfachen
 * von 150 ms; davor steht der erste, danach der letzte Stand („both“). `ms < 0` heißt: nicht angetippt - dann das Ruhebild
 * (Teile, die nur beim Antippen auftauchen, sind unsichtbar).
 */
export function tapState(motion: TapMotion, move: SceneMove, ms: number): SceneState {
  "worklet";
  const origin = originOf(undefined, move);
  if (ms < 0) return stateOf(motion.rest || {}, origin, move.vars);
  const elapsed = ms - (move.w || 0) * SCENE_FAST_MS;
  const p = motion.ms > 0 ? Math.max(0, Math.min(1, elapsed / motion.ms)) : 1;
  const as = motion as unknown as SceneMotion;
  const rest = motion.rest || {};
  const t = motion.tracks;
  const at = (key: "o" | "tx" | "ty" | "r" | "sx" | "sy", fallback: number): number => {
    const track = t[key];
    if (track) return sample(track, p, as, move.vars);
    if (key === "o" || !motion.tf) {
      const still = rest[key];
      return still === undefined ? fallback : value(still, move.vars);
    }
    return fallback;
  };
  return {
    opacity: at("o", 1),
    matrix: matrixOf(origin[0], origin[1], at("tx", 0), at("ty", 0), at("r", 0), at("sx", 1), at("sy", 1)),
  };
}

/** Das Wackeln der ganzen Plakette bei Fortschritt p (0–1, schon mit Verlauf): Versatz in px, Drehung, Maßstab. */
export function shakeAt(shake: PlaqueShake, p: number): { x: number; y: number; r: number; s: number } {
  "worklet";
  const get = (key: "tx" | "ty" | "r" | "sx", fallback: number) => {
    const track = shake.tracks[key];
    return track ? sample(track, p, LINEAR) : fallback;
  };
  return { x: get("tx", 0), y: get("ty", 0), r: get("r", 0), s: get("sx", 1) };
}

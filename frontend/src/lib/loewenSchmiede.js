// Löwen-Rang neu (#2755, Entwurf docs/entwicklung/loewen-rang-2755.md): der Rang-Aufstieg mit Schmieden.
// Reine Rechnung ohne DOM: Dauer, Phasen und was zu einem Zeitpunkt t (0 … 1) auf der Bühne zu sehen ist. Die Bühne
// (components/tls/LoewenSchmiede.jsx) schreibt die Werte nur noch als transform und opacity in ihre Ebenen.
// Die App übernimmt dieselben Werte später (eigenes Paket).

/** Dauer des Aufstiegs in ms: 1500 + Rang × 182 (Rang 2 = 1864 … Rang 12 = 3684). */
export function forgeDuration(rank) {
  return 1500 + Math.max(2, Math.min(12, Math.floor(Number(rank) || 2))) * 182;
}
/** Mit „Bewegung reduzieren“: nur eine Überblendung alt → neu. */
export const CALM_DURATION = 400;

/** Phasen als Anteil der Dauer. Ab Rang 9 kommt vor dem Höhepunkt ein Anhalten dazu (aus der restlichen Zeit genommen). */
export const FORGE_PHASES = Object.freeze({
  pre: [0, 0.36], hold: [0.36, 0.42], peak: [0.36, 0.62], reveal: [0.62, 0.84], after: [0.84, 1],
});
/** Ab welchem Rang was dazukommt. */
export const FORGE_FROM = Object.freeze({ sparks: 4, shock: 7, hold: 9, rays: 9, letters: 12 });
export const SPARK_COUNT = 22;

const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const seg = (t, a, b) => clamp((t - a) / (b - a));
const easeOut = (x) => 1 - (1 - x) ** 3;
const easeIn = (x) => x * x * x;
/** Feder der Enthüllung: kurz zu groß, dann zurück. */
export const spring = (x) => 1 - Math.exp(-6 * x) * Math.cos(9 * x);

/** Wo die 22 Funken starten: Winkel, Abstand und Start (fest, damit jeder Aufstieg gleich aussieht). */
export const SPARKS = Object.freeze(Array.from({ length: SPARK_COUNT }, (_, i) => ({
  a: (i / SPARK_COUNT) * Math.PI * 2 + (i % 3) * 0.3,
  d: 0.9 + ((i * 37) % 11) / 10,
  s: 0.6 + ((i * 53) % 7) / 10,
})));

/** Zeit nach dem Anhalten: ab Rang 9 steht zwischen 0,36 und 0,42 alles still, danach läuft es schneller nach. */
export function holdTime(t, rank) {
  const [a, b] = FORGE_PHASES.hold;
  if (rank < FORGE_FROM.hold || t <= a) return t;
  if (t < b) return a;
  return a + ((t - b) * (1 - a)) / (1 - b);
}

/**
 * Was zum Zeitpunkt `t` (0 … 1) zu sehen ist. `renderer` ist "webgl" (Shader schmiedet), "css" (alt blitzt weg, neu
 * rastet ein) oder "calm" (400 ms Überblendung). `seconds` treibt nur das Rütteln und das Flackern des Glühens.
 * Alle Werte sind Zahlen; Opazitäten 0 … 1, Skalierungen als Faktor, Verschiebungen in px.
 */
export function forgeFrame(t, rank, { renderer = "webgl", seconds = 0, box = 200, letters = 0 } = {}) {
  const x = clamp(t);
  if (renderer === "calm") {
    return {
      calm: true, old: 1 - x, fresh: x, gl: 0, forge: 0, kicker: x, meta: x, button: x,
      letters: Array.from({ length: letters }, () => ({ opacity: x, y: 0 })),
    };
  }
  const tt = holdTime(x, rank);
  const holding = rank >= FORGE_FROM.hold && x > FORGE_PHASES.hold[0] && x < FORGE_PHASES.hold[1];
  const pre = seg(tt, ...FORGE_PHASES.pre);
  const forge = seg(tt, FORGE_PHASES.peak[0] + 0.02, FORGE_PHASES.peak[1]);
  const rev = seg(tt, ...FORGE_PHASES.reveal);
  const aft = seg(tt, ...FORGE_PHASES.after);

  // Vorspannung: Kamera fährt heran (1 → 1,14), Glühen steigt; zur Enthüllung zurück, dann federt der Rahmen nach.
  const zoom = 1 + 0.14 * easeOut(pre) - 0.14 * easeOut(seg(tt, FORGE_PHASES.peak[1] - 0.04, FORGE_PHASES.reveal[0] + 0.06));
  const settle = rev > 0 ? 0.94 + 0.06 * spring(rev) : 1;
  const shake = rank >= FORGE_FROM.shock && forge > 0.55 && forge < 0.8 ? Math.sin(seconds * 90) * 3 * (1 - (forge - 0.55) / 0.25) : 0;
  const sparks = SPARKS.map((p) => {
    if (rank < FORGE_FROM.sparks) return { opacity: 0, x: 0, y: 0, scale: 1 };
    const local = seg(pre, (p.s - 0.6) * 0.5, 1);
    const rad = box * 0.95 * p.d * (1 - easeIn(local)) + box * 0.38;
    const a = p.a + local * 1.4;
    return {
      opacity: local > 0 && forge < 0.1 ? Math.sin(local * Math.PI) * 0.95 : 0,
      x: Math.cos(a) * rad, y: Math.sin(a) * rad, scale: 0.6 + local,
    };
  });
  const ringX = seg(tt, FORGE_PHASES.peak[0], FORGE_PHASES.peak[0] + 0.16);
  const shockX = seg(tt, FORGE_PHASES.peak[1] - 0.05, FORGE_PHASES.peak[1] + 0.1);
  const rayX = seg(tt, FORGE_PHASES.peak[1] - 0.06, 1);
  const sheen = seg(aft, 0, 0.7);
  const frame = {
    calm: false,
    holding,
    cam: { x: shake, y: shake * 0.4, scale: zoom * settle },
    dim: 0.12 + 0.35 * easeIn(pre) * (1 - aft * 0.6),
    glow: easeIn(pre) * 0.55 * (1 - forge) + (holding ? 0.3 : 0),
    glowScale: 0.7 + 0.3 * pre + Math.sin(seconds * 14) * 0.02 * pre,
    sparks,
    ring: ringX > 0 ? (1 - ringX) * 0.95 : 0,
    ringScale: 0.55 + ringX * 0.95,
    shock: rank >= FORGE_FROM.shock && shockX > 0 ? (1 - shockX) * 0.9 : 0,
    shockScale: 0.8 + shockX * 1.9,
    rays: rank >= FORGE_FROM.rays ? Math.sin(rayX * Math.PI) * 0.55 : 0,
    rayTurn: rayX * 18,
    rayScale: 0.85 + rayX * 0.25,
    forge,
    kicker: easeOut(seg(rev, 0, 0.35)),
    meta: easeOut(seg(rev, 0.45, 0.85)),
    sheen: sheen > 0 && sheen < 1 ? Math.sin(sheen * Math.PI) : 0,
    sheenAt: -120 + sheen * 240,
    button: easeOut(seg(aft, 0.55, 1)),
    letters: Array.from({ length: letters }, (_, i) => {
      // Beim Löwenkönig kommt der Name Buchstabe für Buchstabe (je 25 % der Phase, versetzt), sonst als Ganzes.
      const one = rank >= FORGE_FROM.letters ? seg(rev, 0.1 + i * (0.6 / letters), 0.1 + i * (0.6 / letters) + 0.25) : seg(rev, 0.12, 0.55);
      return { opacity: easeOut(one), y: (1 - easeOut(one)) * 14 };
    }),
  };
  if (renderer === "webgl") {
    // Der Shader schmiedet zwischen 0,38 und 0,62; davor steht der alte Rahmen, danach der neue als Bild.
    frame.gl = forge > 0 && rev < 1 ? 1 : 0;
    frame.old = forge > 0 ? 0 : 1;
    frame.fresh = rev >= 1 || (forge >= 1 && rev > 0) ? 1 : 0;
    frame.oldScale = 1;
    frame.freshScale = 1;
    frame.progress = easeOut(forge);
  } else {
    // Ohne WebGL: der alte Rahmen blitzt weg (1 → 1,08), der neue rastet ein (1,12 → 1).
    frame.gl = 0;
    frame.old = 1 - seg(forge, 0, 0.35);
    frame.oldScale = 1 + 0.08 * seg(forge, 0, 0.35);
    frame.fresh = seg(forge, 0.25, 0.7);
    frame.freshScale = 1.12 - 0.12 * easeOut(seg(forge, 0.25, 0.9));
    frame.progress = 0;
  }
  return frame;
}

/** Welcher Weg läuft: „Bewegung reduzieren“ → calm, sonst WebGL, wenn es geht, und sonst der CSS-Wechsel. */
export function forgeRenderer({ reduced = false, webgl = true } = {}) {
  if (reduced) return "calm";
  return webgl ? "webgl" : "css";
}

/** "#RRGGBB" → [r, g, b] als 0 … 1 für den Shader. */
export function hexToRgb(hex) {
  const parts = String(hex || "").replace("#", "").match(/\w\w/g) || ["ff", "ff", "ff"];
  return parts.slice(0, 3).map((value) => parseInt(value, 16) / 255);
}

/** Relativer Kontrast zweier Farben (WCAG), für den Test der Rangfarben mit dunkler Ziffer. */
export function contrast(a, b) {
  const lum = (hex) => {
    const [r, g, bl] = hexToRgb(hex).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

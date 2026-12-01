import { MOTION, motionAllowed } from "@/lib/motion";
import { playMedalBurst } from "../medalBurst";
import { sceneFor } from "./index";
import "../medal-burst.css";

// Erfolge neu, Stufe 3 (#2741): Antippen einer geheimen oder legendären Medaille spielt ihre eigene kleine Szene - wie
// burst() in der abgenommenen Demo. Die Ebene liegt fest unter <body> (Portal), über jeder Karte, nichts wird am Rand
// abgeschnitten. Legendär reicht doppelt so weit wie Geheim (Teilchen und Bilder), mit mehr Teilchen und etwas länger.
// Bewegt wird nur über transform und opacity (Web Animations API und scenes.css). Bei „Bewegung reduzieren“ passiert
// nichts - keine Ebene, keine Bewegung der Medaille.

const css = (values) => `cubic-bezier(${values.join(", ")})`;
const EASE = css(MOTION.ease);
const FALLING = new Set(["coin", "confetti", "chip", "shard", "flake", "feather", "page", "bean", "leaf", "pixel"]);
const RISING = new Set(["ember", "wisp", "bubble", "heart"]);
const LIFT = [{ transform: "none" }, { transform: "translateY(-12px) scale(1.12)", offset: 0.35 }, { transform: "none" }];

// Wie weit die Teilchen fliegen (Faktor auf 126 px) und wie viele es sind - Legendär doppelt so weit.
export const REACH = Object.freeze({ secret: 0.9, legendary: 1.8 });
const MORE = { secret: 1, legendary: 1.6 };
const SLOW = { secret: 1, legendary: 1.5 };

const running = new WeakSet();

function add(layer, tag, className, vars = {}) {
  const el = layer.ownerDocument.createElement(tag);
  el.className = className;
  for (const [key, value] of Object.entries(vars)) el.style.setProperty(key, String(value));
  layer.appendChild(el);
  return el;
}

function particle(layer, type, i, n, size, color, rng, { spread = null, slow = 1 } = {}) {
  const el = add(layer, "i", `tls-medal-burst__pt tls-medal-burst__pt--${type}`, { "--c": color });
  const from = spread ? (spread[0] * Math.PI) / 180 : 0;
  const span = spread ? ((spread[1] - spread[0]) * Math.PI) / 180 : Math.PI * 2;
  const angle = from + (i / n) * span + (rng() - 0.5) * (spread ? 0.2 : 0.5);
  const distance = size * (0.5 + rng() * 0.7);
  const x = Math.cos(angle) * distance;
  const y = Math.sin(angle) * distance;
  const spin = (rng() * 2 - 1) * 540;
  const drift = FALLING.has(type) ? size * 0.35 : RISING.has(type) ? -size * 0.45 : 0;
  const streak = type === "streak";
  const base = streak ? `rotate(${angle}rad) ` : "";
  const duration = MOTION.slow * (1.7 + rng() * 1.7 + (RISING.has(type) ? 1.7 : 0)) * slow;
  const frames = [
    { transform: `${base}translate(0px, 0px) rotate(0deg) scale(${streak ? 0.4 : 1})`, opacity: 1 },
    { transform: streak ? `${base}translate(${distance}px, 0px) scale(1.2)` : `translate(${x}px, ${y}px) rotate(${spin * 0.6}deg) scale(1)`, opacity: 1, offset: 0.55 },
    { transform: streak ? `${base}translate(${distance * 1.3}px, 0px) scale(0.2)` : `translate(${x * 1.1}px, ${y + drift}px) rotate(${spin}deg) scale(0.3)`, opacity: 0 },
  ];
  const delay = rng() * MOTION.fast;
  if (typeof el.animate === "function") {
    const run = el.animate(frames, { duration, delay, easing: EASE, fill: "forwards" });
    run.onfinish = () => el.remove();
  }
  return duration + delay;
}

/**
 * Die Szene einer geheimen oder legendären Medaille abspielen. `target` ist die Medaille (<svg>) oder ein Element, das sie
 * enthält, `key` der Gruppen-Code. Gibt die Ebene zurück - oder null (keine Szene, „Bewegung reduzieren“, läuft schon).
 */
export function playSceneBurst(target, key, { material = null, doc = typeof document === "undefined" ? null : document, win = typeof window === "undefined" ? null : window, rng = Math.random } = {}) {
  const scene = sceneFor(key, material);
  if (!scene || !target || !doc?.body) return null;
  const medal = target.matches?.("svg") ? target : target.querySelector?.("svg") || target;
  if (running.has(medal)) return null;
  if (!motionAllowed(win)) return null;
  const kind = scene.kind === "legendary" ? "legendary" : "secret";
  const burst = scene.burst || {};
  const colors = burst.colors?.length ? burst.colors : ["#ffffff"];
  const box = medal.getBoundingClientRect();
  const layer = doc.createElement("div");
  layer.className = "tls-medal-burst tls-scene-burst";
  layer.setAttribute("aria-hidden", "true");
  layer.dataset.scene = scene.code;
  layer.dataset.kind = kind;
  layer.style.left = `${box.left + box.width / 2}px`;
  layer.style.top = `${box.top + box.height / 2}px`;
  layer.style.setProperty("--s", String(Math.max(0.6, Math.min(1.6, (box.width || 120) / 120))));
  layer.style.setProperty("--c", colors[0]);
  layer.style.setProperty("--cl", colors[1] || colors[0]);
  doc.body.appendChild(layer);
  running.add(medal);

  medal.animate?.(LIFT, { duration: MOTION.slow * (kind === "legendary" ? 2 : 1.7), easing: EASE });
  const glow = add(layer, "i", "tls-medal-burst__glow");
  if (kind === "legendary") glow.style.scale = "2";
  // Eigene Bilder der Szene - bei Legendär doppelt so groß und weit (Faktor --k auf der Hülle).
  const fxBox = add(layer, "span", "tls-scene-burst__fx", { "--k": kind === "legendary" ? 2 : 1 });
  let fxEnd = 0;
  for (const item of burst.fx || []) {
    const el = add(fxBox, "i", `tls-scene-fx tls-scene-fx--${item.motion}`, {
      "--w": `${item.w || 40}px`, "--x": `${item.x || 0}px`, "--y": `${item.y || 0}px`, "--i": item.i || 0, "--c": item.c || colors[0],
    });
    if (item.rotate) el.style.rotate = `${item.rotate}deg`;
    el.dataset.motion = item.motion;
    el.innerHTML = item.svg || "";
    fxEnd = Math.max(fxEnd, MOTION.slow * 3.3 + MOTION.fast * (item.i || 0));
  }
  const size = 126 * REACH[kind];
  let longest = 0;
  for (const [type, total] of burst.parts || []) {
    const n = Math.max(4, Math.round(total * MORE[kind]));
    for (let i = 0; i < n; i += 1) {
      longest = Math.max(longest, particle(layer, type, i, n, size, colors[i % colors.length], rng, { spread: burst.spread, slow: SLOW[kind] }));
    }
  }
  const lifetime = Math.max(longest, fxEnd, MOTION.slow * 3.3) + MOTION.slow;
  (win?.setTimeout || setTimeout)(() => { layer.remove(); running.delete(medal); }, lifetime);
  layer.dataset.lifetime = String(Math.round(lifetime));
  return layer;
}

/** Antippen einer erreichten Medaille: die eigene Szene für Geheim und Legendär, sonst die Animation des Materials. */
export function playAchievementBurst(target, material, sceneKey, options = {}) {
  if ((material === "hidden" || material === "legendary") && sceneFor(sceneKey, material)) {
    return playSceneBurst(target, sceneKey, { ...options, material });
  }
  return playMedalBurst(target, material, options);
}

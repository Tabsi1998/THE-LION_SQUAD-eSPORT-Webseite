import { MOTION, motionAllowed } from "@/lib/motion";
import { playMedalBurst } from "../medalBurst";
import { hasScene, loadScene, peekScene } from "./registry";
import "../medal-burst.css";

// Erfolge neu, Stufe 3 (#2741): Antippen einer geheimen oder legendären Medaille spielt ihre eigene kleine Szene - wie
// burst() in der abgenommenen Demo. Gefunden wird die Szene nur über ihre neutrale Kennung (`scene_id`). Die Ebene liegt fest unter <body> (Portal), über jeder Karte, nichts wird am Rand
// abgeschnitten. Legendär reicht doppelt so weit wie Geheim (Teilchen und Bilder), mit mehr Teilchen und etwas länger.
// Bewegt wird nur über transform und opacity (Web Animations API und scenes.css). Bei „Bewegung reduzieren“ gibt es keine
// Ebene und keine Bewegung - die Medaille leuchtet nur kurz auf, über die Deckkraft (unter 200 ms).

const css = (values) => `cubic-bezier(${values.join(", ")})`;
const EASE = css(MOTION.ease);
const FALLING = new Set(["coin", "confetti", "chip", "shard", "flake", "feather", "page", "bean", "leaf", "pixel"]);
const RISING = new Set(["ember", "wisp", "bubble", "heart"]);
const LIFT = [{ transform: "none" }, { transform: "translateY(-12px) scale(1.12)", offset: 0.35 }, { transform: "none" }];

// Wie weit die Teilchen fliegen (Faktor auf 126 px) und wie viele es sind - Legendär doppelt so weit. Die Blechplakette
// (Negativ und Fun, Teil B) bleibt bescheiden wie Geheim.
export const REACH = Object.freeze({ secret: 0.9, legendary: 1.8, negative: 0.9 });
const MORE = { secret: 1, legendary: 1.6, negative: 1 };
const SLOW = { secret: 1, legendary: 1.5, negative: 1 };

// Die Plakette wackelt beim Antippen immer (wie negBurst() in der Demo) - manche Missgeschicke auf ihre eigene Art:
// kippen (Tilt), ruckeln in Lag-Sprüngen (Ping), vibrieren (Megafon), zusammensacken (leerer Akku). Nur transform.
const SHAKE_FRAMES = {
  wobble: [
    { transform: "none" }, { transform: "rotate(-9deg) translateY(2px)", offset: 0.2 }, { transform: "rotate(7deg)", offset: 0.4 },
    { transform: "rotate(-4deg)", offset: 0.6 }, { transform: "rotate(2deg)", offset: 0.8 }, { transform: "none" },
  ],
  tilt: [
    { transform: "none" }, { transform: "translateX(-10px) rotate(-26deg)", offset: 0.25 }, { transform: "translateX(-12px) rotate(-22deg)", offset: 0.5 },
    { transform: "rotate(7deg)", offset: 0.7 }, { transform: "rotate(-4deg)", offset: 0.85 }, { transform: "none" },
  ],
  lag: [
    { transform: "none" }, { transform: "translate(3px, -2px) rotate(-5deg)", offset: 0.15 }, { transform: "translate(3px, -2px) rotate(-5deg)", offset: 0.3 },
    { transform: "translate(-4px, 1px) rotate(4deg)", offset: 0.31 }, { transform: "translate(-4px, 1px) rotate(4deg)", offset: 0.55 },
    { transform: "translate(2px, 2px) rotate(-7deg)", offset: 0.56 }, { transform: "translate(2px, 2px) rotate(-7deg)", offset: 0.8 },
    { transform: "none", offset: 0.81 }, { transform: "none" },
  ],
  vibrate: [
    { transform: "none" },
    ...Array.from({ length: 10 }, (_, i) => ({ transform: `translateX(${i % 2 ? -2.5 : 2.5}px) rotate(${i % 2 ? -2 : 2}deg)`, offset: 0.06 + i * 0.06 })),
    { transform: "rotate(-4deg)", offset: 0.8 }, { transform: "none" },
  ],
  sink: [
    { transform: "none" }, { transform: "rotate(-5deg)", offset: 0.15 }, { transform: "translateY(7px) rotate(6deg) scale(0.94)", offset: 0.45 },
    { transform: "translateY(7px) rotate(6deg) scale(0.94)", offset: 0.75 }, { transform: "none" },
  ],
};
const SHAKE_LENGTH = { wobble: 2, tilt: 2.8, lag: 2.4, vibrate: 2.2, sink: 3.4 };
export const PLAQUE_SHAKES = Object.freeze(Object.keys(SHAKE_FRAMES));

// Der längste Moment beim Antippen einer Plakette in Vielfachen von --tls-motion-slow (show, drop, hide, fall in scenes.css);
// plaques.test.jsx hält den Wert mit der CSS zusammen.
export const TAP_MOMENT_SLOW = 4;

/** Wann der letzte Moment in der Plakette fertig ist (ms): die längste Dauer plus die größte Verzögerung (--tw). */
export function tapMomentEnd(medal) {
  let delay = 0;
  for (const part of medal?.querySelectorAll?.(".tls-tp") || []) {
    delay = Math.max(delay, Number(part.style?.getPropertyValue("--tw")) || 0);
  }
  return MOTION.slow * TAP_MOMENT_SLOW + MOTION.fast * delay;
}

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

// Rückmeldung bei „Bewegung reduzieren“: kurz über die Deckkraft, keine Bewegung, unter 200 ms.
export const REDUCED_FLASH_MS = MOTION.fast;

function medalOf(target) {
  return target?.matches?.("svg") ? target : target?.querySelector?.("svg") || target;
}

/** Kurzes Aufleuchten nur über die Deckkraft - für „Bewegung reduzieren“. */
export function flashMedal(target) {
  const medal = medalOf(target);
  medal?.animate?.([{ opacity: 1 }, { opacity: 0.55, offset: 0.4 }, { opacity: 1 }], { duration: REDUCED_FLASH_MS, easing: EASE });
}

/**
 * Die Szene einer geheimen oder legendären Medaille abspielen - der Einhängepunkt für „Medaille überall antippen“ (#2763).
 * `target` ist die Medaille (<svg>) oder ein Element, das sie enthält, `sceneId` die neutrale Kennung der Gruppe.
 * true: die Szene hat das Antippen übernommen (gespielt, läuft schon oder - bei „Bewegung reduzieren“ - kurz
 * aufgeleuchtet). false: keine (geladene) Szene zu dieser Kennung - dann ist der Aufrufer dran.
 */
export function playSceneTap(target, sceneId, options = {}) {
  const scene = peekScene(sceneId);
  if (!scene) {
    if (sceneId) loadScene(sceneId);
    return false;
  }
  if (!target) return false;
  const win = options.win === undefined ? (typeof window === "undefined" ? null : window) : options.win;
  if (!motionAllowed(win)) {
    flashMedal(target);
    return true;
  }
  if (running.has(medalOf(target))) return true;
  return Boolean(playSceneBurst(target, sceneId, options));
}

/**
 * Die Klick-Szene für „Medaille überall antippen“ (#2763, tap.js): angemeldet je Material (Geheim, Legendär), denn je
 * Gruppen-Code ginge nicht - der Code eines geheimen Erfolgs steht nie im ausgelieferten Code. Gefunden wird die Szene
 * über die neutrale Kennung der Vergabe (`scene_id`). Ist der Baustein noch nicht geladen, lädt er nach und dieses Mal
 * spielt die Animation des Materials (null = nicht übernommen). Bei „Bewegung reduzieren“ fragt tap.js gar nicht erst.
 */
export function tapScene(target, award, context = {}) {
  const id = award?.scene_id;
  const scene = peekScene(id);
  if (!scene) {
    if (hasScene(id)) loadScene(id);
    return null;
  }
  // Eine Plakette (Negativ und Fun) spielt ihre Szene bei jedem Material - die Stufen tragen noch ihr altes (Bronze).
  // Geheim und Legendär nur auf ihrem eigenen Material.
  const kind = context.material === "hidden" ? "secret" : context.material === "legendary" ? "legendary" : null;
  if (scene.kind !== "negative" && scene.kind !== kind) return null;
  return playSceneBurst(target, id, { win: context.win === undefined ? undefined : context.win });
}

/**
 * Die Ebene einer Szene aufbauen. Gibt die Ebene zurück - oder null (Szene nicht geladen, „Bewegung reduzieren“, läuft
 * schon). Für Tests und die Vorschau; sonst playSceneTap.
 */
export function playSceneBurst(target, sceneId, { doc = typeof document === "undefined" ? null : document, win = typeof window === "undefined" ? null : window, rng = Math.random } = {}) {
  const scene = peekScene(sceneId);
  if (!scene || !target || !doc?.body) return null;
  const medal = medalOf(target);
  if (running.has(medal)) return null;
  if (!motionAllowed(win)) return null;
  const kind = scene.kind === "legendary" || scene.kind === "negative" ? scene.kind : "secret";
  const burst = scene.burst || {};
  const colors = burst.colors?.length ? burst.colors : ["#ffffff"];
  const box = medal.getBoundingClientRect();
  const layer = doc.createElement("div");
  layer.className = "tls-medal-burst tls-scene-burst";
  layer.setAttribute("aria-hidden", "true");
  layer.dataset.scene = scene.id;
  layer.dataset.kind = kind;
  layer.style.left = `${box.left + box.width / 2}px`;
  layer.style.top = `${box.top + box.height / 2}px`;
  layer.style.setProperty("--s", String(Math.max(0.6, Math.min(1.6, (box.width || 120) / 120))));
  layer.style.setProperty("--c", colors[0]);
  layer.style.setProperty("--cl", colors[1] || colors[0]);
  doc.body.appendChild(layer);
  running.add(medal);

  let tapEnd = 0;
  if (kind === "negative") {
    // Die Plakette wackelt (je Szene auf ihre Art), und die Teile in ihr spielen ihren Moment (scenes.css, [data-tapped]).
    const shake = SHAKE_FRAMES[burst.shake] ? burst.shake : "wobble";
    layer.dataset.shake = shake;
    medal.animate?.(SHAKE_FRAMES[shake], { duration: MOTION.slow * SHAKE_LENGTH[shake], easing: EASE });
    medal.setAttribute?.("data-tapped", "");
    // Die Markierung bleibt, bis der längste Moment samt seiner Verzögerung (--tw) durch ist - sonst verschwinden Teile mitten
    // im Auftritt.
    tapEnd = Math.max(MOTION.slow * SHAKE_LENGTH[shake], tapMomentEnd(medal));
  } else {
    medal.animate?.(LIFT, { duration: MOTION.slow * (kind === "legendary" ? 2 : 1.7), easing: EASE });
  }
  const glow = add(layer, "i", "tls-medal-burst__glow");
  if (kind === "legendary") glow.style.scale = "2";
  // Eigene Bilder der Szene - bei Legendär doppelt so groß und weit (Faktor --k auf der Hülle).
  const fxBox = add(layer, "span", "tls-scene-burst__fx", { "--k": kind === "legendary" ? 2 : 1 });
  let fxEnd = 0;
  for (const item of burst.fx || []) {
    const el = add(fxBox, "i", `tls-scene-fx tls-scene-fx--${item.motion}`, {
      "--w": `${item.w || 40}px`, "--x": `${item.x || 0}px`, "--y": `${item.y || 0}px`, "--i": item.i || 0, "--c": item.c || colors[0],
      // Wohin ein Bild im Bogen fliegt (toss, Teil B).
      ...(item.dx != null ? { "--dx": `${item.dx}px` } : {}),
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
  const lifetime = Math.max(longest, fxEnd, tapEnd, MOTION.slow * 3.3) + MOTION.slow;
  (win?.setTimeout || setTimeout)(() => {
    layer.remove();
    running.delete(medal);
    medal.removeAttribute?.("data-tapped");
  }, lifetime);
  layer.dataset.lifetime = String(Math.round(lifetime));
  return layer;
}

/**
 * Antippen einer erreichten Medaille: die eigene Szene für Geheim und Legendär, sonst die Animation des Materials. Bei
 * „Bewegung reduzieren“ nur das kurze Aufleuchten - für jedes Material gleich.
 */
export function playAchievementBurst(target, material, sceneId, options = {}) {
  const win = options.win === undefined ? (typeof window === "undefined" ? null : window) : options.win;
  if (!motionAllowed(win)) {
    flashMedal(target);
    return null;
  }
  const sceneKind = peekScene(sceneId)?.kind;
  if (sceneKind === "negative" || ((material === "hidden" || material === "legendary") && sceneKind === (material === "hidden" ? "secret" : "legendary"))) {
    return playSceneBurst(target, sceneId, options);
  }
  return playMedalBurst(target, material, options);
}

import { MICRO, MOTION, motionAllowed } from "@/lib/motion";
import { MEDAL_TONES, MATERIAL_LOOKS } from "./materials";
import "./medal-burst.css";

// Erfolge neu, Stufe 1 (#2739): Antippen einer erreichten Medaille spielt eine kurze Animation je Material - wie
// burst() in der abgenommenen Demo, aber ruhig: keine Strahlen, nur der Diamant bricht das Licht als Prisma. Die Effekte
// liegen in einer eigenen Ebene direkt unter <body> (position: fixed), damit nichts am Rand einer Karte oder eines
// scrollenden Pfads abgeschnitten wird. Bei „Bewegung reduzieren“ leuchtet die Medaille nur kurz auf.
// Teilchen und Bewegung laufen über die Web Animations API (nur transform und opacity), die Ebene räumt sich selbst ab.

const css = (values) => `cubic-bezier(${values.join(", ")})`;
const EASE = css(MOTION.ease);

// Je Material eine Choreografie, von Holz bis Diamant etwas mehr: Bewegung der Medaille, Teilchen, Wellen, Blitz.
export const CHOREOGRAPHY = Object.freeze({
  wood: { move: "drop", parts: [["chip", 10]], length: 1.0 },
  iron: { move: "clang", parts: [["streak", 16], ["chip", 6]], waves: 1, length: 1.1 },
  bronze: { move: "lift", parts: [["ember", 18], ["dot", 10]], waves: 1, glow: true, length: 1.3 },
  silver: { move: "lift", parts: [["star", 14], ["dot", 14]], waves: 1, flash: true, glow: true, length: 1.4 },
  gold: { move: "rise", parts: [["coin", 14], ["star", 16], ["confetti", 20]], waves: 1, flash: true, glow: true, length: 1.8 },
  platinum: { move: "rise", parts: [["streak", 22], ["star", 18], ["dot", 20]], waves: 3, flash: true, glow: true, length: 2.0 },
  diamond: { move: "spin", parts: [["shard", 30], ["star", 24], ["dot", 20]], waves: 3, prism: 2, flash: true, glow: true, length: 2.4 },
  // Legendär und Geheim bekommen ihre eigenen Szenen erst in Stufe 3 - bis dahin ein ruhiges Aufglühen mit Funken.
  legendary: { move: "lift", parts: [["dot", 16]], glow: true, length: 1.4 },
  hidden: { move: "lift", parts: [["dot", 16]], glow: true, length: 1.4 },
});

const CALM = 0.55;
const RAINBOW = ["#ffffff", "#b9f2ff", "#ff8bf0", "#ffd36b", "#8cff9b", "#8f8bff"];
const WOOD_CHIPS = ["#a8693a", "#e6b07a", "#5e3517"];
const GOLD_SPARKS = ["#ffe899", "#e3b23c", "#ffffff", "#ff8bf0", "#6be3ff"];
const FALLING = new Set(["coin", "confetti", "chip", "shard"]);

const MOVES = {
  drop: [{ transform: "translateY(-22px) scale(0.9)", opacity: 0.4 }, { transform: "translateY(0) scale(1.05)", opacity: 1, offset: 0.45 }, { transform: "translateY(-5px) scale(1)", offset: 0.7 }, { transform: "none" }],
  clang: [{ transform: "scale(1.12) rotate(0deg)" }, { transform: "scale(1.1) rotate(-9deg)", offset: 0.2 }, { transform: "scale(1.08) rotate(7deg)", offset: 0.4 }, { transform: "scale(1.04) rotate(-4deg)", offset: 0.6 }, { transform: "scale(1.02) rotate(2deg)", offset: 0.8 }, { transform: "none" }],
  lift: [{ transform: "none" }, { transform: "translateY(-12px) scale(1.12)", offset: 0.35 }, { transform: "none" }],
  rise: [{ transform: "none" }, { transform: "translateY(-18px) scale(1.2)", offset: 0.3 }, { transform: "translateY(-14px) scale(1.18)", offset: 0.6 }, { transform: "none" }],
  spin: [{ transform: "perspective(400px) rotateY(0deg) scale(1)" }, { transform: "perspective(400px) rotateY(360deg) scale(1.25)", offset: 0.55 }, { transform: "perspective(400px) rotateY(360deg) scale(1.2)", offset: 0.75 }, { transform: "perspective(400px) rotateY(360deg) scale(1)" }],
};

function colorsFor(material) {
  if (material === "diamond") return RAINBOW;
  if (material === "gold") return GOLD_SPARKS;
  const tone = MEDAL_TONES[material];
  if (tone?.base) return [tone.light, tone.base, "#ffffff"];
  const look = MATERIAL_LOOKS[material] || MATERIAL_LOOKS.gold;
  return [look.light, look.rim, "#ffffff"];
}

function addFx(layer, className, extra = {}) {
  const el = layer.ownerDocument.createElement("i");
  el.className = className;
  for (const [key, value] of Object.entries(extra)) el.style.setProperty(key, value);
  layer.appendChild(el);
  return el;
}

function particle(layer, type, i, n, size, color, rng) {
  const el = addFx(layer, `tls-medal-burst__pt tls-medal-burst__pt--${type}`, { "--c": color });
  const angle = (i / n) * Math.PI * 2 + rng() * 0.5;
  const distance = size * (0.5 + rng() * 0.7);
  const x = Math.cos(angle) * distance;
  const y = Math.sin(angle) * distance;
  const spin = (rng() * 2 - 1) * 540;
  const fall = FALLING.has(type) ? size * 0.35 : type === "ember" ? -size * 0.45 : 0;
  const streak = type === "streak";
  const base = streak ? `rotate(${angle}rad) ` : "";
  const duration = MOTION.slow * (1.7 + rng() * 1.7 + (type === "ember" ? 1.7 : 0));
  const frames = [
    { transform: `${base}translate(0px, 0px) rotate(0deg) scale(${streak ? 0.4 : 1})`, opacity: 1 },
    { transform: streak ? `${base}translate(${distance}px, 0px) scale(1.2)` : `translate(${x}px, ${y}px) rotate(${spin * 0.6}deg) scale(1)`, opacity: 1, offset: 0.55 },
    { transform: streak ? `${base}translate(${distance * 1.3}px, 0px) scale(0.2)` : `translate(${x * 1.1}px, ${y + fall}px) rotate(${spin}deg) scale(0.3)`, opacity: 0 },
  ];
  const delay = rng() * MOTION.fast;
  if (typeof el.animate === "function") {
    const run = el.animate(frames, { duration, delay, easing: EASE, fill: "forwards" });
    run.onfinish = () => el.remove();
  }
  return duration + delay;
}

// Medaillen, deren Ebene gerade läuft: ein Doppelklick startet keine zweite (Review #2739).
const running = new WeakSet();

/**
 * Die Animation einer Medaille abspielen. `target` ist das Abzeichen (das <svg>) oder ein Element, das es enthält.
 * Gibt die Ebene zurück (oder null ohne Ebene) - Tests prüfen damit, was entstanden ist.
 * Die Verleihung (#2740) hängt die Ebene in ihre eigene Bühne (`host`), bewegt die Medaille selbst (`move: false`) und
 * wählt die Menge der Teilchen je Material (`calm`, sonst ruhig wie beim Antippen).
 * `reach` und `more` (#2763): wie weit die Teilchen fliegen und wie viele es sind - Legendär reicht beim Antippen doppelt
 * so weit und mit mehr Teilchen (playAchievementTap in tap.js), wie burst() in der Demo.
 */
export function playMedalBurst(target, material, { doc = typeof document === "undefined" ? null : document, win = typeof window === "undefined" ? null : window, rng = Math.random, host = null, move = true, calm = CALM, reach = 1, more = 1 } = {}) {
  if (!target || !doc?.body) return null;
  const medal = target.matches?.("svg") ? target : target.querySelector?.("svg") || target;
  if (running.has(medal)) return null;
  const choreo = CHOREOGRAPHY[material] || CHOREOGRAPHY.wood;
  if (!motionAllowed(win)) {
    // Bewegung reduzieren: nur ein kurzes Aufleuchten, keine Teilchen, keine eigene Ebene.
    medal.animate?.([{ filter: "brightness(1)" }, { filter: "brightness(1.6)" }, { filter: "brightness(1)" }], { duration: MICRO.glow, easing: EASE });
    return null;
  }
  const box = medal.getBoundingClientRect();
  const colors = colorsFor(material);
  const layer = doc.createElement("div");
  layer.className = "tls-medal-burst";
  layer.setAttribute("aria-hidden", "true");
  layer.dataset.material = material;
  layer.style.left = `${box.left + box.width / 2}px`;
  layer.style.top = `${box.top + box.height / 2}px`;
  layer.style.setProperty("--s", String(Math.max(0.6, Math.min(1.6, (box.width || 120) / 120))));
  layer.style.setProperty("--c", colors[1] || colors[0]);
  layer.style.setProperty("--cl", colors[0]);
  if (reach !== 1) {
    layer.dataset.reach = String(reach);
    layer.style.setProperty("--reach", String(reach));
  }
  (host || doc.body).appendChild(layer);
  running.add(medal);

  if (move) medal.animate?.(MOVES[choreo.move] || MOVES.lift, { duration: choreo.length * MOTION.slow, easing: EASE });
  if (choreo.glow) addFx(layer, "tls-medal-burst__glow");
  if (choreo.flash) addFx(layer, "tls-medal-burst__flash");
  // Nur der Diamant bricht das Licht: zwei gegenläufige Prismen-Kränze, sonst keine Strahlen.
  for (let i = 0; i < (choreo.prism || 0); i += 1) addFx(layer, `tls-medal-burst__prism${i ? " tls-medal-burst__prism--back" : ""}`);
  for (let i = 0; i < (choreo.waves || 0); i += 1) {
    addFx(layer, "tls-medal-burst__wave", { "--d": String(i), ...(material === "diamond" ? { "--cl": RAINBOW[i + 1] } : {}) });
  }
  const size = 126 * reach;
  let longest = 0;
  for (const [type, total] of choreo.parts) {
    const n = Math.max(4, Math.round(total * calm * more));
    for (let i = 0; i < n; i += 1) {
      const color = type === "coin" ? "#e3b23c" : type === "chip" && material === "wood" ? WOOD_CHIPS[i % WOOD_CHIPS.length] : colors[i % colors.length];
      longest = Math.max(longest, particle(layer, type, i, n, size, color, rng));
    }
  }
  // Die Ebene lebt so lange wie ihr längstes Teilchen (etwa die Glut bei Bronze) - nichts wird mittendrin abgeschnitten.
  const lifetime = Math.max(choreo.length * 1000, longest) + MOTION.slow;
  (win?.setTimeout || setTimeout)(() => { layer.remove(); running.delete(medal); }, lifetime);
  layer.dataset.lifetime = String(Math.round(lifetime));
  return layer;
}

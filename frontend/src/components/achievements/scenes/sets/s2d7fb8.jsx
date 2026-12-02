import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Megafon vor einer Taktiktafel mit Pfeilen. Beim Antippen dröhnt es: die Plakette vibriert, die Pfeile wackeln wie Pudding.

const ARROWS = [
  ["M44 50 Q52 38 62 42", "M60 39.4 L63 42.2 L59.4 44.2"],
  ["M48 58 Q60 60 70 52", "M67.4 51 L70.6 52 L68.6 55"],
];

export default {
  kind: "negative",
  acc: "#ff9a3c",
  Scene: () => (
    <>
      <rect x="38" y="29" width="42" height="34" rx="1.4" fill="#1f4a38" stroke="#8a5a2b" strokeWidth="1.6" />
      <path d="M44 34 l3 3 M47 34 l-3 3 M70 36 l3 3 M73 36 l-3 3" stroke="#f4f6f8" strokeWidth="1" strokeLinecap="round" />
      <circle cx="46" cy="58" r="2" fill="none" stroke="#f4f6f8" strokeWidth="1" />
      <circle cx="74" cy="48" r="2" fill="none" stroke="#f4f6f8" strokeWidth="1" />
      {ARROWS.map(([curve, head], i) => (
        <Tap key={curve} kind="jelly" w={i}>
          <path d={curve} stroke="#ffd27a" strokeWidth="1.3" fill="none" strokeDasharray={i ? "2 1.4" : undefined} />
          <path d={head} stroke="#ffd27a" strokeWidth="1.3" fill="none" strokeLinejoin="round" />
        </Tap>
      ))}
      <rect x="18" y="72" width="66" height="10" fill="#2b2620" />
      <Tap kind="shake">
        <path d="M22 60 L36 53 V75 L22 68Z" fill="#ff9a3c" stroke="#7a3a0a" strokeWidth="0.8" strokeLinejoin="round" />
        <rect x="19" y="60" width="4" height="8" rx="1" fill="#3a3f47" />
        <path d="M27 67 L26 74" stroke="#3a3f47" strokeWidth="2" strokeLinecap="round" />
        <ellipse cx="36" cy="64" rx="1.6" ry="11" fill="#c4701f" />
      </Tap>
      {[0, 1].map((i) => (
        <Move key={i} kind="ripple" d={5} w={i * 2.5}>
          <path d={`M${39 + i * 3} ${56 - i * 2} q${3 + i} ${8 + i * 2} 0 ${16 + i * 4}`} stroke="#ff9a3c" strokeWidth="1" fill="none" strokeLinecap="round" />
        </Move>
      ))}
    </>
  ),
  burst: {
    shake: "vibrate",
    parts: [["streak", 8]],
    colors: ["#ff9a3c", "#f4f6f8"],
    fx: [
      { motion: "wiggle", svg: G.BANG("LOS!!!", "#ff9a3c", "#2a1405", 20), w: 64, y: -32, c: "#ff9a3c" },
      { motion: "ring", svg: G.RING("#ff9a3c", 2), w: 84, i: 1, c: "#ff9a3c" },
    ],
  },
};

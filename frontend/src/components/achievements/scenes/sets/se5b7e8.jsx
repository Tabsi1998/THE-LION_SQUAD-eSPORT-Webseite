import { Move, Tap } from "../geometry";
import { Controller } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Chipstüte mit Krümeln, daneben ruht der Controller vor einem Pausen-Zeichen. Beim Antippen: eine Bissspur.

export default {
  kind: "negative",
  acc: "#ffd27a",
  Scene: () => (
    <>
      <rect x="18" y="68" width="66" height="14" fill="#3a2d22" />
      <path d="M24 42 L27 39 L30 42 L33 39 L36 42 L39 39 L42 42 L44 68 H22Z" fill="#ff9a3c" stroke="#8a4a12" strokeWidth="0.8" strokeLinejoin="round" />
      <circle cx="33" cy="54" r="6" fill="#ffd27a" />
      <ellipse cx="31.6" cy="53" rx="2.6" ry="1.6" fill="#e3b23c" transform="rotate(-20 31.6 53)" />
      <ellipse cx="35" cy="55.6" rx="2.2" ry="1.4" fill="#e3b23c" transform="rotate(25 35 55.6)" />
      <Move kind="jitter" d={11}>
        {[[47, 68.4], [50, 69.6], [53.4, 68.6], [46, 70.6]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="0.9" fill="#ffd27a" />)}
      </Move>
      <Controller x={66} y={63} s={0.75} fill="#4a5262" />
      <Move kind="pulse" d={8}>
        <circle cx="66" cy="44" r="7" fill="#1b1d22" stroke="#cfe9ff" strokeWidth="1" />
        <rect x="63" y="40.6" width="2.2" height="6.8" rx="0.6" fill="#cfe9ff" />
        <rect x="66.8" y="40.6" width="2.2" height="6.8" rx="0.6" fill="#cfe9ff" />
      </Move>
      <Tap kind="show" w={2}>
        <g fill="#060708" stroke="#7d848e" strokeWidth="0.8">
          <circle cx="83" cy="28" r="4.6" />
          <circle cx="83.4" cy="35.4" r="3.6" />
          <circle cx="77.6" cy="24" r="3.8" />
        </g>
      </Tap>
    </>
  ),
  burst: {
    parts: [["chip", 14]],
    colors: ["#ffd27a", "#e3b23c", "#ff9a3c"],
    fx: [{ motion: "pop", svg: G.BANG("Mampf", "#ffd27a", "#3a2205", 16), w: 58, x: 16, y: -32, i: 1, c: "#ffd27a" }],
  },
};

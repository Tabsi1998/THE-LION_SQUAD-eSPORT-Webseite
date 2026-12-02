import { Move, Tap, star5 } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Figur mit Stirnband macht Hampelmann, daneben steigt das Thermometer.

export default {
  kind: "negative",
  acc: "#6fdc8c",
  Scene: () => (
    <>
      <rect x="18" y="72" width="66" height="10" fill="#22302a" />
      <Tap kind="hop" vars={{ "--y": "-5px" }}>
        <Move kind="swap" d={4}>
          <Figure x={40} y={72} s={1.3} shirt="#6fdc8c" arms="up" hat="band" hatColor="#ff5a4e" />
        </Move>
        <Move kind="swap" d={4} w={-2}>
          <Figure x={40} y={72} s={1.3} shirt="#6fdc8c" arms="out" hat="band" hatColor="#ff5a4e" />
        </Move>
      </Tap>
      <rect x="64" y="33" width="5.4" height="31" rx="2.7" fill="#e8ecf2" />
      <Move kind="grow" d={16} origin="66.7px 63px">
        <rect x="65.6" y="38" width="3.2" height="25" rx="1.6" fill="#ff5a4e" />
      </Move>
      <circle cx="66.7" cy="66" r="4.4" fill="#ff5a4e" stroke="#e8ecf2" strokeWidth="0.8" />
      {[40, 46, 52, 58].map((y) => <path key={y} d={`M70 ${y} h2`} stroke="#8a919b" strokeWidth="0.8" />)}
      <Tap kind="show" w={1}>
        <polygon points={star5(66.7, 29, 4.2)} fill="#ffd27a" stroke="#3a2205" strokeWidth="0.5" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 6]],
    colors: ["#ff5a4e", "#ffd27a", "#6fdc8c"],
    fx: [
      { motion: "rise", svg: G.PUFF("#f4f6f8", "#9aa1aa"), w: 30, x: -22, y: -18, c: "#f4f6f8" },
      { motion: "rise", svg: G.PUFF("#f4f6f8", "#9aa1aa"), w: 24, x: -6, y: -24, i: 2, rotate: 8, c: "#f4f6f8" },
    ],
  },
};

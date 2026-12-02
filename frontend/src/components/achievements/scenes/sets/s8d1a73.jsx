import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Drehtür dreht sich, Figürchen gehen hinein und heraus.

const TAG = G.glyph("0 0 34 22", `<rect x="1" y="1" width="32" height="20" rx="3" fill="#f4f6f8" stroke="#2f6fb0" stroke-width="1.4"/><rect x="1" y="1" width="32" height="6" rx="3" fill="#2f6fb0"/><path d="M6 13 H24 M6 17 H18" stroke="#5b616b" stroke-width="1.6" stroke-linecap="round"/>`);

export default {
  kind: "negative",
  acc: "#7ad3ff",
  Scene: () => (
    <>
      <rect x="18" y="24" width="66" height="50" fill="#2b2f38" />
      <rect x="18" y="74" width="66" height="8" fill="#3a3f47" />
      <rect x="33" y="32" width="34" height="5" fill="#5b616b" />
      <rect x="35" y="37" width="30" height="37" fill="#16324a" />
      <Tap kind="flip" origin="50px 55px">
        <Move kind="flap" d={10} origin="50px 55px">
          <rect x="37" y="39" width="26" height="33" fill="#7ad3ff" opacity="0.35" stroke="#7ad3ff" strokeWidth="1.4" />
          <path d="M50 39 V72" stroke="#cfe9ff" strokeWidth="2.2" />
        </Move>
      </Tap>
      <Move kind="crawl" d={20} vars={{ "--x": "8px" }}>
        <Figure x={26} y={78} s={1.4} shirt="#ff9a3c" />
      </Move>
      <Move kind="crawl" d={20} w={-10} vars={{ "--x": "8px" }}>
        <Figure x={70} y={78} s={1.4} shirt="#b48cff" />
      </Move>
    </>
  ),
  burst: {
    parts: [["confetti", 8]],
    colors: ["#7ad3ff", "#ffd27a", "#f4f6f8"],
    fx: [
      { motion: "toss", svg: TAG, w: 30, dx: -56, y: -6, c: "#7ad3ff" },
      { motion: "toss", svg: TAG, w: 26, dx: 52, y: -10, i: 1, rotate: 12, c: "#7ad3ff" },
      { motion: "toss", svg: TAG, w: 22, dx: -24, y: -18, i: 2, rotate: -10, c: "#7ad3ff" },
    ],
  },
};

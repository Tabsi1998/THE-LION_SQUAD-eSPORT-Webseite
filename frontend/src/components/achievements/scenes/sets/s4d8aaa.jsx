import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine kleine Waage wippt gemächlich hin und her - beim Antippen klopft der Richterhammer.

export default {
  kind: "negative",
  acc: "#e3b23c",
  field: ["#211c14", "#100d09"],
  Scene: () => (
    <>
      <path d="M40 72 H60 L56 67 H44Z" fill="#c9a46a" />
      <rect x="49" y="38" width="2" height="30" fill="#c9a46a" />
      <Move kind="sway" d={16} origin="50px 38px" vars={{ "--a": "9deg" }}>
        <path d="M29 38 H71" stroke="#e3b23c" strokeWidth="1.8" strokeLinecap="round" />
        <path d="M30 38 L25 50 M30 38 L35 50 M70 38 L65 50 M70 38 L75 50" stroke="#e3b23c" strokeWidth="0.6" />
        <path d="M23 50 H37 Q30 56 23 50Z M63 50 H77 Q70 56 63 50Z" fill="#e3b23c" />
        <rect x="27" y="46" width="6" height="4" rx="0.6" fill="#7ad3ff" />
        <circle cx="70" cy="47.6" r="2.4" fill="#ff8f70" />
      </Move>
      <circle cx="50" cy="38" r="2.2" fill="#fff2b8" />
      <Tap kind="drop">
        <g transform="rotate(-35 70 32)">
          <rect x="63" y="28.6" width="13" height="6.4" rx="1.4" fill="#8a5a2b" stroke="#4a2f14" strokeWidth="0.6" />
          <rect x="68.6" y="34.6" width="2" height="11" rx="0.8" fill="#b07a42" />
        </g>
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 5]],
    colors: ["#e3b23c", "#fff2b8", "#c9a46a"],
    fx: [
      { motion: "slam", svg: G.BANG("Tock!", "#ffd27a", "#3a2205", 20), w: 56, x: 14, y: -28, c: "#ffd27a" },
      { motion: "ring", svg: G.RING("#e3b23c", 2.4), w: 80, i: 1, c: "#e3b23c" },
    ],
  },
};

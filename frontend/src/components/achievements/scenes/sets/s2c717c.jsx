import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Leerer Startplatz mit Namensschild, ein Scheinwerfer sucht pendelnd darüber.

export default {
  kind: "negative",
  acc: "#ffd27a",
  field: ["#1d1a26", "#0e0c14"],
  Scene: ({ uid }) => (
    <>
      <defs>
        <linearGradient id={`${uid}-cone`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff6cc" stopOpacity="0.7" />
          <stop offset="1" stopColor="#fff6cc" stopOpacity="0.08" />
        </linearGradient>
      </defs>
      <rect x="18" y="66" width="66" height="16" fill="#2a2430" />
      <ellipse cx="50" cy="69" rx="16" ry="3.4" fill="#3a3340" stroke="#ffd27a" strokeOpacity="0.7" strokeWidth="1.2" strokeDasharray="2 1.6" />
      <rect x="48.8" y="60" width="2.4" height="9" fill="#8a7a50" />
      <rect x="38" y="47" width="24" height="14" rx="1.6" fill="#e8dcb0" stroke="#8a7a50" strokeWidth="0.8" />
      <path d="M42 52 h16 M42 56.4 h10" stroke="#8a7a50" strokeWidth="1.6" strokeLinecap="round" />
      <Tap kind="swing" origin="50px 28px" vars={{ "--a": "28deg" }}>
        <Move kind="sway" d={14} origin="50px 28px" vars={{ "--a": "14deg" }}>
          <path d="M47 28 H53 L64 68 H36Z" fill={`url(#${uid}-cone)`} />
          <ellipse cx="50" cy="68" rx="13" ry="2.2" fill="#fff6cc" opacity="0.3" />
        </Move>
      </Tap>
      <rect x="45.5" y="23" width="9" height="5.6" rx="1.2" fill="#5b616b" />
      <rect x="47" y="27.6" width="6" height="1.4" fill="#fff6cc" />
    </>
  ),
  burst: {
    parts: [["dot", 5]],
    colors: ["#9be37a", "#fff6cc", "#6fdc8c"],
    fx: [
      { motion: "rise", svg: G.NOTES("#9be37a"), w: 26, x: -20, y: -26, c: "#9be37a" },
      { motion: "rise", svg: G.NOTES("#c8f5a8"), w: 22, x: 20, y: -30, i: 2, c: "#c8f5a8" },
      { motion: "peek", svg: G.BANG("zirp, zirp", "#c8f5a8", "#14300c", 12), w: 64, y: 34, i: 1, c: "#9be37a" },
    ],
  },
};

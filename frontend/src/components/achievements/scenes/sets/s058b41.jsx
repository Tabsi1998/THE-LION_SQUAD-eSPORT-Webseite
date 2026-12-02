import { Move, Tap } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Aus der Demo: das Auto prallt immer wieder an die Ziegelwand, Magnetwellen zittern dazwischen.

const DIZZY = G.glyph("0 0 60 24", `<ellipse cx="30" cy="12" rx="24" ry="7" fill="none" stroke="#ffd27a" stroke-width="1" stroke-dasharray="2 3"/>${[[8, 12], [24, 5], [40, 6], [52, 14], [30, 19]].map(([x, y]) => `<path transform="translate(${x} ${y})" d="M0 -4 L1.1 -1.2 L4 0 L1.1 1.2 L0 4 L-1.1 1.2 L-4 0 L-1.1 -1.2Z" fill="#ffd27a"/>`).join("")}`);

export default {
  kind: "negative",
  acc: "#ff8f70",
  Scene: () => (
    <>
      <rect x="70" y="24" width="22" height="56" fill="#5a2a22" />
      {range(6).map((r) => <path key={r} d={`M70 ${30 + r * 9}h22M${r % 2 ? 81 : 76} ${24 + r * 9}v9`} stroke="#3a1a14" strokeWidth="1" />)}
      <path d="M20 70 H70" stroke="#4a4f57" strokeWidth="1.5" strokeDasharray="3 3" />
      <Move kind="bump" d={10}>
        <Tap kind="shake">
          <rect x="34" y="52" width="30" height="11" rx="3" fill="#c8cdd4" />
          <rect x="40" y="46" width="16" height="8" rx="2" fill="#9aa3ad" />
          <rect x="42" y="47.4" width="5.4" height="4.6" rx="1" fill="#7ad3ff" opacity="0.7" />
          <circle cx="41" cy="64" r="3.4" fill="#1b1d22" />
          <circle cx="58" cy="64" r="3.4" fill="#1b1d22" />
        </Tap>
      </Move>
      <Move kind="pulse" d={5}>
        <g stroke="#ff6b5e" strokeWidth="1.2" fill="none" strokeLinecap="round">
          <path d="M66 50 q3 -3 0 -6" />
          <path d="M66 58 q4 -4 0 -9" opacity="0.7" />
        </g>
      </Move>
    </>
  ),
  burst: {
    parts: [["wisp", 8], ["star", 4]],
    colors: ["#8a919b", "#5a5f68", "#ffd27a"],
    fx: [
      { motion: "rise", svg: G.BANG("BONK!", "#ffd27a", "#3a1a05", 22), w: 70, x: 18, y: -28, c: "#ffd27a" },
      { motion: "spin", svg: DIZZY, w: 58, y: -30, i: 2, c: "#ffd27a" },
    ],
  },
};

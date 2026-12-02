import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Figur mit Sonnenhut und Kamera vor einem Wegweiser mit vielen Armen. Beim Antippen flattern Postkarten heraus.

const CARD = (icon) => G.glyph("0 0 36 26", `<rect x="1" y="1" width="34" height="24" rx="1.6" fill="#fff6dc" stroke="#8a7a50" stroke-width="1.2"/><rect x="25" y="4" width="7" height="8" fill="#ff7ab8" stroke="#7a1c46" stroke-width="0.8"/><path d="M18 4 V22" stroke="#c9b88a" stroke-width="0.8"/>${icon}`);
const CARDS = [
  CARD(`<path d="M5 18 L10 9 L15 18Z" fill="#6fdc8c"/><circle cx="12" cy="7" r="2" fill="#ffd27a"/>`),
  CARD(`<rect x="5" y="8" width="9" height="9" rx="1" fill="#7ad3ff"/><path d="M7 12.5 h5" stroke="#16324a" stroke-width="1.4"/>`),
  CARD(`<circle cx="10" cy="13" r="5" fill="none" stroke="#ff9a3c" stroke-width="1.6"/><path d="M10 9 V13 H13" stroke="#ff9a3c" stroke-width="1.2" fill="none"/>`),
];

const ARMS = [[36, -14, "#7ad3ff"], [42, 12, "#ffd27a"], [48, -8, "#ff7ab8"], [54, 16, "#6fdc8c"]];

export default {
  kind: "negative",
  acc: "#ff7ab8",
  field: ["#1a2232", "#0d1119"],
  Scene: () => (
    <>
      <rect x="18" y="74" width="66" height="8" fill="#3a3326" />
      <rect x="65" y="30" width="2.4" height="44" fill="#8a5a2b" />
      {ARMS.map(([y, a, color], i) => (
        <Move key={y} kind="sway" d={9 + i} w={i * 1.3} origin={`66px ${y}px`} vars={{ "--a": "3deg" }}>
          <g transform={`rotate(${a} 66 ${y})`}>
            <path d={i % 2 ? `M66 ${y - 2.4} H80 L83 ${y} L80 ${y + 2.4} H66Z` : `M66 ${y - 2.4} H52 L49 ${y} L52 ${y + 2.4} H66Z`} fill={color} />
          </g>
        </Move>
      ))}
      <Figure x={34} y={74} s={1.3} shirt="#ff7ab8" arms="hold" hat="sun" hatColor="#ffd27a" />
      <rect x="33.6" y="62.4" width="6" height="4.2" rx="0.8" fill="#3a3f47" />
      <circle cx="36.6" cy="64.5" r="1.3" fill="#7ad3ff" />
      <Tap kind="show">
        <circle cx="38.6" cy="61.6" r="3.4" fill="#fff6cc" opacity="0.7" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["confetti", 6]],
    colors: ["#ff7ab8", "#ffd27a", "#7ad3ff"],
    fx: [
      { motion: "toss", svg: CARDS[0], w: 30, dx: -58, y: -10, c: "#fff6dc" },
      { motion: "toss", svg: CARDS[1], w: 28, dx: 50, y: -16, i: 1, rotate: 10, c: "#fff6dc" },
      { motion: "toss", svg: CARDS[2], w: 26, dx: -14, y: -24, i: 2, rotate: -14, c: "#fff6dc" },
    ],
  },
};

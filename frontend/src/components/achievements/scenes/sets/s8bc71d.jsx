import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Klappanzeige mit „0:8“, die Klappen zittern leicht. Beim Antippen blättert sie kurz auf „8:0“ - und sofort zurück.

const WINK = G.glyph("0 0 30 30", `<circle cx="15" cy="15" r="13" fill="#ffd27a" stroke="#3a2205" stroke-width="1.4"/><circle cx="10" cy="12" r="1.8" fill="#3a2205"/><path d="M17.4 12 h5" stroke="#3a2205" stroke-width="1.8" stroke-linecap="round"/><path d="M9 18 Q15 23.4 21 18" stroke="#3a2205" stroke-width="1.8" fill="none" stroke-linecap="round"/>`);

function Flap({ x, digit, color = "#f4f6f8", w = 0 }) {
  return (
    <Move kind="jitter" d={9} w={w}>
      <rect x={x} y="39" width="16" height="20" rx="1.6" fill="#2a2f38" />
      <path d={`M${x} 49 H${x + 16}`} stroke="#111317" strokeWidth="0.8" />
      <Txt x={x + 8} y={54.6} size={16} fill={color}>{digit}</Txt>
    </Move>
  );
}

export default {
  kind: "negative",
  acc: "#8a919b",
  Scene: () => (
    <>
      <rect x="27" y="35" width="46" height="28" rx="2.4" fill="#1b1d22" stroke="#5b616b" strokeWidth="1" />
      <Flap x={31} digit="0" />
      <Txt x={50} y={53} size={12} fill="#f4f6f8">:</Txt>
      <Flap x={53} digit="8" w={1.4} />
      <Tap kind="show">
        <rect x="27" y="35" width="46" height="28" rx="2.4" fill="#1b1d22" stroke="#6fdc8c" strokeWidth="1" />
        <rect x="31" y="39" width="16" height="20" rx="1.6" fill="#22342a" />
        <rect x="53" y="39" width="16" height="20" rx="1.6" fill="#22342a" />
        <Txt x={39} y={54.6} size={16} fill="#6fdc8c">8</Txt>
        <Txt x={50} y={53} size={12} fill="#6fdc8c">:</Txt>
        <Txt x={61} y={54.6} size={16} fill="#6fdc8c">0</Txt>
      </Tap>
      <path d="M36 63 L33 72 M64 63 L67 72" stroke="#5b616b" strokeWidth="1.4" />
      <rect x="18" y="72" width="66" height="10" fill="#23262c" />
    </>
  ),
  burst: {
    parts: [["star", 5]],
    colors: ["#ffd27a", "#6fdc8c"],
    fx: [{ motion: "pop", svg: WINK, w: 32, x: 20, y: -30, i: 4, c: "#ffd27a" }],
  },
};

import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Die Startampel springt auf Grün - und die Figur greift noch schnell in die Popcornschüssel.

const POPCORN = G.glyph("0 0 34 26", `${[[8, 14, 6], [17, 9, 7], [26, 14, 6], [12, 20, 5], [22, 20, 5]].map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="#fff6dc" stroke="#c9a46a" stroke-width="1"/>`).join("")}<circle cx="15" cy="7" r="1.6" fill="#ffd27a"/><circle cx="24" cy="12" r="1.4" fill="#ffd27a"/>`);
const LAMPS = [32, 43, 54, 65];

export default {
  kind: "negative",
  acc: "#6fdc8c",
  Scene: () => (
    <>
      <rect x="26" y="27" width="46" height="11" rx="2" fill="#1b1d22" stroke="#5b616b" strokeWidth="0.8" />
      {LAMPS.map((x, i) => (
        <g key={x}>
          <Move kind="swap" d={10} w={i * 0.4}>
            <circle cx={x + 2.4} cy="32.6" r="3.4" fill="#e5484d" />
          </Move>
          <Move kind="swap" d={10} w={-5 + i * 0.4}>
            <circle cx={x + 2.4} cy="32.6" r="3.4" fill="#6fdc8c" />
          </Move>
        </g>
      ))}
      <rect x="18" y="76" width="66" height="6" fill="#2b2f36" />
      <Figure x={34} y={78} s={1.75} shirt="#7ad3ff" arms="down" face="o" />
      <Move kind="nudge" d={6} vars={{ "--x": "2px", "--y": "-1px" }}>
        <path d="M39.4 65.8 L54 61" stroke="#7ad3ff" strokeWidth="2.6" strokeLinecap="round" />
      </Move>
      {[[56, 58], [60, 56.6], [64, 58], [58, 61], [62, 60.6]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="2.2" fill="#fff6dc" stroke="#c9a46a" strokeWidth="0.5" />)}
      <Tap kind="pop" origin="60px 66px" vars={{ "--k": "1.2" }}>
        <path d="M52 61 H68 L66 72 H54Z" fill="#f4f6f8" />
        <path d="M55 61 L56 72 M59 61 L59.4 72 M63 61 L62.6 72 M67 61 L65.4 72" stroke="#e5484d" strokeWidth="1.6" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 20]],
    colors: ["#ffffff", "#fff6dc", "#ffd27a"],
    fx: [{ motion: "wiggle", svg: POPCORN, w: 36, x: 12, y: -30, i: 1, c: "#fff6dc" }],
  },
};

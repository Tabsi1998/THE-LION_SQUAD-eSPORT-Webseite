import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Kabelknäuel mit Steckerenden, das leicht wackelt. Beim Antippen zieht es sich zusammen, ein Stecker ploppt heraus.

const LEAF = G.glyph("0 0 34 28", `<path d="M3 24 Q2 6 20 3 Q32 2 31 12 Q30 26 3 24Z" fill="#7ed957" stroke="#2f7a2a" stroke-width="1.4"/><path d="M4 23 Q16 14 28 7 M12 18 Q12 12 10 9 M19 14 Q21 10 20 6 M17 16 Q22 17 25 15" fill="none" stroke="#2f7a2a" stroke-width="1"/>`);
const CABLES = [
  ["#ff5a4e", "M26 46 C34 30 58 34 54 48 S32 66 44 58 S70 42 74 56"],
  ["#7ad3ff", "M28 64 C30 44 52 40 60 52 S46 70 38 56 S54 30 70 38"],
  ["#ffd27a", "M30 38 C46 46 40 66 56 62 S66 44 52 44 S36 54 50 70"],
  ["#6fdc8c", "M24 56 C40 58 44 36 58 40 S72 60 60 64"],
];

export default {
  kind: "negative",
  acc: "#ffd27a",
  Scene: () => (
    <>
      <Tap kind="squeeze" origin="50px 52px">
        <Move kind="wobble" d={14} origin="50px 52px">
          {CABLES.map(([color, d]) => <path key={color} d={d} stroke={color} strokeWidth="1.8" fill="none" strokeLinecap="round" />)}
          <rect x="22" y="44" width="5" height="4" rx="0.8" fill="#c9ced6" />
          <rect x="70.4" y="35.6" width="5" height="4" rx="0.8" fill="#c9ced6" />
          <rect x="46.6" y="69" width="6" height="4" rx="0.8" fill="#3a3f47" />
          <path d="M23.4 44 v-2 M25.6 44 v-2" stroke="#e8ecf2" strokeWidth="0.8" />
        </Move>
      </Tap>
      <Tap kind="fall" vars={{ "--x": "12px", "--y": "-14px", "--a": "140deg" }}>
        <path d="M74 56 h3" stroke="#ff5a4e" strokeWidth="1.8" strokeLinecap="round" />
        <rect x="76.4" y="54" width="5" height="4" rx="0.8" fill="#c9ced6" />
        <path d="M81.4 55 h1.6 M81.4 57 h1.6" stroke="#e8ecf2" strokeWidth="0.8" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["leaf", 10]],
    colors: ["#7ed957", "#3fae55", "#b8e986"],
    fx: [{ motion: "fall", svg: LEAF, w: 30, x: 6, i: 2, c: "#7ed957" }],
  },
};

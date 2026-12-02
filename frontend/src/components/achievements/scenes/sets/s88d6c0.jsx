import { Move } from "../geometry";
import { gold, metal, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [12, 6],
  flames: ["#0b6b40", "#3fd68a", "#e8ffb0"], ray: "#b8ffd9", wreath: "oak", wreathColor: "#5fbf6a", ribbon: "#0b6b40", plate: "#063a22", base: "#032415", metal: ["#f4ffb8", "#b8c84a", "#4a6a18"],
  gem: ["#5ff0a8", "#1fa86a", "#0b6b40", "#3fd68a", "#064a2c", "#169a5c", "#7affc0", "#0a5a36"], prism: ["#fff2b8", "#b8ffd9", "#ffe08a", "#d4ffb8", "#fff2b8", "#b8ffd9", "#ffe08a", "#d4ffb8"],
  Emblem: ({ uid }) => (
    <>
      <g filter={`url(#${uid}-glow)`}>
        <path d="M46 67 Q48 58 47 50 L53 50 Q52 58 54 67Z" {...gold(uid)} />
        <circle cx="50" cy="40" r="11" {...metal(uid, "#1f4a2a")} />
        <circle cx="39" cy="46" r="7.5" {...metal(uid, "#1f4a2a")} />
        <circle cx="61" cy="46" r="7.5" {...metal(uid, "#1f4a2a")} />
        <circle cx="50" cy="31" r="7" {...metal(uid, "#1f4a2a")} />
        <path d="M41 67 H59" stroke="#ffe8a8" strokeWidth="1.4" strokeLinecap="round" />
      </g>
      {range(3).map((i) => <Move key={i} kind="leaf" d={16} w={i * 5.4}><ellipse cx={44 + i * 6} cy="44" rx="1.8" ry="0.9" fill="#ffe08a" /></Move>)}
    </>
  ),
  Mark: () => (
    <>
      <Move kind="pulse" d={10}>
        <ellipse cx="50" cy="81.8" rx="2.4" ry="2.8" fill="#c98a3a" />
        <path d="M47.4 80.4 Q50 77.6 52.6 80.4Z" fill="#7a4a12" />
        <path d="M50 77.8v-1.6" stroke="#7a4a12" strokeWidth="0.7" />
      </Move>
      <path d="M36 82h7M57 82h7" stroke="#b8ffd9" strokeWidth="0.9" strokeLinecap="round" opacity="0.8" />
    </>
  ),
  burst: { parts: [["leaf", 16], ["dot", 6]], colors: ["#7fd88a", "#e8d36a", "#b8ffd9"], fx: [{ motion: "ring", svg: G.SPROUT, w: 130, c: "#b8ffd9" }] },
};

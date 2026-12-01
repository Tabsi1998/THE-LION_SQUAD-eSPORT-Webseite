import { star5 } from "../geometry";
import { BandYear, GOLD_WHITE, metal } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [24, 3],
  // Wie der Jahressieger (Demo), aber Imperial-Topas und ein blaues Band - die beiden sollen sich nicht verwechseln lassen.
  flames: ["#c98a12", "#ffd27a", "#ffffff"], ray: "#fff6cc", wreath: "palm", wreathColor: "gold", ribbon: "#1e3a8a", plate: "#4a2a04", base: "#2a1602", metal: GOLD_WHITE,
  gem: ["#ffcf70", "#e8902a", "#9a5206", "#ffb347", "#6a3a04", "#c9741a", "#ffe2a8", "#84480a"], prism: ["#ffffff", "#ffe8a8", "#ff9b3c", "#fff2b8", "#ffffff", "#ffe8a8", "#ffd27a", "#fff2b8"],
  Emblem: ({ uid }) => (
    <g filter={`url(#${uid}-glow)`}>
      <polygon points={star5(50, 42, 12)} {...metal(uid, "#6a4a08")} />
      <polygon points={star5(50, 42, 5)} fill="#ffffff" />
      <rect x="44" y="56" width="12" height="11" {...metal(uid, "#6a4a08")} />
      <rect x="33" y="60" width="11" height="7" {...metal(uid, "#6a4a08")} />
      <rect x="56" y="62" width="11" height="5" {...metal(uid, "#6a4a08")} />
      <text x="50" y="64.4" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="6" fill="#6a4a08">1</text>
    </g>
  ),
  Mark: BandYear,
  burst: { parts: [["star", 18], ["dot", 6]], colors: ["#fff6cc", "#ffd27a", "#ffffff"], fx: [{ motion: "sweep", svg: G.SPOTLIGHT, w: 60, y: -60, c: "#fff6cc" }] },
};

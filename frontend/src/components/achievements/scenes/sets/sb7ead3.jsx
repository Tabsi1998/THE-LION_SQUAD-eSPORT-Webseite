import { gold, GOLD_METAL } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [16, 4],
  flames: ["#b8860b", "#e3c04a", "#c8f08a"], ray: "#f5e6a0", wreath: "laurel", wreathColor: "#8fbf5a", ribbon: "#2e7d32", plate: "#4a3a05", base: "#2a2003", metal: GOLD_METAL,
  gem: ["#ffd84d", "#e0a800", "#9a6b00", "#ffc61a", "#6b4a00", "#c99400", "#fff08a", "#8a6000"], prism: ["#c8f08a", "#fff08a", "#ffd27a", "#c8f08a", "#fff08a", "#ffffff", "#ffd27a", "#c8f08a"],
  Emblem: ({ uid }) => (
    <g filter={`url(#${uid}-glow)`}>
      <path d="M28 46 L39 42 L47 46 L44 50 L37 52 Z" {...gold(uid)} />
      <path d="M72 46 L61 42 L53 46 L56 50 L63 52 Z" fill="#f5d27a" stroke="#5a3d05" strokeWidth="0.8" strokeLinejoin="round" />
      <path d="M38 52 Q44 60 50 58 Q56 60 62 52 L56 47 Q50 44 44 47 Z" {...gold(uid)} />
      <path d="M44 51 l3 3 M47 50 l3 3 M50 50 l3 3" stroke="#5a3d05" strokeWidth="0.6" strokeLinecap="round" />
      <path d="M26 44 L30 54 M74 44 L70 54" stroke="#2e7d32" strokeWidth="2.4" strokeLinecap="round" />
    </g>
  ),
  Mark: () => (
    <g fill="none" strokeWidth="1"><circle cx="47.6" cy="81.8" r="2.6" stroke="#fff2b8" /><circle cx="52.4" cy="81.8" r="2.6" stroke="#c8f08a" /></g>
  ),
  burst: { parts: [["heart", 12], ["dot", 8]], colors: ["#ff6b8a", "#ffd27a", "#c8f08a"], fx: [{ motion: "slam", svg: G.HANDS, w: 60, y: -44, c: "#ffd27a" }] },
};

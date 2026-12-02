import { Move } from "../geometry";
import { gold, GOLD_METAL } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [9, 7],
  flames: ["#14532d", "#22c55e", "#facc15"], ray: "#d9f99d", wreath: "oak", wreathColor: "#3f8f4a", ribbon: "#166534", plate: "#052e1c", base: "#031a10", metal: GOLD_METAL,
  gem: ["#34d399", "#047857", "#064e3b", "#12b886", "#022c22", "#059669", "#6ee7b7", "#065f46"], prism: ["#facc15", "#d9f99d", "#fff2b8", "#facc15", "#d9f99d", "#ffffff", "#fff2b8", "#d9f99d"],
  Emblem: ({ uid }) => (
    <>
    <g filter={`url(#${uid}-glow)`}>
      <path d="M30 66 L44 44 L50 52 L56 40 L70 66 Z" {...gold(uid)} />
      <path d="M52 47 L56 40 L60 47 L57 46 L55 48 Z" fill="#ffffff" />
      <path d="M56 40 V26" stroke="#5a3d05" strokeWidth="1.2" />
    </g>
    <Move kind="sway" d={8} vars={{ "--a": "5deg" }} origin="56px 27px">
      <path d="M56.6 26.6 H67 L64 30 L67 33.4 H56.6 Z" fill="#22c55e" stroke="#14532d" strokeWidth="0.5" />
    </Move>
    </>
  ),
  Mark: () => <g><path d="M48.4 78 V85.6" stroke="#fff2b8" strokeWidth="0.8" /><path d="M48.8 78.4 H53.8 L52.4 80 L53.8 81.6 H48.8Z" fill="#22c55e" /></g>,
  burst: { parts: [["chip", 14], ["dot", 6]], spread: [190, 350], colors: ["#8a5a2b", "#c9944f", "#facc15"], fx: [{ motion: "slam", svg: G.PENNANT, w: 30, y: -46, c: "#22c55e" }, { motion: "spin", svg: G.COMPASS, w: 30, x: 40, y: -20, i: 3, c: "#facc15" }] },
};

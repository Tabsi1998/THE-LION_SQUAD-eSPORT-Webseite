import { Move } from "../geometry";
import { GOLD_METAL } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [14, 5.4],
  flames: ["#c2410c", "#fb923c", "#a855f7"], ray: "#fed7aa", wreath: "vine", wreathColor: "#4d7c0f", ribbon: "#6b21a8", plate: "#2a0e05", base: "#1a0803", metal: GOLD_METAL,
  gem: ["#fb923c", "#ea580c", "#9a3412", "#f97316", "#7c2d12", "#c2410c", "#fdba74", "#431407"], prism: ["#c084fc", "#fdba74", "#ffffff", "#c084fc", "#fdba74", "#fde68a", "#c084fc", "#fdba74"],
  Emblem: ({ uid }) => (
    <>
      <g filter={`url(#${uid}-glow)`}>
        <path d="M50 37 Q52 32 55 31" stroke="#4d7c0f" strokeWidth="2" fill="none" strokeLinecap="round" />
        <ellipse cx="42" cy="51" rx="8" ry="13" fill="#ea580c" stroke="#7c2d12" strokeWidth="0.8" />
        <ellipse cx="58" cy="51" rx="8" ry="13" fill="#ea580c" stroke="#7c2d12" strokeWidth="0.8" />
        <ellipse cx="50" cy="51" rx="9" ry="14" fill="#f97316" stroke="#7c2d12" strokeWidth="0.8" />
      </g>
      <Move kind="pulse" d={4}>
        <path d="M40 46 L45 42 L46 48Z M60 46 L55 42 L54 48Z" fill="#fde68a" />
        <path d="M38 55 L42 58 L46 55 L50 59 L54 55 L58 58 L62 55 L58 61 Q50 64 42 61Z" fill="#fde68a" />
      </Move>
    </>
  ),
  Mark: () => <path d="M50 82 q-3 -3 -7 -1 q2 0.6 2.6 2.6 q1.6 -1.4 2.6 -0.6 q1 -2 1.8 -3 q0.8 1 1.8 3 q1 -0.8 2.6 0.6 q0.6 -2 2.6 -2.6 q-4 -2 -7 1z" fill="#fff2b8" />,
  burst: {
    parts: [["ember", 10], ["dot", 6]], colors: ["#fb923c", "#fde68a", "#a855f7"],
    fx: [{ motion: "glow", svg: G.RING("#fb923c", 5), w: 80, c: "#fb923c" }, ...[[-34, -30], [0, -50], [34, -30]].map(([x, y], i) => ({ motion: "rise", svg: G.BAT, w: 30, x, y, i: i * 2, c: "#a855f7" }))],
  },
};

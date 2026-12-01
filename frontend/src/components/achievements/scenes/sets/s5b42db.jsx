import { Move } from "../geometry";
import { gold, GOLD_METAL } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [15, 4.6],
  flames: ["#b45309", "#fbbf24", "#ffffff"], ray: "#ffe7b0", wreath: "palm", wreathColor: "gold", ribbon: "#92400e", plate: "#451a03", base: "#2a1002", metal: GOLD_METAL,
  gem: ["#fbbf24", "#d97706", "#92400e", "#f59e0b", "#78350f", "#b45309", "#fde68a", "#7c2d12"], prism: ["#ffffff", "#fde68a", "#ffd27a", "#ffffff", "#fde68a", "#fff2b8", "#ffd27a", "#ffffff"],
  Emblem: ({ uid }) => (
    <g filter={`url(#${uid}-glow)`}>
      {[[38, 48, 0.78], [50, 40, 1], [62, 48, 0.78]].map(([x, y, s], i) => (
        <g key={i} transform={`translate(${x} ${y}) scale(${s})`}>
          <path d="M-7 -8 H7 V-1 A7 7 0 0 1 -7 -1 Z" {...gold(uid)} />
          <path d="M-7 -6 H-10 A3 3 0 0 0 -7 0 M7 -6 H10 A3 3 0 0 1 7 0" fill="none" stroke="#fff0b0" strokeWidth="1.2" />
          <rect x="-2" y="6" width="4" height="4" {...gold(uid)} />
          <rect x="-6" y="10" width="12" height="3.4" rx="0.8" {...gold(uid)} />
        </g>
      ))}
      <path d="M30 66 H70" stroke="#ffe7b0" strokeWidth="1.2" strokeLinecap="round" />
    </g>
  ),
  Mark: () => [45, 50, 55].map((x, i) => <Move key={x} kind="pulse" d={9} w={i * 1.5}><polygon points={`${x},79 ${x + 1.8},81.8 ${x},84.6 ${x - 1.8},81.8`} fill="#fff2b8" /></Move>),
  burst: {
    parts: [["star", 10], ["confetti", 8]], colors: ["#fbbf24", "#fde68a", "#ffffff"],
    fx: [-44, 0, 44].flatMap((x, i) => [{ motion: "pop", svg: G.CUP("#fbbf24"), w: 26, x, y: -54, i: i * 3, c: "#fbbf24" }, { motion: "ring", svg: G.RING("#fde68a", 1.4), w: 40, x, y: -54, i: i * 3, c: "#fde68a" }]),
  },
};

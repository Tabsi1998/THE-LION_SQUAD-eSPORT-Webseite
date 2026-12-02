import { Move } from "../geometry";
import { gold, GOLD_METAL } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [20, 3.2],
  flames: ["#f9a8d4", "#fde68a", "#a7f3d0"], ray: "#fce7f3", wreath: "catkin", wreathColor: "#e5e7eb", ribbon: "#db2777", plate: "#500724", base: "#2f0415", metal: GOLD_METAL,
  gem: ["#fbcfe8", "#f472b6", "#9d174d", "#f9a8d4", "#831843", "#ec4899", "#fdf2f8", "#be185d"], prism: ["#fde68a", "#a7f3d0", "#ffffff", "#fde68a", "#a7f3d0", "#ffffff", "#fde68a", "#a7f3d0"],
  Emblem: ({ uid }) => (
    <>
      <g filter={`url(#${uid}-glow)`}>
        <path d="M43 32 L44.4 26 L47.6 29.4 L50 24 L52.4 29.4 L55.6 26 L57 32 Z" {...gold(uid)} />
      </g>
      {[[42, 45, "#f9a8d4"], [50, 42, "#a7f3d0"], [58, 45, "#fde68a"]].map(([x, y, c], i) => (
        <Move key={i} kind="hop" d={14} w={i * 1.6}><ellipse cx={x} cy={y} rx="4" ry="5.4" fill={c} stroke="#ffffff" strokeOpacity="0.6" strokeWidth="0.6" /></Move>
      ))}
      <g filter={`url(#${uid}-glow)`}>
        <path d="M33 52 H67 L63 66 H37 Z" {...gold(uid)} />
        <path d="M35 56 H65 M36 60 H64 M41 52 L40 66 M50 52 V66 M59 52 L60 66" stroke="#7a560a" strokeWidth="0.6" />
        <path d="M36 52 Q50 30 64 52" fill="none" stroke="#e3b23c" strokeWidth="1.4" />
      </g>
    </>
  ),
  Mark: () => <ellipse cx="50" cy="81.8" rx="2" ry="2.7" fill="#fde68a" stroke="#ffffff" strokeWidth="0.5" />,
  burst: {
    parts: [["dot", 10], ["confetti", 6]], colors: ["#f9a8d4", "#a7f3d0", "#fde68a", "#bfdbfe"],
    fx: [["#f9a8d4", -24], ["#a7f3d0", -8], ["#fde68a", 8], ["#bfdbfe", 24]].map(([c, x], i) => ({ motion: "rise", svg: G.EGG(c), w: 14, x, y: -26, i: i * 2, c })),
  },
};

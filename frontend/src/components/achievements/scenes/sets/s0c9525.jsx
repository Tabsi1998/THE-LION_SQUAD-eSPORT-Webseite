import { Move, polar } from "../geometry";
import { GOLD_WHITE, MarkText, metal, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [32, 1.8],
  flames: ["#a16207", "#e5e7eb", "#ffffff"], ray: "#fef3c7", wreath: "stars", wreathColor: "#fde68a", ribbon: "#1e3a8a", plate: "#0b1437", base: "#060b22", metal: GOLD_WHITE,
  gem: ["#1e3a8a", "#172554", "#0b1437", "#1d4ed8", "#0a0f2c", "#1e40af", "#3b5bdb", "#111c4e"], prism: ["#fde68a", "#ffffff", "#fde68a", "#e5e7eb", "#fde68a", "#ffffff", "#fde68a", "#e5e7eb"],
  Emblem: ({ uid }) => (
    <>
      {[[37, 33, "#ff7ab8"], [63, 31, "#7ad3ff"], [50, 25, "#fde68a"]].map(([x, y, c], i) => (
        <Move key={i} kind="twinkle" d={12} w={i * 3}>
          <g>{range(8).map((k) => { const [x2, y2] = polar(k * 45, 4, x, y); return <path key={k} d={`M${x} ${y}L${x2} ${y2}`} stroke={c} strokeWidth="0.8" strokeLinecap="round" />; })}</g>
        </Move>
      ))}
      <g filter={`url(#${uid}-glow)`}>
        <path d="M41 68 V44 L50 35 L59 44 V68 Z" {...metal(uid, "#6a4a08")} />
        <circle cx="50" cy="50" r="6.6" fill="#fffbe6" stroke="#6a4a08" strokeWidth="0.8" />
        <path d="M50 50 V44.6 M50 50 V45.6" stroke="#1d1a08" strokeWidth="1" strokeLinecap="round" />
        <rect x="47" y="60" width="6" height="8" rx="3" fill="#0b1437" />
      </g>
    </>
  ),
  Mark: ({ awardYear }) => <MarkText size={awardYear ? 6.2 : 5.4}>{awardYear || "00:00"}</MarkText>,
  burst: {
    parts: [["streak", 12], ["dot", 10]], colors: ["#fde68a", "#ff7ab8", "#7ad3ff", "#ffffff"],
    fx: [[-50, -40, "#ff7ab8"], [48, -50, "#7ad3ff"], [0, -72, "#fde68a"]].map(([x, y, c], i) => ({ motion: "pop", svg: G.FIREWORK(c), w: 40, x, y, i: i * 3, c })),
  },
};

import { Move, polar } from "../geometry";
import { gold, GOLD_METAL, MarkText, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [24, 2.4],
  flames: ["#991b1b", "#ef4444", "#fcd34d"], ray: "#fde68a", wreath: "fir", wreathColor: "#166534", ribbon: "#b91c1c", plate: "#3b0707", base: "#250404", metal: GOLD_METAL,
  gem: ["#dc2626", "#991b1b", "#5f0f0f", "#b91c1c", "#450a0a", "#7f1d1d", "#f87171", "#6b1212"], prism: ["#fcd34d", "#fde68a", "#ffffff", "#fcd34d", "#fde68a", "#ffffff", "#fcd34d", "#fde68a"],
  Emblem: ({ uid }) => (
    <>
      <ellipse cx="50" cy="62" rx="18" ry="5" fill="none" stroke="#166534" strokeWidth="4" />
      {range(10).map((i) => { const [x, y] = polar(i * 36, 18, 50, 62); return <circle key={i} cx={x} cy={y - 0.4 * (i % 2)} r="1" fill="#dc2626" />; })}
      <g filter={`url(#${uid}-glow)`}>
        {[36, 45, 55, 64].map((x, i) => <rect key={x} x={x - 2.2} y={44 + (i % 2) * 2} width="4.4" height={16 - (i % 2) * 2} rx="0.8" {...gold(uid)} />)}
      </g>
      {[36, 45, 55, 64].map((x, i) => (
        <Move key={x} kind="tongue" d={2.5} w={i * 0.6}><path d={`M${x} ${38.4 + (i % 2) * 2} Q${x + 2} ${41.4 + (i % 2) * 2} ${x} ${43.6 + (i % 2) * 2} Q${x - 2} ${41.4 + (i % 2) * 2} ${x} ${38.4 + (i % 2) * 2}Z`} fill="#fcd34d" /></Move>
      ))}
      <Move kind="twinkle" d={12}><path d="M50 26 L51.4 30 L55.4 31.4 L51.4 32.8 L50 36.8 L48.6 32.8 L44.6 31.4 L48.6 30Z" fill="#fff2b8" /></Move>
    </>
  ),
  Mark: () => <MarkText>24</MarkText>,
  burst: {
    parts: [["star", 8], ["ember", 10]], colors: ["#fcd34d", "#fde68a", "#ffffff"],
    fx: [...[-30, -10, 10, 30].map((x, i) => ({ motion: "pop", svg: G.CANDLE_STAR, w: 12, x, y: -44, i: i * 2, c: "#fcd34d" })), { motion: "pop", svg: G.CANDLE_STAR, w: 28, y: -70, i: 9, c: "#fff2b8" }],
  },
};

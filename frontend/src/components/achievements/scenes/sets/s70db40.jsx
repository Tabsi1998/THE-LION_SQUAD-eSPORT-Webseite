import { Move } from "../geometry";
import { gold, GOLD_METAL, MarkText } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [22, 2.2],
  flames: ["#4d7c0f", "#bef264", "#ffffff"], ray: "#ecfccb", wreath: "oak", wreathColor: "#84cc16", ribbon: "#3f6212", plate: "#1a2e05", base: "#101d03", metal: GOLD_METAL,
  gem: ["#d9f99d", "#84cc16", "#3f6212", "#a3e635", "#365314", "#65a30d", "#ecfccb", "#4d7c0f"], prism: ["#ffffff", "#ecfccb", "#fff2b8", "#ffffff", "#ecfccb", "#fff2b8", "#ffffff", "#d9f99d"],
  Emblem: ({ uid }) => (
    <>
      <g filter={`url(#${uid}-glow)`}>
        <path d="M45 32 H55 M46.5 32 V44 L36 62 Q34 67 39 67 H61 Q66 67 64 62 L53.5 44 V32" {...gold(uid)} />
        <path d="M39.6 57 H60.4 L63 62 Q64.6 65 61 65 H39 Q35.4 65 37 62 Z" fill="#bef264" opacity="0.9" />
      </g>
      {[[45, 60, 1.6], [51, 58, 1.2], [55, 61, 1.4], [48, 55, 1]].map(([x, y, r], i) => (
        <Move key={i} kind="rise" d={10} w={i * 2.5} vars={{ "--y": "-12px" }}><circle cx={x} cy={y} r={r} fill="none" stroke="#ffffff" strokeWidth="0.6" /></Move>
      ))}
    </>
  ),
  Mark: () => <MarkText size={7}>β</MarkText>,
  burst: {
    parts: [["bubble", 14]], colors: ["#bef264", "#ecfccb", "#ffffff"],
    fx: [[-30, -40], [10, -60], [34, -34], [-6, -76]].map(([x, y], i) => ({ motion: "pop", svg: G.FLASK_POP("#bef264"), w: 18, x, y, i: i * 2, c: "#bef264" })),
  },
};

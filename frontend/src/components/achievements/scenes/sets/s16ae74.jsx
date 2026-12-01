import { Glint, Move, polar } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#FFB3D9", glass: ["#2f5a3c", "#15281b", "#08110c"],
  Scene: () => (
    <>
      {[[24, 30, "#FFB3D9"], [74, 28, "#B3E5FF"], [30, 50, "#FFF3A6"], [76, 54, "#FFB3D9"]].map(([x, y, c], i) => (
        <g key={i}>
          {[0, 72, 144, 216, 288].map((a) => <circle key={a} cx={polar(a, 1.6, x, y)[0]} cy={polar(a, 1.6, x, y)[1]} r="1.2" fill={c} />)}
          <circle cx={x} cy={y} r="0.9" fill="#ffd27a" />
        </g>
      ))}
      <Glint x={50} y={20} r={1.6} fill="#fff6cc" />
      <path d="M10 84 Q30 76 50 80 T90 80 V100 H10Z" fill="#245a32" />
      <ellipse cx="50" cy="73" rx="18" ry="6.5" fill="#8a5a2b" />
      {range(9).map((i) => <path key={i} d={`M${34 + i * 4} 70 q2 3 ${i % 2 ? 4 : -3} 6`} stroke="#c9944f" strokeWidth="0.7" fill="none" />)}
      <Move kind="wobble" d={17} origin="50px 70px">
        <ellipse cx="50" cy="58" rx="9" ry="11.6" fill="#fff0f6" />
        <polyline points="41.4,55 44,52 47,55 50,52 53,55 56,52 58.6,55" fill="none" stroke="#ff7ab8" strokeWidth="1.4" strokeLinejoin="round" />
        <path d="M41.6 61.5 Q45 59.5 50 61.5 T58.4 61.5" fill="none" stroke="#ffd27a" strokeWidth="1.2" />
        {[[45, 65.6], [50, 66.6], [55, 65.6], [47, 48.6], [53, 48.6]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="0.9" fill="#7ad3ff" />)}
        <ellipse cx="46" cy="52" rx="2" ry="3.4" fill="#ffffff" opacity="0.55" />
      </Move>
      {range(7).map((i) => (
        <Move key={i} kind="sway" d={12 + (i % 3) * 2} w={-i} vars={{ "--a": "6deg" }} origin={`${30 + i * 6.6}px 82px`}>
          <path d={`M${30 + i * 6.6} 82 q${i % 2 ? 1 : -1} -6 ${i % 2 ? 3 : -2} -10`} stroke="#3faa5a" strokeWidth="1.1" fill="none" strokeLinecap="round" />
        </Move>
      ))}
    </>
  ),
  burst: { parts: [["dot", 14], ["confetti", 6]], colors: ["#FFB3D9", "#B3E5FF", "#FFF3A6", "#C8F7C5"], fx: [{ motion: "peek", svg: G.CHICK, w: 28, y: -26, c: "#FFE066" }] },
};

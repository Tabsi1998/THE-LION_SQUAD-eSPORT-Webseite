import { Glint, Move, polar, star5 } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#7CE38B", glass: ["#245a32", "#10281a", "#06120b"],
  Scene: () => (
    <>
      {range(7).map((i) => {
        const [x, y] = polar(200 + i * (140 / 6), 30, 50, 54);
        return <Move key={i} kind="chase" d={10} w={i * 1.43}><polygon points={star5(x, y, 2.7)} fill="#FFE066" /></Move>;
      })}
      <path d="M12 82 Q22 74 30 80 T50 78 T72 80 T90 78 V100 H12Z" fill="#1f6b34" />
      {range(9).map((i) => <path key={i} d={`M${18 + i * 8} 84 q1 -5 ${i % 2 ? 3 : -2} -8`} stroke="#2f8a46" strokeWidth="1" fill="none" />)}
      <path d="M50 59 Q52 70 56 80" stroke="#2c8a43" strokeWidth="1.8" fill="none" strokeLinecap="round" />
      <Move kind="sway" d={14} vars={{ "--a": "4deg" }} origin="50px 59px">
        <g transform="translate(50 59) rotate(45)">
          {[0, 90, 180, 270].map((a) => (
            <g key={a} transform={`rotate(${a})`}>
              <path d="M0 0 C -2 -3 -9 -5 -9 -10.5 C -9 -14.5 -4 -15.5 0 -11.5 C 4 -15.5 9 -14.5 9 -10.5 C 9 -5 2 -3 0 0Z" fill="#3fae55" stroke="#1d6b31" strokeWidth="0.6" />
              <path d="M0 -1 L0 -10" stroke="#8fe39f" strokeOpacity="0.6" strokeWidth="0.6" />
            </g>
          ))}
        </g>
        <circle cx="50" cy="59" r="5.6" fill="#1d6b31" />
        <text x="50" y="63" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="11" fill="#FFDA66" stroke="#5a3d05" strokeWidth="0.4">7</text>
      </Move>
      <Glint x={36} y={66} r={2} w={2} fill="#e8ffe8" />
      <Glint x={66} y={50} r={1.6} w={6} fill="#e8ffe8" />
    </>
  ),
  burst: { parts: [["leaf", 14], ["star", 7]], colors: ["#7CE38B", "#3fae55", "#FFE066"], fx: [{ motion: "spin", svg: G.CLOVER, w: 44, c: "#7CE38B" }] },
};

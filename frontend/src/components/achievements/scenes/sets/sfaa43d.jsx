import { flakePath, Glint, Move, polar } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#9fe3ff", glass: ["#2f6f9a", "#132c47", "#0a1626"], glassAt: [0.5, 0.3, 0.85],
  Scene: ({ uid }) => (
    <>
      {range(14).map((i) => (
        <Move key={i} kind="fall" d={(3.2 + (i % 4) * 0.6) / 0.24} w={-((i * 0.53) % 4) / 0.24} vars={{ "--y0": `${(i * 37) % 70}px` }}>
          <path d={flakePath(16 + ((i * 29) % 68), 6, i % 3 ? 1.4 : 2.2)} stroke="#fff" strokeWidth="0.55" strokeLinecap="round" opacity={i % 3 ? 0.65 : 0.95} />
        </Move>
      ))}
      <path d="M14 84 Q 30 74 50 80 T 86 82 V100 H14Z" fill="#d9f4ff" opacity="0.85" />
      <path d="M14 84 Q 30 74 50 80 T 86 82" fill="none" stroke="#fff" strokeWidth="0.8" />
      <circle cx="50" cy="46" r="16" fill="#e8fbff" opacity="0.18" filter={`url(#${uid}-soft)`} />
      <Move kind="spin" d={37.5} origin="50px 46px">
        <g>
          <path d={flakePath(50, 46, 15)} stroke="#e8fbff" strokeWidth="2" strokeLinecap="round" />
          {[0, 60, 120, 180, 240, 300].map((a) => {
            const [x, y] = polar(a - 90, 10, 50, 46);
            const [ax, ay] = polar(a - 60, 3);
            const [bx, by] = polar(a - 120, 3);
            return <path key={a} d={`M${x} ${y}l${ax - 50} ${ay - 50}M${x} ${y}l${bx - 50} ${by - 50}`} stroke="#e8fbff" strokeWidth="1.4" strokeLinecap="round" />;
          })}
          <circle cx="50" cy="46" r="2.4" fill="#fff" />
        </g>
      </Move>
      <Move kind="float" d={11}>
        <path d="M43 27 L44.5 21 L47.5 24.5 L50 19.5 L52.5 24.5 L55.5 21 L57 27 Z" fill={`url(#${uid}-gold)`} stroke="#fff6cc" strokeWidth="0.4" />
        <circle cx="50" cy="25" r="0.9" fill="#9fe3ff" />
      </Move>
      {[16, 24, 33, 67, 76, 84].map((x, i) => <path key={x} d={`M${x - 2} 14 L${x + 2} 14 L${x} ${20 + (i % 3) * 3}Z`} fill="#e8fbff" opacity="0.8" />)}
      {range(9).map((i) => <Glint key={i} x={20 + i * 7.5} y={83 + (i % 2) * 2} r={0.9} w={i * 1.25} />)}
    </>
  ),
  burst: { parts: [["flake", 18], ["dot", 8]], colors: ["#ffffff", "#bdeefa", "#9fe3ff"], fx: [{ motion: "ring", svg: G.FROST, w: 150, c: "#bdeefa" }, { motion: "ring", svg: G.FROST, w: 150, i: 1, c: "#bdeefa", rotate: 30 }] },
};

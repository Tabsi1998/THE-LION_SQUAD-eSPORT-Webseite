import { Glint, Move, polar } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#FFD27A", glass: ["#3d3216", "#1d170a", "#0c0904"],
  Scene: () => {
    const board = (
      <>
        <rect x="-14" y="-9" width="28" height="18" rx="2" fill="#1b1508" stroke="#FFD27A" strokeWidth="1" />
        <text x="0" y="4" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="11" fill="#FFD27A">2:1</text>
      </>
    );
    return (
      <>
        {[0, 1, 2].map((k) => {
          const r = 17 + k * 5.5;
          const [ax, ay] = polar(-32, r, 50, 54);
          const [bx, by] = polar(32, r, 50, 54);
          const [cx, cy] = polar(148, r, 50, 54);
          const [dx, dy] = polar(212, r, 50, 54);
          return (
            <Move key={k} kind="chase" d={9} w={k * 1.5}>
              <path d={`M${ax} ${ay} A ${r} ${r} 0 0 1 ${bx} ${by} M${cx} ${cy} A ${r} ${r} 0 0 1 ${dx} ${dy}`} fill="none" stroke="#FFD27A" strokeWidth="1.2" strokeLinecap="round" />
            </Move>
          );
        })}
        <g transform="translate(65 34) scale(0.56)" opacity="0.22">{board}</g>
        <g transform="translate(58.5 42) scale(0.76)" opacity="0.45">{board}</g>
        <path d="M44 63 V80 M56 63 V80" stroke="#6b5520" strokeWidth="1.6" />
        <g transform="translate(50 54)">{board}</g>
        <path d="M30 80 H70" stroke="#6b5520" strokeWidth="1.2" />
        <Glint x={26} y={30} r={1.8} fill="#fff2b8" />
        <Glint x={78} y={66} r={1.5} w={4} fill="#fff2b8" />
      </>
    );
  },
  burst: {
    parts: [["dot", 10]], colors: ["#FFD27A", "#fff2b8"],
    fx: [{ motion: "rise", svg: G.SCOREBOARD, w: 44, y: -30, i: 0, c: "#FFD27A" }, { motion: "rise", svg: G.SCOREBOARD, w: 34, y: -50, i: 3, c: "#FFD27A" },
      { motion: "rise", svg: G.SCOREBOARD, w: 24, y: -66, i: 6, c: "#FFD27A" }, { motion: "ring", svg: G.RING("#FFD27A", 1.4), w: 80, i: 1, c: "#FFD27A" }],
  },
};

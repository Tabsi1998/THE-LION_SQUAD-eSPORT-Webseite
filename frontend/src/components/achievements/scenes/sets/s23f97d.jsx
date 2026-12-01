import { Glint, Move } from "../geometry";
import { Lion, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#FF8A5B", glass: ["#5a1e22", "#2a0d10", "#120507"],
  Scene: () => (
    <>
      {range(8).map((i) => <polygon key={i} points={`50,6 ${i * 12.5},72 ${(i + 1) * 12.5},72`} fill={i % 2 ? "#f1e3c8" : "#b3262e"} opacity="0.5" />)}
      <path d="M8 72 H92 V100 H8Z" fill="#2a0d10" />
      <path d="M14 26 Q50 40 86 26" fill="none" stroke="#e3b23c" strokeWidth="0.8" />
      {range(7).map((i) => {
        const x = 20 + i * 10;
        const y = 26 + 14 * (1 - ((x - 50) / 36) ** 2) * 0.55;
        return <Move key={i} kind="chase" d={10} w={i * 1.43}><circle cx={x} cy={y + 1.5} r="1.3" fill="#FFE066" /></Move>;
      })}
      <polygon points="44,8 56,8 70,80 30,80" fill="#fff6cc" opacity="0.07" />
      {/* Reifen */}
      <ellipse cx="47" cy="55" rx="3.6" ry="9.5" fill="none" stroke="#FF8A5B" strokeWidth="1.8" />
      <ellipse cx="47" cy="55" rx="3.6" ry="9.5" fill="none" stroke="#FFE066" strokeWidth="0.6" strokeDasharray="1.2 1.6" />
      {/* zwei Podeste */}
      {[[34, 77, 9], [57, 79, 7]].map(([x, y, r], i) => (
        <g key={i}>
          <rect x={x - r} y={y} width={r * 2} height="8" fill="#b3262e" />
          <path d={`M${x - r * 0.4} ${y} V${y + 8} M${x + r * 0.4} ${y} V${y + 8}`} stroke="#f1e3c8" strokeWidth="1.2" />
          <ellipse cx={x} cy={y} rx={r} ry="2.4" fill="#e3b23c" stroke="#7a560a" strokeWidth="0.5" />
        </g>
      ))}
      <Move kind="jump" d={21}>
        <ellipse cx="37.5" cy="72" rx="6" ry="3.6" fill="#e0a048" />
        <path d="M43 71 q3 -1 3 -4" fill="none" stroke="#e0a048" strokeWidth="1" strokeLinecap="round" />
        <Lion x={33} y={66} s={0.72} />
      </Move>
      <Glint x={22} y={44} r={1.6} fill="#fff2b8" />
      <Glint x={78} y={48} r={1.4} w={5} fill="#fff2b8" />
    </>
  ),
  burst: {
    parts: [["confetti", 18]], colors: ["var(--tls-brand)", "#ffffff", "#FFD27A", "#FF8A5B"],
    fx: [{ motion: "ring", svg: G.ROAR, w: 60, y: -30, i: 0, c: "#FF8A5B" }, { motion: "ring", svg: G.ROAR, w: 60, y: -30, i: 2, c: "#FFD27A" }],
  },
};

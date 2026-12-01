import { Glint, Move } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#F4F1DE", glass: ["#24305a", "#101630", "#070a17"],
  Scene: ({ uid }) => (
    <>
      {range(12).map((i) => <Glint key={i} x={16 + ((i * 37) % 68)} y={16 + ((i * 23) % 34)} r={i % 3 ? 0.9 : 1.4} w={(i * 1.7) % 10} d={9 + (i % 4) * 2} />)}
      <defs><radialGradient id={`${uid}-halo`}><stop offset="0.55" stopColor="#fffbe6" stopOpacity="0.6" /><stop offset="1" stopColor="#fffbe6" stopOpacity="0" /></radialGradient></defs>
      <Move kind="glow" d={16}><circle cx="50" cy="40" r="24" fill={`url(#${uid}-halo)`} /></Move>
      <circle cx="50" cy="40" r="14" fill="#f4f1de" />
      {[[45, 35, 2.6], [55, 44, 3.2], [53, 33, 1.4], [44, 46, 1.8], [58, 37, 1.1]].map(([x, y, r], i) => <circle key={i} cx={x} cy={y} r={r} fill="#d9d3b5" />)}
      <Move kind="drift" d={40} vars={{ "--x": "18px" }}>
        <ellipse cx="34" cy="44" rx="12" ry="2.6" fill="#2d3766" opacity="0.85" />
        <ellipse cx="42" cy="42" rx="7" ry="2.2" fill="#2d3766" opacity="0.85" />
      </Move>
      <Move kind="drift" d={52} w={-20} vars={{ "--x": "-12px" }}>
        <ellipse cx="66" cy="50" rx="10" ry="2.2" fill="#323d70" opacity="0.8" />
      </Move>
      <path d="M10 80 L24 64 L32 70 L44 56 L56 70 L64 62 L76 72 L90 66 V100 H10Z" fill="#0c1024" />
      <path d="M44 56 L48 60.6 L45 60 L42 58.4Z M24 64 L27.4 67.6 L24.6 67 L21.6 66.6Z" fill="#cfd8ff" opacity="0.8" />
      <path d="M70 76 l2 -6 2 6z M76 78 l1.6 -5 1.6 5z" fill="#070a17" />
    </>
  ),
  burst: { parts: [["star", 14], ["dot", 6]], colors: ["#F4F1DE", "#fffbe6", "#9fb7ff"], fx: [{ motion: "glow", svg: G.RING("#fffbe6", 6), w: 70, c: "#F4F1DE" }, { motion: "rise", svg: G.HOWL, w: 34, y: -30, i: 2, c: "#F4F1DE" }] },
};

import { Move, polar } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#C9B6FF", glass: ["#2e2357", "#15102b", "#080616"],
  Scene: () => {
    const spiral = range(90).map((i) => {
      const t = (i / 89) * Math.PI * 6;
      const r = 2 + 1.5 * t;
      return polar((t * 180) / Math.PI, r).join(",");
    }).join(" ");
    return (
      <>
        <Move kind="spin" d={62} origin="50px 50px"><polyline points={spiral} fill="none" stroke="#C9B6FF" strokeOpacity="0.32" strokeWidth="0.8" /></Move>
        {range(12).map((i) => {
          const [x1, y1] = polar(i * 30 - 90, 33);
          const [x2, y2] = polar(i * 30 - 90, 35.5);
          return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#C9B6FF" strokeOpacity="0.35" strokeWidth="0.8" />;
        })}
        <rect x="21" y="35" width="27" height="30" rx="2" fill="#f4f1ff" stroke="#8f7bd6" strokeWidth="0.6" />
        <rect x="21" y="35" width="27" height="8" rx="2" fill="#b04a6a" />
        <rect x="21" y="40" width="27" height="3" fill="#b04a6a" />
        <text x="34.5" y="41.4" textAnchor="middle" fontFamily="sans-serif" fontWeight="700" fontSize="4.6" letterSpacing="0.6" fill="#ffffff">FEB</text>
        <text x="34.5" y="59" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="14" fill="#2a1d4a">29</text>
        <circle cx="27" cy="34.6" r="1.2" fill="#4a3a80" />
        <circle cx="42" cy="34.6" r="1.2" fill="#4a3a80" />
        <path d="M48 58 L48 65 L42 65Z" fill="#d8d0f5" />
        <Move kind="flip" d={25} origin="67px 52px">
          <rect x="59.5" y="39.5" width="15" height="2.2" rx="1" fill="#c9a46a" />
          <rect x="59.5" y="62.3" width="15" height="2.2" rx="1" fill="#c9a46a" />
          <path d="M61 41.7 H73 L67 52 L73 62.3 H61 L67 52Z" fill="#C9B6FF" fillOpacity="0.2" stroke="#e8dcff" strokeWidth="0.7" />
          <path d="M63 44 H71 L67 50Z" fill="#ffd27a" />
          <path d="M62.6 62.3 Q67 56 71.4 62.3Z" fill="#ffd27a" />
          <path d="M67 51 V58" stroke="#ffd27a" strokeWidth="0.5" />
        </Move>
      </>
    );
  },
  burst: { parts: [["page", 10], ["star", 6]], colors: ["#f4f1ff", "#C9B6FF", "#ffd27a"], fx: [{ motion: "spin-back", svg: G.CLOCK, w: 46, c: "#C9B6FF" }] },
};

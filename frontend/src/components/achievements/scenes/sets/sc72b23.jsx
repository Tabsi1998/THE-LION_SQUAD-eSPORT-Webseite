import { Glint, Move } from "../geometry";
import { Lion, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#FFB86B", glass: ["#4a3520", "#21170c", "#0c0805"],
  Scene: () => (
    <>
      <text x="50" y="33" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="17" letterSpacing="1" fill="#FFB86B" opacity="0.12">404</text>
      {[[22, 24], [78, 30], [64, 16]].map(([x, y], i) => <Glint key={i} x={x} y={y} r={1.6} w={i * 3} fill="#ffe3b0" />)}
      <path d="M10 79 Q30 72 50 76 T90 74 V100 H10Z" fill="#2a1d10" />
      <path d="M40 80 Q52 84 64 80" fill="none" stroke="#FFB86B" strokeOpacity="0.4" strokeWidth="0.9" strokeDasharray="1.6 1.8" />
      {/* Wegweiser: drei Arme, einer wackelt unschlüssig */}
      <rect x="63" y="34" width="2.6" height="46" rx="0.8" fill="#8a5a2b" />
      <polygon points="63,37 50,37 46.5,40.5 50,44 63,44" fill="#c98a4b" stroke="#6b4320" strokeWidth="0.5" />
      <Move kind="sway" d={9} vars={{ "--a": "9deg" }} origin="64.3px 49.5px">
        <polygon points="65.6,46.5 79,46.5 82.5,49.5 79,52.5 65.6,52.5" fill="#b37a40" stroke="#6b4320" strokeWidth="0.5" />
        <path d="M68 49.5 H77" stroke="#6b4320" strokeWidth="0.5" />
      </Move>
      <polygon points="63,55.5 52,55.5 48.5,58.5 52,61.5 63,61.5" fill="#c98a4b" stroke="#6b4320" strokeWidth="0.5" />
      <path d="M52 40.5 H60 M54 58.5 H61" stroke="#6b4320" strokeWidth="0.5" />
      {/* der kleine Löwe mit der Karte */}
      <path d="M44 74 q5 -1 6 -6" fill="none" stroke="#e0a048" strokeWidth="1.2" strokeLinecap="round" />
      <circle cx="50" cy="67.6" r="1.2" fill="#c4721e" />
      <ellipse cx="38" cy="74" rx="8" ry="5" fill="#e0a048" />
      <Lion x={33} y={63} s={0.95} />
      <polygon points="31,70 40,68 46,70.5 46,78 40,76 31,78" fill="#f4e3b5" stroke="#8a6a3a" strokeWidth="0.5" />
      <path d="M40 68 V76" stroke="#8a6a3a" strokeWidth="0.4" />
      <path d="M33 74 Q36 71 38 73 T44 72" fill="none" stroke="#c0392b" strokeWidth="0.5" strokeDasharray="0.8 0.8" />
      <path d="M43 72.5 l1.4 1.4 m0 -1.4 l-1.4 1.4" stroke="#c0392b" strokeWidth="0.6" />
      <Move kind="pulse" d={9}>
        <text x="33" y="50" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="9" fill="#FFB86B">?</text>
      </Move>
    </>
  ),
  burst: {
    parts: [["dot", 8], ["leaf", 6]], colors: ["#FFB86B", "#ffe3b0", "#c98a4b"],
    fx: [{ motion: "spin", svg: G.COMPASS, w: 46, c: "#FFB86B" },
      ...range(6).map((i) => ({ motion: "pop", svg: G.PAW, w: 14, x: Math.round(Math.cos((i * 60 - 90) * Math.PI / 180) * 62), y: Math.round(Math.sin((i * 60 - 90) * Math.PI / 180) * 62), i: i + 1, c: "#FFB86B" }))],
  },
};

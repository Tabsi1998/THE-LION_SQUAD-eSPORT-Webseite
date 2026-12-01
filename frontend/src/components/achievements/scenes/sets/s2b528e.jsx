import { Move } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#F5D08A", glass: ["#40361f", "#1d180d", "#0b0905"],
  Scene: () => {
    const route = [[24, 70], [31, 61], [39, 52], [50, 54], [60, 47], [68, 39]];
    return (
      <>
        <path d="M17 26 L30 24 L44 27 L58 24 L72 26 L84 25 L83 40 L85 55 L83 77 L66 78 L50 76 L34 78 L18 77 L16 60 L18 44 Z" fill="#e9d3a0" stroke="#8a6a3a" strokeWidth="0.8" />
        <path d="M17 26 L30 24 L44 27 L58 24 L72 26 L84 25 L83 40 L85 55 L83 77 L66 78 L50 76 L34 78 L18 77 L16 60 L18 44 Z" fill="none" stroke="#c9a868" strokeWidth="3" strokeOpacity="0.35" />
        <path d="M22 38 L27 31 L32 38 M28 40 L33 33 L38 40" fill="none" stroke="#8a6a3a" strokeWidth="0.8" />
        <path d="M60 64 Q66 60 70 66 T80 66" fill="none" stroke="#5a8fb8" strokeWidth="1.2" />
        {[[42, 34], [46, 37], [76, 54]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="2" fill="#6b8a3a" />)}
        <path d="M24 70 C30 64 30 56 39 52 S55 58 60 47 S66 38 74 35" fill="none" stroke="#7a3b1a" strokeWidth="1" strokeDasharray="2 1.6" />
        {route.map(([x, y], i) => <Move key={i} kind="chase" d={12} w={i * 2}><circle cx={x} cy={y} r="1.5" fill="#c0392b" /></Move>)}
        <path d="M72 32.5 l4.5 4.5 M76.5 32.5 l-4.5 4.5" stroke="#c0392b" strokeWidth="1.6" strokeLinecap="round" />
        <circle cx="68" cy="66" r="7.5" fill="#f4e3b5" stroke="#8a6a3a" strokeWidth="0.8" />
        <path d="M68 58.5 V60 M68 72 V73.5 M60.5 66 H62 M74 66 H75.5" stroke="#8a6a3a" strokeWidth="0.8" />
        <Move kind="sway" d={10} vars={{ "--a": "24deg" }} origin="68px 66px">
          <polygon points="68,60 69.6,66 68,72 66.4,66" fill="#fff4dd" stroke="#8a6a3a" strokeWidth="0.3" />
          <polygon points="68,60 69.6,66 66.4,66" fill="#c0392b" />
        </Move>
        <circle cx="68" cy="66" r="0.9" fill="#3a2a10" />
      </>
    );
  },
  burst: { parts: [["dot", 10], ["star", 4]], colors: ["#F5D08A", "#c0392b", "#fff2b8"], fx: [{ motion: "spin", svg: G.COMPASS, w: 46, c: "#F5D08A" }, { motion: "pop", svg: G.FLAG, w: 22, x: 34, y: -38, i: 5, c: "#c0392b" }] },
};

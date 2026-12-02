import { Move, polar } from "../geometry";
import { IRON, metal, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [12, 5],
  flames: ["#7a1206", "#ff7a1a", "#fff3d6"], ray: "#ffb070", wreath: "oak", wreathColor: "#8d949e", ribbon: "#5b636e", plate: "#1f2329", base: "#14171b", metal: IRON,
  gem: ["#6b7280", "#374151", "#1f2937", "#4b5563", "#111827", "#3f4652", "#9ca3af", "#2b3038"], prism: ["#ff9b3c", "#ffd27a", "#ff7a1a", "#ffd27a", "#ff9b3c", "#fff3d6", "#ff7a1a", "#ffb070"],
  Emblem: ({ uid }) => (
    <g filter={`url(#${uid}-glow)`}>
      <path d="M34 34 H66 V50 Q66 62 50 69 Q34 62 34 50 Z" {...metal(uid, "#1f2329")} />
      {[[37, 37], [63, 37], [37, 52], [63, 52], [50, 65]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="1.1" fill="#eef1f4" stroke="#3a3f47" strokeWidth="0.4" />)}
      <g transform="translate(50 49)">
        <polygon points={range(20).map((i) => polar(i * 18, i % 2 ? 7.4 : 9.4, 0, 0).join(",")).join(" ")} fill="#c4721e" stroke="#5a3d05" strokeWidth="0.5" />
        <circle r="6" fill="#f2b25a" />
        <circle cx="-2.2" cy="-1" r="0.8" fill="#2a1606" /><circle cx="2.2" cy="-1" r="0.8" fill="#2a1606" />
        <path d="M-1.4 1.4 L1.4 1.4 L0 2.9Z" fill="#6b2f12" />
      </g>
    </g>
  ),
  Mark: () => range(12).map((i) => (
    <g key={i}>
      <circle cx={39 + i * 2} cy="82" r="0.95" fill="#ffe1c2" opacity="0.55" />
      <Move kind="chase" d={14} w={i * 1.17}><circle cx={39 + i * 2} cy="82" r="0.95" fill="#ffffff" /></Move>
    </g>
  )),
  burst: { parts: [["ember", 24], ["chip", 8]], spread: [200, 340], colors: ["#ffb070", "#ff7a1a", "#fff3d6"], fx: [{ motion: "slam", svg: G.HAMMER, w: 40, y: -52, c: "#ffb070" }] },
};

import { Move, star5 } from "../geometry";
import { metal, SILVER } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [30, 1.6],
  flames: ["#1e3a8a", "#9fb3d9", "#ffffff"], ray: "#d6e4ff", wreath: "stars", wreathColor: "#e8eef8", ribbon: "#1e3a8a", plate: "#0a1a4d", base: "#071233", metal: SILVER,
  gem: ["#4f7bff", "#1e40af", "#0f2366", "#3b63e0", "#0a1a4d", "#2a4fc9", "#7aa0ff", "#132c80"], prism: ["#ffffff", "#d6e4ff", "#a8c4ff", "#ffffff", "#c7d7ff", "#e8eef8", "#a8c4ff", "#ffffff"],
  Emblem: ({ uid }) => (
    <g filter={`url(#${uid}-glow)`}>
      <path d="M32 42 L50 31 L68 42 Z" {...metal(uid, "#2a3550")} />
      <polygon points={star5(50, 38.6, 3)} fill="#fff6cc" />
      <rect x="32" y="42" width="36" height="3" {...metal(uid, "#2a3550")} />
      {[36, 44, 52, 60].map((x) => <rect key={x} x={x} y="45.5" width="4" height="15" {...metal(uid, "#2a3550")} />)}
      <rect x="31" y="61" width="38" height="2.6" {...metal(uid, "#2a3550")} />
      <rect x="29" y="63.6" width="42" height="2.6" {...metal(uid, "#2a3550")} />
    </g>
  ),
  Mark: () => <Move kind="pulse" d={10}><polygon points={star5(50, 81.6, 3.6)} fill="#ffffff" /></Move>,
  burst: { parts: [["star", 18]], colors: ["#ffffff", "#d6e4ff", "#7aa0ff"], fx: [{ motion: "pop", svg: G.CONSTELLATION, w: 90, y: -64, c: "#d6e4ff" }] },
};

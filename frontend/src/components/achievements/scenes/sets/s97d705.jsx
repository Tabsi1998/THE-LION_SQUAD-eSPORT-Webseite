import { Move } from "../geometry";
import { range, SILVER } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [20, 2.8],
  flames: ["#5b21b6", "#d946ef", "#ffffff"], ray: "#e9d5ff", wreath: "laurel", wreathColor: "#d1d5db", ribbon: "#6d28d9", plate: "#2e1065", base: "#1c0a40", metal: SILVER,
  gem: ["#a970ff", "#7c3aed", "#4c1d95", "#9146ff", "#2e1065", "#6d28d9", "#c4a3ff", "#3b0f80"], prism: ["#ff7ab8", "#e9d5ff", "#ffffff", "#ff7ab8", "#e9d5ff", "#ffffff", "#ffb3d9", "#e9d5ff"],
  Emblem: ({ uid }) => (
    <>
    <g filter={`url(#${uid}-glow)`}>
      <path d="M50 36 L42 66 M50 36 L58 66 M44.6 56 H55.4 M46.4 48 H53.6" stroke={`url(#${uid}-em)`} strokeWidth="2" strokeLinecap="round" fill="none" />
      <circle cx="50" cy="35" r="2.6" fill="#ff3b5c" />
      <circle cx="61" cy="59" r="6" fill="#9146ff" stroke="#ffffff" strokeWidth="1" />
      <path d="M58 59 L60.4 61.4 L64.4 56.6" stroke="#ffffff" strokeWidth="1.5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </g>
    {[0, 1].map((k) => (
      <Move key={k} kind="chase" d={8} w={k * 1.6}>
        <path d={`M${43 - k * 4} ${30 - k * 2} Q${41 - k * 4} 35 ${43 - k * 4} ${40 + k * 2} M${57 + k * 4} ${30 - k * 2} Q${59 + k * 4} 35 ${57 + k * 4} ${40 + k * 2}`} stroke="#e9d5ff" strokeWidth="1.2" fill="none" strokeLinecap="round" />
      </Move>
    ))}
    </>
  ),
  Mark: () => <Move kind="pulse" d={5}><circle cx="50" cy="81.8" r="2.4" fill="#ff3b5c" /></Move>,
  burst: { parts: [["heart", 14]], colors: ["#ff3b5c", "#ff7ab8", "#e9d5ff"], fx: range(3).map((i) => ({ motion: "ring", svg: G.LIVE_WAVE, w: 70, i: i * 2, c: "#ff3b5c" })) },
};

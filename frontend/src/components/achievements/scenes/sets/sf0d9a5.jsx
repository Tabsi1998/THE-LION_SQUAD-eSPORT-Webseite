import { Move } from "../geometry";
import { BandYear, GOLD_WHITE, metal } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [24, 2.4],
  flames: ["#c98a12", "#ffd27a", "#ffffff"], ray: "#fff6cc", wreath: "palm", wreathColor: "gold", ribbon: "#a3120a", plate: "#4a3004", base: "#2a1b02", metal: GOLD_WHITE,
  gem: ["#ffe08a", "#e3a21c", "#9a6a06", "#ffc94a", "#6a4604", "#c98a12", "#fff0b0", "#845a05"], prism: ["#ffffff", "#ffe8a8", "#ff9b3c", "#fff2b8", "#ffffff", "#ffe8a8", "#ffd27a", "#fff2b8"],
  Emblem: ({ uid }) => (
    <>
      <Move kind="pulse" d={12}><path d="M42 30 L36 4 L64 4 L58 30Z" fill="#fff6cc" opacity="0.35" /></Move>
      <g filter={`url(#${uid}-glow)`}>
        <path d="M38 33 H62 V43 A12 12 0 0 1 50 55 A12 12 0 0 1 38 43 Z" {...metal(uid, "#6a4a08")} />
        <path d="M38 36 H33 A5 5 0 0 0 38 46 M62 36 H67 A5 5 0 0 1 62 46" fill="none" stroke="#fff0b0" strokeWidth="2.2" />
        <rect x="47" y="55" width="6" height="6" {...metal(uid, "#6a4a08")} />
        <rect x="40" y="61" width="20" height="5" rx="1" {...metal(uid, "#6a4a08")} />
        <path d="M50 38 l1.4 2.8 3 .4-2.2 2.1.5 3-2.7-1.4-2.7 1.4.5-3-2.2-2.1 3-.4z" fill="#fff8d8" />
      </g>
    </>
  ),
  Mark: BandYear,
  burst: { parts: [["confetti", 22], ["coin", 6]], colors: ["#fff2b8", "#ffd27a", "#ffffff", "#ff6b5e", "var(--tls-brand)"], fx: [{ motion: "glow", svg: G.BEAM, w: 70, y: -64, c: "#fff6cc" }] },
};

import { Move } from "../geometry";
import { gold, GOLD_METAL, Stars3 } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [18, 3.5],
  flames: ["#b3150c", "#ff5a2e", "#ffd27a"], ray: "#ffd27a", wreath: "laurel", wreathColor: "gold", ribbon: "#c8231b", plate: "#5a0805", base: "#3a0503", metal: GOLD_METAL,
  gem: ["#ff5a4e", "#c41a10", "#8a0d07", "#e0362c", "#5e0805", "#b3150c", "#ff3b2e", "#7a0b06"], prism: ["#ffd27a", "#ff9b3c", "#ff5fb8", "#ffd27a", "#ff9b3c", "#ffe8a8", "#ff7a3c", "#ffb199"],
  Emblem: ({ uid }) => (
    <>
    <g filter={`url(#${uid}-glow)`}>
      <path d="M33 61 L30 39 L40 47 L50 33 L60 47 L70 39 L67 61 Z" {...gold(uid)} />
      <rect x="32" y="61" width="36" height="5" rx="1" {...gold(uid)} />
      <circle cx="50" cy="52" r="3" fill="#ff3b2e" stroke="#fff2b8" strokeWidth="0.8" />
      <circle cx="40.5" cy="55" r="2" fill="#4fd1ff" stroke="#fff2b8" strokeWidth="0.6" />
      <circle cx="59.5" cy="55" r="2" fill="#4fd1ff" stroke="#fff2b8" strokeWidth="0.6" />
      <circle cx="30" cy="39" r="1.6" fill="#fff2b8" /><circle cx="50" cy="33" r="1.8" fill="#fff2b8" /><circle cx="70" cy="39" r="1.6" fill="#fff2b8" />
    </g>
    <Move kind="gem" d={10}><circle cx="50" cy="52" r="3" fill="#ffffff" /></Move>
    </>
  ),
  Mark: Stars3,
  burst: { parts: [["ember", 22], ["dot", 8]], colors: ["#ffd27a", "#ff5a2e", "#fff2b8"], fx: [{ motion: "ring", svg: G.FLAMERING, w: 150, c: "#ff5a2e" }] },
};

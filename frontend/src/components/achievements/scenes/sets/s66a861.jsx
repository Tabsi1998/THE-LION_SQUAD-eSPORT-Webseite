import { Move } from "../geometry";
import { metal, SILVER } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [26, 2],
  flames: ["#7c3aed", "#f472b6", "#ffffff"], ray: "#f5d0fe", wreath: "stars", wreathColor: "#f5d0fe", ribbon: "#7e22ce", plate: "#2e1065", base: "#1c0a40", metal: SILVER,
  gem: ["#e9d5ff", "#c084fc", "#7e22ce", "#d8b4fe", "#581c87", "#a855f7", "#f3e8ff", "#6b21a8"], prism: ["#ffffff", "#fbcfe8", "#f5d0fe", "#ffffff", "#fbcfe8", "#f5d0fe", "#ffffff", "#fbcfe8"],
  Emblem: ({ uid }) => (
    <>
      <g fill="#f5d0fe" opacity="0.9">
        <ellipse cx="40" cy="63" rx="9" ry="4" /><ellipse cx="51" cy="61" rx="8" ry="5" /><ellipse cx="61" cy="64" rx="8" ry="3.6" />
      </g>
      <ellipse cx="50" cy="45" rx="8" ry="14" fill="#f5d0fe" opacity="0.3" filter={`url(#${uid}-soft)`} />
      <Move kind="float" d={12}>
        <g>
          <path d="M50 30 C57 37 57 50 54.4 57 H45.6 C43 50 43 37 50 30Z" {...metal(uid, "#6b21a8")} />
          <circle cx="50" cy="42" r="2.8" fill="#7ad3ff" stroke="#6b21a8" strokeWidth="0.6" />
          <path d="M45.6 51 L41 58 L45.6 56.4Z M54.4 51 L59 58 L54.4 56.4Z" fill="#f472b6" />
        </g>
        <Move kind="tongue" d={2}><path d="M47.6 57.4 Q50 64 52.4 57.4Z" fill="#ffd27a" /></Move>
      </Move>
    </>
  ),
  Mark: () => <g fill="#ffffff"><ellipse cx="48.4" cy="82.6" rx="2.6" ry="1.6" /><ellipse cx="51.4" cy="81.6" rx="2.2" ry="1.8" /><ellipse cx="53" cy="82.8" rx="1.8" ry="1.3" /></g>,
  burst: { parts: [["wisp", 12], ["star", 6]], colors: ["#f5d0fe", "#ffffff", "#c084fc"], fx: [{ motion: "rise", svg: G.ROCKET, w: 24, y: -44, c: "#f472b6" }] },
};

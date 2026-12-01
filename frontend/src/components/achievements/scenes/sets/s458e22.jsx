import { Move, polar } from "../geometry";
import { range, SILVER } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [36, 1.2],
  flames: ["#e0f2fe", "#22d3ee", "#a78bfa"], ray: "#e0f7ff", wreath: "ears", wreathColor: "gold", ribbon: "#4338ca", plate: "#1e1b4b", base: "#120f33", metal: SILVER,
  gem: ["#f0f9ff", "#a5f3fc", "#c4b5fd", "#fbcfe8", "#bae6fd", "#ddd6fe", "#ffffff", "#99f6e4"], prism: ["#ff8bf0", "#6be3ff", "#ffd36b", "#8cff9b", "#8f8bff", "#ff8bf0", "#6be3ff", "#ffd36b"],
  Emblem: ({ uid }) => (
    <>
      {range(12).map((i) => {
        const [x, y] = polar(i * 30 - 90, 14);
        return <Move key={i} kind="chase" d={14} w={i * 1.17}><circle cx={x} cy={y} r="1.6" fill="#e0f7ff" /></Move>;
      })}
      <g filter={`url(#${uid}-glow)`}>
        <circle cx="50" cy="50" r="10" fill="none" stroke={`url(#${uid}-em)`} strokeWidth="3" />
        <path d="M45 50 L48.6 53.6 L55.4 46.4" fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    </>
  ),
  Mark: () => <circle cx="50" cy="81.8" r="2.6" fill="none" stroke="#fff2b8" strokeWidth="1.1" />,
  burst: {
    parts: [["confetti", 20]], colors: ["#ff8bf0", "#6be3ff", "#ffd36b", "#8cff9b", "#8f8bff"],
    fx: [...range(12).map((i) => ({ motion: "pop", svg: G.SPARKLE("#e0f7ff"), w: 12, x: Math.round(Math.cos((i * 30 - 90) * Math.PI / 180) * 64), y: Math.round(Math.sin((i * 30 - 90) * Math.PI / 180) * 64), i: i * 0.6, c: "#e0f7ff" })),
      { motion: "glow", svg: G.CHECK_RING, w: 60, i: 8, c: "#bff6ff" }],
  },
};

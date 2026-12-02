import { Move } from "../geometry";
import { gold, GOLD_METAL, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Wappen eines legendären Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "legendary",
  rays: [28, 1.4],
  flames: ["#0f766e", "#2dd4bf", "#a7f3d0"], ray: "#ccfbf1", wreath: "oak", wreathColor: "#2a9d8f", ribbon: "#0f766e", plate: "#042f2e", base: "#021c1b", metal: GOLD_METAL,
  gem: ["#5eead4", "#14b8a6", "#0f5f59", "#2dd4bf", "#134e4a", "#0d9488", "#99f6e4", "#115e59"], prism: ["#a7f3d0", "#ccfbf1", "#ffffff", "#a7f3d0", "#ccfbf1", "#ffffff", "#a7f3d0", "#ccfbf1"],
  Emblem: ({ uid }) => (
    <>
      <g filter={`url(#${uid}-glow)`}>
        <rect x="40" y="31" width="20" height="36" rx="2" {...gold(uid)} />
        {[36, 44, 52, 60].map((y) => <rect key={y} x="43" y={y} width="14" height="5" rx="1" fill="#0f2f2c" />)}
      </g>
      {[36, 44, 52, 60].map((y, i) => (
        <Move key={y} kind="chase" d={8} w={i * 2}><circle cx="54.5" cy={y + 2.5} r="1" fill="#2dd4bf" /></Move>
      ))}
      <path d="M50 67 V71 H38 M50 71 H62" stroke="#a7f3d0" strokeWidth="0.9" fill="none" />
    </>
  ),
  Mark: () => <g><rect x="47" y="79" width="6" height="5.4" rx="0.6" fill="#fff2b8" /><path d="M48.2 79 V80.6 M49.4 79 V80.6 M50.6 79 V80.6 M51.8 79 V80.6" stroke="#0f766e" strokeWidth="0.5" /><rect x="49" y="84.4" width="2" height="1.6" fill="#fff2b8" /></g>,
  burst: {
    parts: [["dot", 10]], colors: ["#2dd4bf", "#a7f3d0", "#ffffff"],
    fx: range(8).map((i) => ({ motion: "pop", svg: G.PACKET, w: 12, x: Math.round(Math.cos((i * 45 - 90) * Math.PI / 180) * 70), y: Math.round(Math.sin((i * 45 - 90) * Math.PI / 180) * 70), i, c: "#2dd4bf" })),
  },
};

import { Glint, Move } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#9FE3FF", glass: ["#1c3a5c", "#0d1b2e", "#060c17"],
  Scene: ({ uid }) => {
    const panel = (
      <>
        <rect x="17" y="30" width="66" height="18" rx="2" fill="#071321" stroke="#9FE3FF" strokeOpacity="0.55" strokeWidth="0.8" />
        <text x="50" y="43.6" textAnchor="middle" fontFamily="Rajdhani, 'Bahnschrift Condensed', monospace" fontWeight="700" fontSize="11" letterSpacing="0.6" fill="#9FE3FF">1:23.321</text>
      </>
    );
    return (
      <>
        <defs><clipPath id={`${uid}-mirror`}><rect x="10" y="52" width="80" height="34" /></clipPath></defs>
        {[[24, 20], [76, 22], [50, 16]].map(([x, y], i) => <Glint key={i} x={x} y={y} r={1.8} w={i * 3} fill="#cfefff" />)}
        <g filter={`url(#${uid}-glow)`}>{panel}</g>
        <path d="M50 22 V88" stroke="#9FE3FF" strokeOpacity="0.3" strokeWidth="0.6" strokeDasharray="1.5 2" />
        <rect x="10" y="52" width="80" height="34" fill="#9FE3FF" opacity="0.07" />
        <path d="M12 52 H88" stroke="#cfefff" strokeOpacity="0.75" strokeWidth="0.8" />
        <g transform="translate(0 104) scale(1 -1)" opacity="0.26">{panel}</g>
        <g clipPath={`url(#${uid}-mirror)`}>
          <Move kind="glide" d={17} vars={{ "--x": "70px" }}>
            <polygon points="22,52 28,52 20,86 14,86" fill="#ffffff" opacity="0.32" />
          </Move>
        </g>
        <polygon points="50,49.2 51.4,50.6 50,52 48.6,50.6" fill="#cfefff" />
      </>
    );
  },
  burst: {
    parts: [["star", 12], ["dot", 8]], colors: ["#9FE3FF", "#ffffff", "#cfefff"],
    fx: [{ motion: "flip", svg: G.DISPLAY("1:23.321", "#9FE3FF"), w: 76, y: -40, c: "#9FE3FF" },
      { motion: "pop", svg: G.SPARKLE("#ffffff"), w: 16, x: -44, y: -40, i: 3, c: "#9FE3FF" },
      { motion: "pop", svg: G.SPARKLE("#ffffff"), w: 16, x: 44, y: -40, i: 3, c: "#9FE3FF" }],
  },
};

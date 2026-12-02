import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Fragezeichen läuft im Kreis um ein aufgeschlagenes Regelbuch. Beim Antippen leuchtet das „§“, aus „?“ wird „!“.

export default {
  kind: "negative",
  acc: "#6fdc8c",
  Scene: () => (
    <>
      <path d="M30 56 Q40 52 49 56 V72 Q40 68 30 72Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.6" />
      <path d="M51 56 Q60 52 70 56 V72 Q60 68 51 72Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.6" />
      <rect x="48.6" y="55" width="2.8" height="18" rx="1" fill="#2f5a8a" />
      <Txt x={40} y={67} size={9} fill="#b5a77d">§</Txt>
      <path d="M54 60 h12 M54 63.6 h12 M54 67.2 h8" stroke="#b5a77d" strokeWidth="0.8" />
      <Tap kind="show" w={1}>
        <circle cx="40" cy="63.6" r="6" fill="#ffd27a" opacity="0.3" />
        <Txt x={40} y={67} size={9} fill="#8a5a00">§</Txt>
      </Tap>
      <ellipse cx="50" cy="52" rx="20" ry="20" fill="none" stroke="#8a919b" strokeWidth="0.6" strokeDasharray="1.2 2" opacity="0.5" />
      <Tap kind="hide">
        <Move kind="spin" d={14} origin="50px 52px">
          <Txt x={50} y={37} size={11} fill="#ffd27a">?</Txt>
        </Move>
      </Tap>
      <Tap kind="show" w={2}>
        <Txt x={50} y={37} size={11} fill="#6fdc8c">!</Txt>
      </Tap>
    </>
  ),
  burst: {
    parts: [["star", 6]],
    colors: ["#ffd27a", "#6fdc8c"],
    fx: [{ motion: "glow", svg: G.MARK("§", "#ffd27a"), w: 44, y: -30, i: 1, c: "#ffd27a" }],
  },
};

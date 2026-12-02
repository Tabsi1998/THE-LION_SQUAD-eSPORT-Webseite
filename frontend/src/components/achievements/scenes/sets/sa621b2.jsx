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
      <circle cx="50" cy="54" r="19" fill="none" stroke="#8a919b" strokeWidth="1" strokeDasharray="2 2.4" opacity="0.55" />
      <path d="M38 50 Q44 47 49.4 50 V62 Q44 59 38 62Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.8" />
      <path d="M50.6 50 Q56 47 62 50 V62 Q56 59 50.6 62Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.8" />
      <rect x="48.8" y="49" width="2.4" height="14" rx="1" fill="#2f5a8a" />
      <Txt x={44} y={59} size={10} fill="#b5a77d">§</Txt>
      <path d="M53 53.4 h7 M53 56.4 h7 M53 59.4 h5" stroke="#b5a77d" strokeWidth="0.8" />
      <Tap kind="show" w={1}>
        <circle cx="44" cy="55.4" r="6" fill="#ffd27a" opacity="0.35" />
        <Txt x={44} y={59} size={10} fill="#8a5a00">§</Txt>
      </Tap>
      <Tap kind="hide">
        <Move kind="spin" d={14} origin="50px 54px">
          <Move kind="spin-back" d={14} origin="50px 34px">
            <Txt x={50} y={44} size={28} fill="#ffd27a" stroke="#3a2205" strokeWidth="0.8">?</Txt>
          </Move>
        </Move>
      </Tap>
      <Tap kind="show" w={2}>
        <Txt x={50} y={44} size={28} fill="#6fdc8c" stroke="#0f3a1c" strokeWidth="0.8">!</Txt>
      </Tap>
    </>
  ),
  burst: {
    parts: [["star", 6]],
    colors: ["#ffd27a", "#6fdc8c"],
    fx: [{ motion: "glow", svg: G.MARK("§", "#ffd27a"), w: 44, y: -30, i: 1, c: "#ffd27a" }],
  },
};

import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ladebalken bei 28 % eingefroren, daneben eine Tür, die noch nachschwingt. Beim Antippen: Tür zu, Schild „bin gleich zurück“.

export default {
  kind: "negative",
  acc: "#ff9a3c",
  Scene: () => (
    <>
      <rect x="18" y="70" width="66" height="12" fill="#23272e" />
      <rect x="20" y="30" width="36" height="9" rx="2" fill="#2a2f38" stroke="#8a919b" strokeWidth="1" />
      <rect x="21.6" y="31.6" width="9.6" height="5.8" rx="1" fill="#ff9a3c" />
      <Txt x={38} y={54} size={13} fill="#ffd27a">28 %</Txt>
      <path d="M58 32 V72" stroke="#111317" strokeWidth="0.6" />
      <rect x="59" y="31" width="22" height="39.4" fill="#111317" stroke="#8a919b" strokeWidth="1.2" />
      <Move kind="sway" d={6} origin="60px 32px" vars={{ "--a": "3deg" }}>
        <Tap kind="squeeze" origin="60px 50px">
          <rect x="60" y="32" width="20" height="38" fill="#8a5a2b" />
          <rect x="62.4" y="35" width="15.2" height="13" rx="0.6" fill="none" stroke="#5e3b1a" strokeWidth="1" />
          <rect x="62.4" y="52" width="15.2" height="15" rx="0.6" fill="none" stroke="#5e3b1a" strokeWidth="1" />
          <circle cx="76.6" cy="50" r="1.5" fill="#e3b23c" />
          <Tap kind="flip" origin="70px 41.5px">
            <rect x="63.6" y="37" width="12.8" height="9" rx="1" fill="#e8dcb0" />
            <Txt x={70} y={44.6} size={9} fill="#5a2a22">!</Txt>
          </Tap>
          <Tap kind="show" w={2}>
            <rect x="63.6" y="37" width="12.8" height="9" rx="1" fill="#e8dcb0" />
            <circle cx="70" cy="41.5" r="3.2" fill="none" stroke="#1b1d22" strokeWidth="0.9" />
            <path d="M70 39.4 V41.5 H71.8" stroke="#1b1d22" strokeWidth="0.9" fill="none" />
          </Tap>
        </Tap>
      </Move>
    </>
  ),
  burst: {
    parts: [["wisp", 6]],
    colors: ["#c9ced6", "#8a919b"],
    fx: [
      { motion: "drift", svg: G.PUFF("#c9ced6", "#7b818b"), w: 44, x: 10, y: 26, c: "#c9ced6" },
      { motion: "rise", svg: G.SAY("Bin gleich zurück", { size: 10, tail: "right" }), w: 108, x: -6, y: -32, i: 2, c: "#fff6dc" },
    ],
  },
};

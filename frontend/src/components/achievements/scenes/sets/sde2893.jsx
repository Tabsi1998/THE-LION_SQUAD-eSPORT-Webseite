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
      <rect x="21" y="32" width="36" height="6.4" rx="1.4" fill="#2a2f38" stroke="#8a919b" strokeWidth="0.7" />
      <rect x="22.2" y="33.2" width="9.4" height="4" rx="0.8" fill="#ff9a3c" />
      <Txt x={39} y={47} size={7} fill="#ffd27a">28 %</Txt>
      <path d="M33 52 l2 -2 l2 2 l2 -2 l2 2" stroke="#cfe9ff" strokeWidth="0.8" fill="none" opacity="0.7" />
      <rect x="61" y="35" width="18" height="35.4" fill="#111317" stroke="#8a919b" strokeWidth="1" />
      <Move kind="sway" d={6} origin="62px 36px" vars={{ "--a": "3deg" }}>
        <Tap kind="squeeze" origin="62px 52px">
          <rect x="62" y="36" width="16" height="34" fill="#8a5a2b" />
          <rect x="64" y="38.6" width="12" height="12" rx="0.6" fill="none" stroke="#5e3b1a" strokeWidth="0.8" />
          <rect x="64" y="54" width="12" height="13" rx="0.6" fill="none" stroke="#5e3b1a" strokeWidth="0.8" />
          <circle cx="75.4" cy="52" r="1.1" fill="#e3b23c" />
          <Tap kind="flip" origin="70px 45px">
            <rect x="65.6" y="42" width="8.8" height="6" rx="0.8" fill="#e8dcb0" />
            <Txt x={70} y={46.8} size={5} fill="#5a2a22">!</Txt>
          </Tap>
          <Tap kind="show" w={2}>
            <rect x="65.6" y="42" width="8.8" height="6" rx="0.8" fill="#e8dcb0" />
            <circle cx="70" cy="45" r="2.2" fill="none" stroke="#1b1d22" strokeWidth="0.6" />
            <path d="M70 43.6 V45 H71.2" stroke="#1b1d22" strokeWidth="0.6" fill="none" />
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

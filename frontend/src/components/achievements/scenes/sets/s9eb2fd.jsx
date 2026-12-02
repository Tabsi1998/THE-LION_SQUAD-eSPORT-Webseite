import { Move, Tap } from "../geometry";
import { Monitor, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Leerer Gaming-Stuhl, der sich langsam dreht; am Bildschirm wartet ein Kästchen, das niemand ankreuzt.

export default {
  kind: "negative",
  acc: "#7ad3ff",
  Scene: () => (
    <>
      <rect x="18" y="68" width="66" height="14" fill="#23272e" />
      <rect x="46" y="53.4" width="38" height="2.2" fill="#5a4636" />
      <Monitor x={50} y={30} w={28} h={18} screen="#16324a">
        <Txt x={64} y={37.4} size={4.6} fill="#cfe9ff">Bereit?</Txt>
        <Move kind="flash" d={5}>
          <rect x="60.6" y="40" width="6.8" height="5.4" rx="0.8" fill="none" stroke="#ffd27a" strokeWidth="1.1" />
        </Move>
      </Monitor>
      <rect x="33" y="60" width="2" height="7.6" fill="#5b616b" />
      <path d="M26 71 L34 67.4 L42 71 M34 67.4 V72" stroke="#5b616b" strokeWidth="1.6" strokeLinecap="round" fill="none" />
      {[26, 34, 42].map((x) => <circle key={x} cx={x} cy={x === 34 ? 72.6 : 71.6} r="1.3" fill="#111317" />)}
      <Tap kind="flip" origin="34px 52px">
        <Move kind="flap" d={25} origin="34px 52px">
          <rect x="27" y="38" width="14" height="18" rx="4" fill="#e5484d" />
          <rect x="32.4" y="40.4" width="3.2" height="13" rx="1.2" fill="#1b1d22" opacity="0.45" />
          <rect x="29" y="40" width="3" height="3" rx="1" fill="#ff9a8f" opacity="0.6" />
          <rect x="25" y="55.6" width="18" height="4.4" rx="2" fill="#b8352f" />
          <path d="M25.4 51.6 v4 M42.6 51.6 v4" stroke="#3a3f47" strokeWidth="1.6" strokeLinecap="round" />
        </Move>
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 6]],
    colors: ["#7ad3ff", "#cfe9ff", "#8a919b"],
    fx: [
      { motion: "rise", svg: G.SAY("Hallo-o?"), w: 66, x: 12, y: -30, c: "#cfe9ff" },
      { motion: "ring", svg: G.RING("#7ad3ff", 2), w: 90, c: "#7ad3ff" },
      { motion: "ring", svg: G.RING("#cfe9ff", 1.4), w: 90, i: 3, c: "#cfe9ff" },
    ],
  },
};

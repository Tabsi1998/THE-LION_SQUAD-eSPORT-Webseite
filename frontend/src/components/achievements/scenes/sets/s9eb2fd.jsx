import { Move, Tap } from "../geometry";
import { Monitor } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Leerer Gaming-Stuhl, der sich langsam dreht; am Bildschirm wartet ein Kästchen, das niemand ankreuzt.

export default {
  kind: "negative",
  acc: "#7ad3ff",
  Scene: () => (
    <>
      <rect x="18" y="70" width="66" height="12" fill="#23272e" />
      <rect x="48" y="55.4" width="36" height="2.4" fill="#5a4636" />
      <Monitor x={52} y={30} w={28} h={20} screen="#16324a">
        <Move kind="flash" d={5}>
          <rect x="59.6" y="34.6" width="13" height="11" rx="1.6" fill="none" stroke="#ffd27a" strokeWidth="2" />
        </Move>
      </Monitor>
      <rect x="33.8" y="61" width="2.4" height="8" fill="#5b616b" />
      <path d="M23 72 L35 68.4 L47 72 M35 68.4 V73.4" stroke="#5b616b" strokeWidth="2" strokeLinecap="round" fill="none" />
      {[23, 35, 47].map((x) => <circle key={x} cx={x} cy={x === 35 ? 74.2 : 73} r="1.7" fill="#111317" />)}
      <Tap kind="flip" origin="35px 50px">
        <Move kind="flap" d={25} origin="35px 50px">
          <rect x="25" y="32" width="20" height="25" rx="5" fill="#e5484d" />
          <rect x="32.6" y="35" width="4.8" height="19" rx="1.8" fill="#1b1d22" opacity="0.45" />
          <rect x="22" y="56" width="26" height="6" rx="3" fill="#b8352f" />
          <path d="M22.4 50 v6 M47.6 50 v6" stroke="#3a3f47" strokeWidth="2.2" strokeLinecap="round" />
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

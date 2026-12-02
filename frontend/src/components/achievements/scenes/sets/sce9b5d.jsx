import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Steckbrief „Gesucht“ mit leerem Fotorahmen, eine Lupe kreist. Beim Antippen findet sie … eine einzelne Socke.

const SOCK_PATH = "M4 2 H13 V18 Q13 22 17 23 Q22 24 22 28 Q22 32 17 32 H8 Q4 32 4 27Z";
const SOCK = G.glyph("0 0 26 34", `<path d="${SOCK_PATH}" fill="#f4f6f8" stroke="#3a3f47" stroke-width="1.4"/><path d="M4 6 H13 M4 10 H13" stroke="#e5484d" stroke-width="2"/><path d="M17 23 Q13 26 14 32" fill="none" stroke="#3a3f47" stroke-width="1"/>`);

export default {
  kind: "negative",
  acc: "#e8dcb0",
  Scene: () => (
    <>
      <g transform="rotate(-3 47 52)">
        <rect x="29" y="27" width="36" height="48" fill="#e8dcb0" />
        <circle cx="32" cy="30" r="1.1" fill="#e5484d" />
        <circle cx="62" cy="30" r="1.1" fill="#e5484d" />
        <Txt x={47} y={36} size={6.4} fill="#5a2a22" letterSpacing="0.6">GESUCHT</Txt>
        <rect x="35" y="39" width="24" height="20" fill="#c9b88a" stroke="#5a2a22" strokeWidth="0.8" strokeDasharray="1.6 1.2" />
        <path d="M36 63 h22 M36 67 h16 M36 71 h19" stroke="#8a7a50" strokeWidth="1" strokeLinecap="round" />
        <Tap kind="show" w={2}>
          <g transform="translate(41 40) scale(0.55)">
            <path d={SOCK_PATH} fill="#f4f6f8" stroke="#3a3f47" strokeWidth="1.4" />
            <path d="M4 6 H13 M4 10 H13" stroke="#e5484d" strokeWidth="2" />
          </g>
        </Tap>
      </g>
      <Move kind="spin" d={24} origin="47px 51px">
        <circle cx="64" cy="62" r="5.4" fill="#7ad3ff" fillOpacity="0.25" stroke="#c9ced6" strokeWidth="1.8" />
        <path d="M67.8 65.8 L73 71" stroke="#8a5a2b" strokeWidth="2.4" strokeLinecap="round" />
      </Move>
    </>
  ),
  burst: {
    parts: [["star", 6]],
    colors: ["#ffd27a", "#e8dcb0"],
    fx: [{ motion: "rise", svg: SOCK, w: 28, x: 14, y: -30, i: 2, c: "#f4f6f8" }],
  },
};

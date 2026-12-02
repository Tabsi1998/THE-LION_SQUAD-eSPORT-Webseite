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
        <rect x="24" y="26" width="46" height="52" fill="#e8dcb0" />
        <circle cx="27.4" cy="29" r="1.4" fill="#e5484d" />
        <circle cx="66.6" cy="29" r="1.4" fill="#e5484d" />
        <Txt x={47} y={38} size={10} fill="#5a2a22">GESUCHT</Txt>
        <rect x="33" y="41.6" width="28" height="22" fill="#c9b88a" stroke="#5a2a22" strokeWidth="1.2" strokeDasharray="2 1.4" />
        <Txt x={47} y={58} size={14} fill="#8a7a50">?</Txt>
        <path d="M32 69 h30 M32 73.4 h20" stroke="#8a7a50" strokeWidth="1.6" strokeLinecap="round" />
        <Tap kind="show" w={2}>
          <rect x="33.6" y="42.2" width="26.8" height="20.8" fill="#c9b88a" />
          <g transform="translate(40.4 42.6) scale(0.62)">
            <path d={SOCK_PATH} fill="#f4f6f8" stroke="#3a3f47" strokeWidth="1.4" />
            <path d="M4 6 H13 M4 10 H13" stroke="#e5484d" strokeWidth="2" />
          </g>
        </Tap>
      </g>
      <Move kind="spin" d={24} origin="47px 51px">
        <circle cx="64" cy="62" r="7" fill="#7ad3ff" fillOpacity="0.25" stroke="#c9ced6" strokeWidth="2.4" />
        <path d="M69 67 L75 73" stroke="#8a5a2b" strokeWidth="3.2" strokeLinecap="round" />
      </Move>
    </>
  ),
  burst: {
    parts: [["star", 6]],
    colors: ["#ffd27a", "#e8dcb0"],
    fx: [{ motion: "rise", svg: SOCK, w: 28, x: 14, y: -30, i: 2, c: "#f4f6f8" }],
  },
};

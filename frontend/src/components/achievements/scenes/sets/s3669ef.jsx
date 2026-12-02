import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Die Ziellinie mit Kamera auf dem Stativ - vom Auto ist nur noch eine Auspuffwolke zu sehen.

const TAIL_PHOTO = G.glyph("0 0 36 42", `<rect x="1" y="1" width="34" height="40" rx="1.5" fill="#f4f6f8" stroke="#8a919b" stroke-width="1"/><rect x="4" y="4" width="28" height="26" fill="#2b2f36"/><path d="M4 22 H32" stroke="#4a4f57" stroke-width="1"/><path d="M4 12 h8 M4 16 h11 M4 20 h6" stroke="#8a919b" stroke-width="1"/><rect x="25" y="14" width="5" height="3.6" rx="1" fill="#e5484d"/><circle cx="27.5" cy="15.8" r="4.4" fill="#e5484d" opacity="0.3"/>`);

export default {
  kind: "negative",
  acc: "#f4f6f8",
  Scene: () => (
    <>
      <rect x="18" y="62" width="66" height="20" fill="#2b2f36" />
      {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((i) => <rect key={i} x={i % 2 ? 31 : 29} y={34 + i * 4.2} width="2" height="4.2" fill="#f2f4f8" />)}
      <path d="M29 34 H33" stroke="#f2f4f8" strokeWidth="0.6" />
      <rect x="22" y="27" width="18" height="6" rx="1" fill="#1b1d22" stroke="#f2f4f8" strokeWidth="0.6" />
      <Txt x={31} y={31.8} size={4.6} fill="#f2f4f8">ZIEL</Txt>
      <Move kind="crawl" d={14} vars={{ "--x": "16px" }}>
        <path d="M40 66 Q36 66 37 62.6 Q37 59.4 41 60 Q42 56.6 46 57.6 Q49 55.6 51 59 Q55 58.6 55 62.4 Q56 66 52 66Z" fill="#c9ced6" stroke="#7b818b" strokeWidth="0.8" opacity="0.85" />
      </Move>
      <path d="M68 70 L73 50 L78 70 M73 50 V70" stroke="#8a919b" strokeWidth="1" fill="none" />
      <rect x="66" y="40" width="14" height="10" rx="1.4" fill="#3a3f47" />
      <rect x="67" y="37.6" width="4" height="2.6" rx="0.6" fill="#c9ced6" />
      <circle cx="71" cy="45" r="3" fill="#16324a" stroke="#c9ced6" strokeWidth="0.8" />
      <Tap kind="show">
        <circle cx="69" cy="38.6" r="5" fill="#fff6cc" opacity="0.55" />
        <circle cx="69" cy="38.6" r="2.2" fill="#ffffff" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["confetti", 10]],
    colors: ["#1b1d22", "#f2f4f8"],
    fx: [
      { motion: "glow", svg: G.RING("#fff6cc", 10), w: 70, c: "#fff6cc" },
      { motion: "peek", svg: TAIL_PHOTO, w: 34, x: 24, y: -28, i: 2, c: "#f4f6f8" },
    ],
  },
};

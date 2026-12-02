import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Buch, dessen Seiten rasend blättern, daneben eine Stoppuhr. Beim Antippen fliegen Seiten heraus, „Plopp“.

const PAGE = G.glyph("0 0 24 30", `<path d="M2 2 H17 L22 7 V28 H2Z" fill="#fff6dc" stroke="#8a7a50" stroke-width="1.2"/><path d="M5 10 H18 M5 14 H18 M5 18 H14 M5 22 H17" stroke="#8a7a50" stroke-width="1"/>`);

export default {
  kind: "negative",
  acc: "#c9b88a",
  Scene: () => (
    <>
      <rect x="18" y="72" width="66" height="10" fill="#2a2620" />
      {/* Große Stoppuhr: der Zeiger rast. */}
      <rect x="61.6" y="25" width="6.8" height="4" rx="1" fill="#3a3f47" />
      <circle cx="65" cy="42" r="13" fill="#e8ecf2" stroke="#3a3f47" strokeWidth="2.2" />
      {[0, 90, 180, 270].map((a) => <path key={a} d="M65 31.4 v2.6" stroke="#3a3f47" strokeWidth="1.4" transform={`rotate(${a} 65 42)`} />)}
      <Move kind="spin" d={4} origin="65px 42px">
        <path d="M65 42 V32.6" stroke="#e5484d" strokeWidth="2" strokeLinecap="round" />
      </Move>
      <circle cx="65" cy="42" r="1.6" fill="#1b1d22" />
      {/* Kleines Buch, aus dem die Seiten fliegen. */}
      <path d="M20 60 Q28 57 36 60 V73 Q28 70 20 73Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.8" />
      <path d="M38 60 Q46 57 54 60 V73 Q46 70 38 73Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.8" />
      <rect x="35.6" y="59" width="2.8" height="15" rx="1" fill="#8a3a2a" />
      <Tap kind="hide">
        <Move kind="flap" d={2} origin="37px 66px">
          <path d="M37 59.6 Q45 57 52 59.6 V72 Q45 69 37 72Z" fill="#fff6dc" stroke="#c9b88a" strokeWidth="0.8" />
        </Move>
      </Tap>
      {[[26, 46, 0], [36, 40, 3], [44, 48, 6]].map(([x, y, w]) => (
        <Move key={x} kind="rise" d={9} w={w} vars={{ "--y": "-14px" }}>
          <g transform={`rotate(${(x % 3) * 12 - 12} ${x} ${y})`}>
            <rect x={x - 4} y={y - 5} width="8" height="10" rx="0.6" fill="#fff6dc" stroke="#8a7a50" strokeWidth="0.6" />
            <path d={`M${x - 2.4} ${y - 2} h4.8 M${x - 2.4} ${y + 0.6} h4.8 M${x - 2.4} ${y + 3.2} h3`} stroke="#b5a77d" strokeWidth="0.7" />
          </g>
        </Move>
      ))}
    </>
  ),
  burst: {
    parts: [["page", 8]],
    colors: ["#fff6dc", "#f2ead6", "#c9b88a"],
    fx: [
      { motion: "toss", svg: PAGE, w: 22, dx: -50, y: -4, c: "#fff6dc" },
      { motion: "toss", svg: PAGE, w: 18, dx: 46, y: -8, i: 1, rotate: 18, c: "#fff6dc" },
      { motion: "slam", svg: G.BANG("Plopp!", "#fff6dc", "#3a2a10", 16), w: 54, y: -32, i: 3, c: "#c9b88a" },
    ],
  },
};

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
      <rect x="18" y="70" width="66" height="12" fill="#2a2620" />
      <path d="M22 50 Q35 45 49 50 V71 Q35 66 22 71Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.6" />
      <path d="M51 50 Q65 45 78 50 V71 Q65 66 51 71Z" fill="#f2ead6" stroke="#8a7a50" strokeWidth="0.6" />
      <path d="M25 55 h20 M25 59 h20 M25 63 h14 M54 55 h20 M54 59 h20 M54 63 h16" stroke="#b5a77d" strokeWidth="0.8" />
      <rect x="48.6" y="49" width="2.8" height="23" rx="1" fill="#8a3a2a" />
      <Tap kind="hide">
        <Move kind="flap" d={2} origin="50px 60px">
          <path d="M50 49.4 Q61 45 74 49.4 V69.6 Q61 65 50 69.6Z" fill="#fff6dc" stroke="#c9b88a" strokeWidth="0.6" />
        </Move>
      </Tap>
      <path d="M68 27 v3" stroke="#3a3f47" strokeWidth="2" />
      <circle cx="68" cy="37" r="7" fill="#e8ecf2" stroke="#3a3f47" strokeWidth="1.2" />
      <Move kind="spin" d={4} origin="68px 37px">
        <path d="M68 37 V31.6" stroke="#e5484d" strokeWidth="1.2" strokeLinecap="round" />
      </Move>
      <circle cx="68" cy="37" r="0.9" fill="#1b1d22" />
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

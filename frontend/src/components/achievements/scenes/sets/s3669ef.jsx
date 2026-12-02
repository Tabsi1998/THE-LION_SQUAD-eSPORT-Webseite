import { Move, Tap } from "../geometry";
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
      {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => [0, 1].map((c) => <rect key={`${i}${c}`} x={26 + c * 3.4} y={34 + i * 4.8} width="3.4" height="4.8" fill={(i + c) % 2 ? "#1b1d22" : "#f2f4f8"} />))}
      {/* Zielbanner: kariert statt Schrift - auch bei 56 px erkennbar. */}
      <rect x="20" y="25" width="26" height="9" fill="#f2f4f8" />
      {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => [0, 1].map((r) => <rect key={`b${i}${r}`} x={20 + i * 3.25} y={25 + r * 4.5} width="3.25" height="4.5" fill={(i + r) % 2 ? "#1b1d22" : "#f2f4f8"} />))}
      <Move kind="crawl" d={14} vars={{ "--x": "14px" }}>
        <path d="M40 70 Q34 70 35.4 65 Q35.4 60.4 41 61.2 Q42.4 56.4 48 57.8 Q52 55 55 59.8 Q61 59.2 61 64.6 Q62.4 70 56.6 70Z" fill="#c9ced6" stroke="#7b818b" strokeWidth="1.1" opacity="0.9" />
      </Move>
      <path d="M64 72 L71 48 L78 72 M71 48 V72" stroke="#8a919b" strokeWidth="1.4" fill="none" />
      <rect x="61" y="35" width="20" height="14" rx="2" fill="#3a3f47" />
      <rect x="62.4" y="31.6" width="5.6" height="3.6" rx="0.8" fill="#c9ced6" />
      <circle cx="71" cy="42" r="4.6" fill="#16324a" stroke="#c9ced6" strokeWidth="1.2" />
      <Tap kind="show">
        <circle cx="65.2" cy="31.6" r="7" fill="#fff6cc" opacity="0.55" />
        <circle cx="65.2" cy="31.6" r="3" fill="#ffffff" />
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

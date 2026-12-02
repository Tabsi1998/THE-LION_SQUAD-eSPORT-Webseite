import { Move, Tap } from "../geometry";
import { Car, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Auto rollt rückwärts über die Startlinie, die Rückfahrlichter blinken; beim Antippen steht die Zielflagge Kopf.

const BEEP = G.BANG("piep", "#ffd27a", "#3a2a05", 12);

export default {
  kind: "negative",
  acc: "#b48cff",
  Scene: () => (
    <>
      <rect x="18" y="58" width="66" height="24" fill="#2b2f36" />
      {[0, 1, 2, 3, 4, 5].map((i) => <rect key={i} x={i % 2 ? 58 : 60} y={58 + i * 3.6} width="2" height="3.6" fill="#f2f4f8" />)}
      <circle cx="28" cy="34" r="5" fill="#1b1d22" stroke="#b48cff" strokeWidth="1" />
      <Txt x={28} y={36.6} size={7} fill="#e9dcff">R</Txt>
      <path d="M70 28 V52" stroke="#c9ced6" strokeWidth="1.2" />
      <Tap kind="spin" origin="70px 36px" vars={{ "--a": "180deg" }}>
        <g>
          {[0, 1, 2, 3].map((c) => [0, 1, 2].map((r) => <rect key={`${c}${r}`} x={70 + c * 2.6} y={28 + r * 2.6} width="2.6" height="2.6" fill={(c + r) % 2 ? "#1b1d22" : "#f2f4f8"} />))}
        </g>
      </Tap>
      <Move kind="crawl" d={32} vars={{ "--x": "-22px" }}>
        <Car x={66} y={74} s={0.95} body="#b48cff" />
        <Move kind="flash" d={3}>
          <rect x="52.2" y="66.6" width="1.6" height="2.4" fill="#f2f4f8" />
          <rect x="52.2" y="69.2" width="1.6" height="1.6" fill="#ff5a4e" />
        </Move>
      </Move>
    </>
  ),
  burst: {
    parts: [["dot", 4]],
    colors: ["#ffd27a", "#b48cff"],
    fx: [
      { motion: "pop", svg: BEEP, w: 34, x: -24, y: -26, c: "#ffd27a" },
      { motion: "pop", svg: BEEP, w: 34, x: -2, y: -34, i: 2, c: "#ffd27a" },
      { motion: "pop", svg: BEEP, w: 34, x: 20, y: -26, i: 4, c: "#ffd27a" },
    ],
  },
};

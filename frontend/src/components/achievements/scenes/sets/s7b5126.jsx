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
      {[0, 1, 2, 3, 4, 5].map((i) => <rect key={i} x={i % 2 ? 36 : 39} y={58 + i * 4} width="3" height="4" fill="#f2f4f8" />)}
      <circle cx="29" cy="35" r="8" fill="#1b1d22" stroke="#b48cff" strokeWidth="1.6" />
      <Txt x={29} y={39.4} size={13} fill="#e9dcff">R</Txt>
      <path d="M68 28 V56" stroke="#c9ced6" strokeWidth="1.6" />
      <Tap kind="spin" origin="68px 35px" vars={{ "--a": "180deg" }}>
        <g>
          {[0, 1, 2, 3].map((c) => [0, 1, 2].map((r) => <rect key={`${c}${r}`} x={68 + c * 3.6} y={28 + r * 3.6} width="3.6" height="3.6" fill={(c + r) % 2 ? "#1b1d22" : "#f2f4f8"} />))}
        </g>
      </Tap>
      <Move kind="crawl" d={32} vars={{ "--x": "-18px" }}>
        <Car x={62} y={77} s={1.35} body="#b48cff" />
        <Move kind="flash" d={3}>
          <rect x="42.6" y="67.6" width="2.4" height="3" fill="#f2f4f8" />
          <rect x="42.6" y="70.8" width="2.4" height="2.4" fill="#ff5a4e" />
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

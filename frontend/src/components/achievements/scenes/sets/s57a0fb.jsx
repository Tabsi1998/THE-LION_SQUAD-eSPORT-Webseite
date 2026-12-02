import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein kleiner Flipper: die Kugel kreist, die „TILT“-Lampe blinkt. Beim Antippen kippt die ganze Plakette.

const BALL = G.glyph("0 0 20 20", `<circle cx="10" cy="10" r="8" fill="#e8ecf2" stroke="#5b616b" stroke-width="1.2"/><circle cx="7" cy="7" r="2.4" fill="#ffffff"/>`);

export default {
  kind: "negative",
  acc: "#ff7ab8",
  Scene: () => (
    <>
      <path d="M29 36 H71 L75 78 H25Z" fill="#1e2a4a" stroke="#b48cff" strokeWidth="1" />
      <rect x="33" y="24" width="34" height="11" rx="1.6" fill="#3a1414" />
      <Move kind="flash" d={3}>
        <Txt x={50} y={32.6} size={10} fill="#ff8f70" letterSpacing="1">TILT</Txt>
      </Move>
      <circle cx="41" cy="44" r="4.2" fill="#ff7ab8" stroke="#ffd6e8" strokeWidth="0.8" />
      <circle cx="59" cy="46" r="4.2" fill="#7ad3ff" stroke="#d9f0ff" strokeWidth="0.8" />
      <circle cx="50" cy="56" r="3.4" fill="#ffd27a" stroke="#fff2b8" strokeWidth="0.8" />
      <path d="M37 70 L46 73.6 M63 70 L54 73.6" stroke="#f4f6f8" strokeWidth="2.4" strokeLinecap="round" />
      <Tap kind="hide">
        <Move kind="spin" d={10} origin="50px 52px">
          <circle cx="50" cy="38" r="2.1" fill="#e8ecf2" />
          <circle cx="49.4" cy="37.4" r="0.7" fill="#ffffff" />
        </Move>
      </Tap>
    </>
  ),
  burst: {
    shake: "tilt",
    parts: [["star", 6]],
    colors: ["#ff7ab8", "#7ad3ff", "#ffd27a"],
    fx: [
      { motion: "lag", svg: G.BANG("TILT", "#ff8f70", "#2a0a08", 18), w: 52, y: -32, c: "#ff7ab8" },
      { motion: "toss", svg: BALL, w: 16, dx: 60, y: 10, i: 2, c: "#e8ecf2" },
    ],
  },
};

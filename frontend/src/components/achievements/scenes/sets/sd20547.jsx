import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Teamfoto mit fünf gestrichelten, leeren Umrissen; daneben hängt eine Fahne schlaff herab.

const TUMBLE = G.glyph("0 0 32 32", `<circle cx="16" cy="16" r="13" fill="none" stroke="#c9a46a" stroke-width="1.6"/><path d="M5 12 Q16 22 27 10 M6 22 Q16 6 26 22 M10 5 Q20 16 12 28 M22 5 Q12 16 20 28" fill="none" stroke="#a8834a" stroke-width="1.3"/>`);

export default {
  kind: "negative",
  acc: "#c9a46a",
  Scene: () => (
    <>
      <rect x="18" y="72" width="66" height="10" fill="#2b2620" />
      <rect x="21" y="30" width="44" height="34" fill="#2a241c" stroke="#c9a46a" strokeWidth="1.6" />
      <rect x="24" y="33" width="38" height="24" fill="#1d2430" />
      {[28.5, 35.5, 42.5, 49.5, 56.5].map((x, i) => (
        <g key={x} transform={`translate(${x} ${i % 2 ? 52 : 55})`} fill="none" stroke="#cfd5dd" strokeWidth="0.8" strokeDasharray="1.2 1.1">
          <circle cx="0" cy="-7.6" r="2.6" />
          <path d="M-4 1 Q-4 -4.2 0 -4.2 Q4 -4.2 4 1" />
        </g>
      ))}
      <Txt x={43} y={62} size={4.4} fill="#c9a46a">TEAM</Txt>
      <path d="M72 30 V72" stroke="#c9ced6" strokeWidth="1.2" />
      <circle cx="72" cy="29.4" r="1.2" fill="#ffd27a" />
      <Tap kind="swing" origin="72.6px 32px" vars={{ "--a": "-30deg" }}>
        <Move kind="sway" d={18} origin="72.6px 32px" vars={{ "--a": "3deg" }}>
          <path d="M72.6 32 L79 33 Q77.4 40 78.4 47 L72.6 45Z" fill="#6f7cff" />
        </Move>
      </Tap>
    </>
  ),
  burst: {
    parts: [["streak", 10]],
    colors: ["#cfd5dd", "#8a919b"],
    fx: [
      { motion: "drift", svg: TUMBLE, w: 34, y: 30, c: "#c9a46a" },
      { motion: "drift", svg: TUMBLE, w: 22, x: -10, y: 38, i: 3, c: "#c9a46a" },
    ],
  },
};

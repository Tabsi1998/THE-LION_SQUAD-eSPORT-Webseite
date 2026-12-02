import { Move, Tap } from "../geometry";
import { Car } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Auto im Kiesbett, am Kotflügel hängt ein Grasbüschel samt Gänseblümchen.

const BUTTERFLY = G.glyph("0 0 30 24", `<path d="M15 12 Q6 0 2 6 Q0 13 15 12Z M15 12 Q24 0 28 6 Q30 13 15 12Z" fill="#ffb3d1" stroke="#7a1c46" stroke-width="1"/><path d="M15 12 Q8 22 5 18 Q4 14 15 12Z M15 12 Q22 22 25 18 Q26 14 15 12Z" fill="#ffd27a" stroke="#7a1c46" stroke-width="1"/><path d="M15 7 V17" stroke="#3a2410" stroke-width="1.6" stroke-linecap="round"/>`);
const PEBBLES = Array.from({ length: 26 }, (_, i) => [20 + ((i * 37) % 62), 50 + ((i * 23) % 30), i % 3 ? 0.9 : 1.3]);

export default {
  kind: "negative",
  acc: "#d9c7a0",
  Scene: () => (
    <>
      <rect x="18" y="24" width="66" height="16" fill="#2b2f36" />
      {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => <rect key={i} x={18 + i * 8} y="40" width="8" height="3" fill={i % 2 ? "#f2f4f8" : "#e5484d"} />)}
      <rect x="18" y="43" width="66" height="40" fill="#8c7a58" />
      {PEBBLES.map(([x, y, r], i) => <circle key={i} cx={x} cy={y} r={r} fill={i % 2 ? "#b9a27a" : "#6b5c40"} />)}
      <Move kind="jitter" d={10}>
        <g transform="rotate(-6 44 70)">
          <Car x={42} y={72} s={1.35} body="#ff9a3c" />
        </g>
      </Move>
      <Tap kind="swing" origin="62px 62px" vars={{ "--a": "24deg" }}>
        <path d="M58 63 q1 -7 3 -10 M62 63 q0 -7 -1 -11 M65 63 q1 -6 5 -7" stroke="#6fdc8c" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        {[0, 72, 144, 216, 288].map((a) => <ellipse key={a} cx="62" cy="46.4" rx="1.7" ry="3.2" transform={`rotate(${a} 62 49.4)`} fill="#ffffff" />)}
        <circle cx="62" cy="49.4" r="1.9" fill="#ffd27a" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["chip", 14]],
    colors: ["#b9a27a", "#6b5c40", "#d9c7a0"],
    fx: [{ motion: "rise", svg: BUTTERFLY, w: 30, x: 16, y: -30, i: 1, c: "#ffb3d1" }],
  },
};

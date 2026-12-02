import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Funkgerät mit wackelnder Antenne und wilden Wellen. Beim Antippen fliegen Kringel-Sprechblasen kreuz und quer.

const SQUIGGLE = G.glyph("0 0 34 26", `<path d="M3 1 H31 Q33 1 33 3 V17 Q33 19 31 19 H12 L6 25 L7 19 H3 Q1 19 1 17 V3 Q1 1 3 1Z" fill="#e8ecff" stroke="#1b2a4a" stroke-width="1.4"/><path d="M6 10 q2.4 -5 4.8 0 t4.8 0 t4.8 0 t4.8 0" fill="none" stroke="#1b2a4a" stroke-width="1.6"/>`);

export default {
  kind: "negative",
  acc: "#ffd27a",
  Scene: () => (
    <>
      <Tap kind="swing" origin="52px 44px" vars={{ "--a": "22deg" }}>
        <Move kind="sway" d={5} origin="52px 44px" vars={{ "--a": "9deg" }}>
          <rect x="51" y="28" width="2.2" height="16" rx="1" fill="#5b616b" />
          <circle cx="52.1" cy="27.4" r="1.6" fill="#ff5a4e" />
        </Move>
      </Tap>
      <rect x="38" y="43" width="20" height="31" rx="3.4" fill="#3a3f47" stroke="#1b1d22" strokeWidth="0.8" />
      <rect x="41" y="47" width="14" height="7" rx="1" fill="#2f7a4a" />
      <path d="M42.4 51 q1.4 -3 2.8 0 t2.8 0 t2.8 0 t2.8 0" stroke="#b8f5c8" strokeWidth="0.8" fill="none" />
      {[58, 61.4, 64.8, 68.2].map((y) => <path key={y} d={`M41.6 ${y} h12.8`} stroke="#1b1d22" strokeWidth="1.2" strokeLinecap="round" />)}
      <rect x="35.6" y="50" width="2.4" height="8" rx="1" fill="#ffd27a" />
      {[0, 1, 2].map((i) => (
        <Move key={i} kind="ripple" d={6} w={i * 2}>
          <path d={`M${62 + i * 5} ${48 - i * 2} q${4 + i * 2} ${8 + i * 2} 0 ${16 + i * 4}`} stroke="#ffd27a" strokeWidth="1.2" fill="none" strokeLinecap="round" />
        </Move>
      ))}
      <Move kind="ripple" d={6} w={1}>
        <path d="M32 50 q-5 8 0 16" stroke="#ffd27a" strokeWidth="1.2" fill="none" strokeLinecap="round" />
      </Move>
    </>
  ),
  burst: {
    parts: [["dot", 6]],
    colors: ["#ffd27a", "#cfd5ff"],
    fx: [
      { motion: "wiggle", svg: G.BANG("Kssshh", "#cfd5ff", "#1b2a4a", 16), w: 60, y: -34, c: "#cfd5ff" },
      { motion: "toss", svg: SQUIGGLE, w: 26, dx: -58, y: -6, i: 1, c: "#e8ecff" },
      { motion: "toss", svg: SQUIGGLE, w: 24, dx: 54, y: -12, i: 2, rotate: -12, c: "#e8ecff" },
      { motion: "toss", svg: SQUIGGLE, w: 20, dx: -20, y: 4, i: 3, rotate: 14, c: "#e8ecff" },
    ],
  },
};

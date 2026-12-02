import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Aus der Demo: eine Schnecke mit Schleimspur und Schweißtropfen kriecht über die Strecke, darüber die Zeit.

const SLOWMO = G.glyph("0 0 34 38", `<rect x="14" y="1" width="6" height="4" rx="1" fill="#9fe3ff"/><circle cx="17" cy="21" r="15" fill="#0f2233" stroke="#9fe3ff" stroke-width="3"/><path d="M17 21 V11" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/><path d="M17 21 L24 25" stroke="#9fe3ff" stroke-width="2" stroke-linecap="round"/>`);

export default {
  kind: "negative",
  acc: "#9fe3ff",
  Scene: () => (
    <>
      <path d="M14 70 H86" stroke="#4a4f57" strokeWidth="2" />
      <path d="M62 68.4 H84" stroke="#9fe3ff" strokeWidth="2.4" opacity="0.4" />
      <Txt x={50} y={37} size={13} fill="#ff8f70">3:41</Txt>
      <Move kind="crawl" d={37} vars={{ "--x": "-28px" }}>
        <g transform="translate(26 6) translate(36 64) scale(1.4) translate(-36 -64)">
        <Tap kind="lift" vars={{ "--y": "-3px" }}>
          <path d="M30 64 q-2 -14 10 -14 q11 0 10 10 q0 4 -4 4 Z" fill="#c98a3a" />
          <path d="M40 52 a6 6 0 1 1 -5 8 a3.5 3.5 0 1 1 4 -4" fill="none" stroke="#7a4a12" strokeWidth="1.2" />
        </Tap>
        <path d="M22 64 q-2 -6 4 -6 h4 v6Z" fill="#b8c84a" />
        <path d="M23 58 l-2 -6 M26 58 l1 -6" stroke="#b8c84a" strokeWidth="1" />
        <circle cx="21" cy="52" r="1" fill="#fff" />
        <circle cx="27" cy="52" r="1" fill="#fff" />
        <Move kind="sink" d={8} vars={{ "--y": "12px" }}>
          <path d="M33 44 q2 3 0 5 q-2 -2 0 -5" fill="#9fe3ff" />
        </Move>
        </g>
      </Move>
    </>
  ),
  burst: {
    parts: [["bubble", 6]],
    colors: ["#9fe3ff", "#c98a3a"],
    fx: [
      { motion: "rise", svg: G.BANG("zzZ", "#b9e8ff", "#12324a", 18), w: 44, x: -14, y: -30, c: "#9fe3ff" },
      { motion: "spin-back", svg: SLOWMO, w: 30, x: 24, y: -10, i: 1, c: "#9fe3ff" },
    ],
  },
};

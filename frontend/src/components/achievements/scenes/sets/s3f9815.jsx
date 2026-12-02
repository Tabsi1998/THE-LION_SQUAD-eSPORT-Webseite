import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Aus der Demo: das Podest für 1, 2 und 3 - daneben baumelt eine Medaille mit der „4“.

export default {
  kind: "negative",
  acc: "#c98a52",
  Scene: () => (
    <>
      <g fill="#3a3f47">
        <rect x="38" y="34" width="14" height="30" />
        <rect x="24" y="44" width="14" height="20" />
        <rect x="52" y="50" width="14" height="14" />
      </g>
      <g>
        <Txt x={45} y={42} size={7} fill="#8a919b">1</Txt>
        <Txt x={31} y={52} size={7} fill="#8a919b">2</Txt>
        <Txt x={59} y={58} size={7} fill="#8a919b">3</Txt>
      </g>
      <rect x="18" y="64" width="66" height="18" fill="#23262c" />
      <rect x="68" y="60" width="14" height="4" fill="#2a2d33" />
      <Tap kind="swing" origin="75px 30px" vars={{ "--a": "26deg" }}>
        <Move kind="sway" d={12} origin="75px 30px" vars={{ "--a": "8deg" }}>
          <path d="M75 30 L75 44" stroke="#c8231b" strokeWidth="1.4" />
          <circle cx="75" cy="49" r="6" fill="#a8693a" stroke="#5e3517" strokeWidth="1" />
          <path d="M71.4 47 q3.6 -1.4 7.2 0 M71 50.4 q4 -1 8 0" stroke="#5e3517" strokeWidth="0.5" fill="none" opacity="0.7" />
          <Txt x={75} y={51.8} size={7} fill="#fff2d8">4</Txt>
        </Move>
      </Tap>
    </>
  ),
  burst: {
    parts: [["confetti", 12]],
    colors: ["#6a6f78", "#8a919b", "#a8693a"],
    fx: [{ motion: "rise", svg: G.SAY("So knapp …", { bg: "#f3e2c7" }), w: 76, x: 6, y: -32, c: "#a8693a" }],
  },
};

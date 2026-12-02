import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine riesige Feststelltaste mit Kapitänsmütze, das Lämpchen leuchtet. Beim Antippen wächst ein „A“ riesig auf.

export default {
  kind: "negative",
  acc: "#e8ecf2",
  Scene: () => (
    <>
      <Tap kind="lift" vars={{ "--y": "2.6px" }}>
        <rect x="26" y="44" width="48" height="30" rx="4" fill="#9aa1aa" />
        <rect x="27.4" y="42" width="45.2" height="27" rx="3.4" fill="#e8ecf2" stroke="#8a919b" strokeWidth="0.8" />
        <path d="M45 61 V56 H41.6 L50 47.6 L58.4 56 H55 V61Z" fill="none" stroke="#3a3f47" strokeWidth="1.3" strokeLinejoin="round" />
        <path d="M45 64 H55" stroke="#3a3f47" strokeWidth="1.3" strokeLinecap="round" />
        <circle cx="33" cy="47" r="2.4" fill="#1b1d22" />
        <Move kind="pulse" d={8}>
          <circle cx="33" cy="47" r="1.6" fill="#6fdc8c" />
        </Move>
      </Tap>
      <path d="M36 42 Q50 26 64 42Z" fill="#1b2a4a" />
      <rect x="35" y="40" width="30" height="3.2" rx="1.2" fill="#0e1830" />
      <path d="M50 31.6 v5 M47.6 34 h4.8" stroke="#ffd27a" strokeWidth="1" />
      <circle cx="50" cy="36.6" r="1.4" fill="none" stroke="#ffd27a" strokeWidth="0.8" />
      <Tap kind="show">
        <Tap kind="zoom" origin="50px 58px" vars={{ "--k": "2.1" }}>
          <rect x="43" y="50" width="14" height="14" rx="2" fill="#1b2a4a" />
          <Txt x={50} y={62} size={13} fill="#f4f6f8">A</Txt>
        </Tap>
      </Tap>
    </>
  ),
  burst: {
    parts: [["pixel", 8]],
    colors: ["#e8ecf2", "#ffd27a"],
    fx: [{ motion: "ring", svg: G.RING("#e8ecf2", 2), w: 96, i: 2, c: "#e8ecf2" }],
  },
};

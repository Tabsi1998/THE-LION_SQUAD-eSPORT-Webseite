import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Drei Türen - eine Figur steht hochmotiviert vor der falschen, ein Pfeil zeigt zur richtigen.

function Door({ x, fill }) {
  return (
    <g>
      <rect x={x} y="38" width="13" height="32" rx="0.8" fill={fill} stroke="#111317" strokeWidth="0.8" />
      <circle cx={x + 10.4} cy="55" r="0.9" fill="#ffd27a" />
    </g>
  );
}

export default {
  kind: "negative",
  acc: "#6fdc8c",
  Scene: () => (
    <>
      <rect x="18" y="70" width="66" height="12" fill="#2b2f36" />
      <rect x="18" y="34" width="66" height="36" fill="#262a33" />
      <Tap kind="slide" vars={{ "--x": "40px" }}>
        <Door x={23} fill="#8a5a2b" />
      </Tap>
      <Door x={43} fill="#5b616b" />
      <Tap kind="slide" vars={{ "--x": "-40px" }}>
        <Door x={63} fill="#2f7a4a" />
      </Tap>
      <Move kind="nudge" d={8} vars={{ "--x": "0px", "--y": "2px" }}>
        <path d="M69.5 25 V33 M65.6 29.6 L69.5 34 L73.4 29.6" stroke="#6fdc8c" strokeWidth="2.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </Move>
      <Tap kind="hide">
        <Figure x={29} y={79} s={1.55} shirt="#ff9a3c" arms="up" />
      </Tap>
      <Tap kind="show">
        <Figure x={29} y={79} s={1.55} shirt="#ff9a3c" arms="wave" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["confetti", 8]],
    colors: ["#8a5a2b", "#6fdc8c", "#ffd27a"],
    fx: [{ motion: "pop", svg: G.SAY("Hi!", { bg: "#e9fbe9" }), w: 36, x: -18, y: -30, c: "#6fdc8c" }],
  },
};

import { Move, Tap } from "../geometry";
import { Figure, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Drei Türen - eine Figur steht hochmotiviert vor der falschen, ein Pfeil zeigt zur richtigen.

function Door({ x, fill, n }) {
  return (
    <g>
      <rect x={x} y="38" width="13" height="32" rx="0.8" fill={fill} stroke="#111317" strokeWidth="0.8" />
      <circle cx={x + 10.4} cy="55" r="0.9" fill="#ffd27a" />
      <Txt x={x + 6.5} y={44.4} size={5} fill="#f4f6f8">{n}</Txt>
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
        <Door x={23} fill="#8a5a2b" n="1" />
      </Tap>
      <Door x={43} fill="#5b616b" n="2" />
      <Tap kind="slide" vars={{ "--x": "-40px" }}>
        <Door x={63} fill="#2f7a4a" n="3" />
      </Tap>
      <Move kind="nudge" d={8} vars={{ "--x": "0px", "--y": "2px" }}>
        <path d="M69.5 26 V32 M66.6 29.6 L69.5 33 L72.4 29.6" stroke="#6fdc8c" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </Move>
      <Tap kind="hide">
        <Figure x={29} y={78} s={1.05} shirt="#ff9a3c" arms="up" />
      </Tap>
      <Tap kind="show">
        <Figure x={29} y={78} s={1.05} shirt="#ff9a3c" arms="wave" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["confetti", 8]],
    colors: ["#8a5a2b", "#6fdc8c", "#ffd27a"],
    fx: [{ motion: "pop", svg: G.SAY("Hi!", { bg: "#e9fbe9" }), w: 36, x: -18, y: -30, c: "#6fdc8c" }],
  },
};

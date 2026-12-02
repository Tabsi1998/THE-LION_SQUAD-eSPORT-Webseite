import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Zwei Figürchen - eines spritzt das andere mit der Wasserpistole nass.

export default {
  kind: "negative",
  acc: "#7ad3ff",
  field: ["#17222c", "#0b1117"],
  Scene: () => (
    <>
      <rect x="18" y="72" width="66" height="10" fill="#22303a" />
      <Figure x={32} y={72} s={1.05} shirt="#4f8fd6" arms="hold" />
      <path d="M35.8 64.6 h6 v2 h-2.6 v3 h-2Z" fill="#ff9a3c" />
      {[0, 1, 2, 3].map((i) => (
        <Move key={i} kind="chase" d={5} w={i * 0.6}>
          <circle cx={45 + i * 4} cy={63 - Math.sin(((i + 0.5) / 4) * Math.PI) * 4} r="1.1" fill="#7ad3ff" />
        </Move>
      ))}
      <Tap kind="shake">
        <Figure x={66} y={72} s={1.05} shirt="#6fdc8c" face="o" flip />
        <path d="M61 56 q-2 -3 0 -5 M71 55 q2 -3 0 -5" stroke="#7ad3ff" strokeWidth="0.9" fill="none" />
      </Tap>
      {[62, 69].map((x, i) => (
        <Move key={x} kind="sink" d={7} w={i * 3} vars={{ "--y": "7px" }}>
          <path d={`M${x} 64 q1.4 2 0 3.4 q-1.4 -1.4 0 -3.4`} fill="#7ad3ff" />
        </Move>
      ))}
    </>
  ),
  burst: {
    parts: [["dot", 14]],
    colors: ["#7ad3ff", "#b9e8ff", "#ffffff"],
    fx: [{ motion: "pop", svg: G.SAY("Sorry!", { bg: "#e8f4ff" }), w: 54, x: -14, y: -32, i: 2, c: "#7ad3ff" }],
  },
};

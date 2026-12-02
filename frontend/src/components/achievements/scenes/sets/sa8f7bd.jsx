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
      <rect x="18" y="76" width="66" height="6" fill="#22303a" />
      <Figure x={29} y={76} s={1.6} shirt="#4f8fd6" arms="hold" />
      <path d="M37 66.4 h9 v3.2 h-4 v4.4 h-3Z" fill="#ff9a3c" stroke="#7a3a0a" strokeWidth="0.5" />
      {[0, 1, 2, 3].map((i) => (
        <Move key={i} kind="chase" d={5} w={i * 0.6}>
          <circle cx={49 + i * 4.2} cy={66 - Math.sin(((i + 0.5) / 4) * Math.PI) * 5} r="1.7" fill="#7ad3ff" />
        </Move>
      ))}
      <Tap kind="shake">
        <Figure x={71} y={76} s={1.6} shirt="#6fdc8c" face="o" flip />
        <path d="M63 52 q-2.4 -3.6 0 -6 M79 51 q2.4 -3.6 0 -6" stroke="#7ad3ff" strokeWidth="1.3" fill="none" />
      </Tap>
      {[66, 75].map((x, i) => (
        <Move key={x} kind="sink" d={7} w={i * 3} vars={{ "--y": "7px" }}>
          <path d={`M${x} 64 q2 2.8 0 4.6 q-2 -1.8 0 -4.6`} fill="#7ad3ff" />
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

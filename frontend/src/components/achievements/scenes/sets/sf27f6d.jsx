import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Turnierbaum mit leuchtendem Gegnerfeld - die Figur hat die Brille auf der Stirn. Beim Antippen rutscht sie auf die Nase.

export default {
  kind: "negative",
  acc: "#ffd27a",
  Scene: () => (
    <>
      <g fill="#2a2f38" stroke="#8a919b" strokeWidth="0.6">
        {[30, 40, 52, 62].map((y) => <rect key={y} x="48" y={y} width="12" height="6" rx="0.8" />)}
        <rect x="68" y="55" width="12" height="6" rx="0.8" />
      </g>
      <path d="M60 33 H64 V43 H60 M64 38 H68 M60 55 H64 V65 H60 M64 58 H68" stroke="#8a919b" strokeWidth="0.8" fill="none" />
      <Move kind="pulse" d={6}>
        <rect x="68" y="35" width="12" height="6" rx="0.8" fill="#ffd27a" />
      </Move>
      <rect x="48" y="40" width="12" height="6" rx="0.8" fill="#7ad3ff" />
      <Tap kind="show" w={2}>
        <path d="M60 43 H64 V38 H68" stroke="#ffd27a" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      </Tap>
      <rect x="18" y="74" width="66" height="8" fill="#23272e" />
      <Figure x={32} y={74} s={1.3} shirt="#7ad3ff" arms="down" face="flat" />
      <Tap kind="slide" w={1} vars={{ "--x": "0px", "--y": "2px" }}>
        <g stroke="#e8ecf2" strokeWidth="0.7" fill="#7ad3ff" fillOpacity="0.25">
          <circle cx="31.2" cy="56" r="1.5" />
          <circle cx="34.6" cy="56" r="1.5" />
          <path d="M32.7 56 h0.4" />
        </g>
      </Tap>
    </>
  ),
  burst: {
    parts: [["star", 6]],
    colors: ["#ffd27a", "#ffffff"],
    fx: [{ motion: "pop", svg: G.SAY("Aha!", { bg: "#fff2c4" }), w: 44, x: 10, y: -30, i: 3, c: "#ffd27a" }],
  },
};

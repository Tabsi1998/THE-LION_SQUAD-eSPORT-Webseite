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
      <g fill="#2a2f38" stroke="#8a919b" strokeWidth="0.9">
        {[27, 39, 51, 63].map((y) => <rect key={y} x="44" y={y} width="15" height="8" rx="1" />)}
        <rect x="66" y="55" width="15" height="8" rx="1" />
      </g>
      <path d="M59 31 H62.6 V43 H59 M62.6 37 H66 M59 55 H62.6 V67 H59 M62.6 59 H66" stroke="#8a919b" strokeWidth="1.2" fill="none" />
      <Move kind="pulse" d={6}>
        <rect x="66" y="33" width="15" height="8" rx="1" fill="#ffd27a" />
      </Move>
      <rect x="44" y="39" width="15" height="8" rx="1" fill="#7ad3ff" />
      <Tap kind="show" w={2}>
        <path d="M59 43 H62.6 V37 H66" stroke="#ffd27a" strokeWidth="2.4" fill="none" strokeLinecap="round" />
      </Tap>
      <rect x="18" y="76" width="66" height="6" fill="#23272e" />
      <Figure x={29} y={78} s={1.75} shirt="#7ad3ff" arms="down" face="flat" />
      <Tap kind="slide" w={1} vars={{ "--x": "0px", "--y": "2.6px" }}>
        <g stroke="#e8ecf2" strokeWidth="0.9" fill="#7ad3ff" fillOpacity="0.3">
          <circle cx="27.8" cy="54" r="2.1" />
          <circle cx="32.6" cy="54" r="2.1" />
          <path d="M29.9 54 h0.6" />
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

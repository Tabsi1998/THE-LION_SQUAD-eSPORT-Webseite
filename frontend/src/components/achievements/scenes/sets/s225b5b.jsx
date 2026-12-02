import { Move, Tap } from "../geometry";
import { Controller } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Controller mit Batteriezeichen, der letzte Balken blinkt rot. Beim Antippen schläft er ein und sackt zusammen.

export default {
  kind: "negative",
  acc: "#7ad3ff",
  field: ["#151b26", "#0a0d13"],
  Scene: () => (
    <>
      <Controller x={44} y={60} s={1.25} fill="#3b4250" light="#1b1d22" />
      <Tap kind="dim">
        <circle cx="44" cy="55.5" r="1.1" fill="#7ad3ff" />
        <circle cx="44" cy="55.5" r="2.2" fill="#7ad3ff" opacity="0.25" />
      </Tap>
      <rect x="58" y="30" width="18" height="9" rx="1.6" fill="none" stroke="#e8ecf2" strokeWidth="1.1" />
      <rect x="76" y="32.6" width="2" height="3.8" rx="0.6" fill="#e8ecf2" />
      <Move kind="flash" d={3}>
        <rect x="59.6" y="31.6" width="4.4" height="5.8" rx="0.6" fill="#ff5a4e" />
      </Move>
      <rect x="65" y="31.6" width="4.4" height="5.8" rx="0.6" fill="#2a2f38" />
      <rect x="70.4" y="31.6" width="4.4" height="5.8" rx="0.6" fill="#2a2f38" />
      <rect x="18" y="72" width="66" height="10" fill="#1d222b" />
    </>
  ),
  burst: {
    shake: "sink",
    parts: [["bubble", 5]],
    colors: ["#cfd5ff", "#7ad3ff"],
    fx: [{ motion: "rise", svg: G.SAY("Gääähn … o", { bg: "#e8ecff" }), w: 74, x: 10, y: -26, i: 2, c: "#cfd5ff" }],
  },
};

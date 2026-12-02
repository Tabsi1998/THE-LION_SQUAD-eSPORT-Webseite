import { Move, Tap } from "../geometry";
import { Controller } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Controller fliegt in hohem Bogen auf ein dickes Kissen zu - und landet ganz weich.

export default {
  kind: "negative",
  acc: "#b48cff",
  field: ["#1e1a2a", "#0f0d16"],
  Scene: () => (
    <>
      <path d="M30 50 Q48 24 68 56" stroke="#8a919b" strokeWidth="1.2" strokeDasharray="2 2.4" fill="none" opacity="0.6" />
      <Tap kind="squeeze" origin="68px 70px">
        <path d="M57 75 Q55 65 62 64.4 H75 Q82 65 80 75 Q68 78 57 75Z" fill="#e8dcf8" stroke="#a48ad6" strokeWidth="1.2" />
        <path d="M60 67 Q68 69 77 67" stroke="#c9b6ff" strokeWidth="1" fill="none" />
      </Tap>
      <Move kind="arc" d={14} vars={{ "--x": "36px", "--y": "-14px" }}>
        <Controller x={30} y={52} s={0.8} fill="#5a6474" />
      </Move>
      <Tap kind="drop">
        <Controller x={68} y={64} s={0.7} fill="#5a6474" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["feather", 14]],
    colors: ["#ffffff", "#e8dcf8", "#cfd5ff"],
    fx: [{ motion: "pop", svg: G.BANG("Plumps", "#e8dcf8", "#3a2a5a", 16), w: 60, x: 10, y: -30, i: 1, c: "#e8dcf8" }],
  },
};

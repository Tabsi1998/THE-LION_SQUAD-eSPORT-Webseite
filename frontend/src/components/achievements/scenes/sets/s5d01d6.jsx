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
      <path d="M26 58 Q44 30 64 58" stroke="#8a919b" strokeWidth="0.8" strokeDasharray="1.5 2" fill="none" opacity="0.55" />
      <Tap kind="squeeze" origin="66px 68px">
        <path d="M50 73 Q48 62 57 61 H75 Q84 62 82 73 Q66 77 50 73Z" fill="#e8dcf8" stroke="#a48ad6" strokeWidth="1" />
        <path d="M54 64 Q66 66 78 64" stroke="#c9b6ff" strokeWidth="0.8" fill="none" />
        <circle cx="56" cy="70" r="0.8" fill="#a48ad6" />
        <circle cx="77" cy="70" r="0.8" fill="#a48ad6" />
      </Tap>
      <Move kind="arc" d={14} vars={{ "--x": "34px", "--y": "-16px" }}>
        <Controller x={28} y={58} s={0.6} fill="#5a6474" />
      </Move>
      <Tap kind="drop">
        <Controller x={66} y={63} s={0.55} fill="#5a6474" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["feather", 14]],
    colors: ["#ffffff", "#e8dcf8", "#cfd5ff"],
    fx: [{ motion: "pop", svg: G.BANG("Plumps", "#e8dcf8", "#3a2a5a", 16), w: 60, x: 10, y: -30, i: 1, c: "#e8dcf8" }],
  },
};

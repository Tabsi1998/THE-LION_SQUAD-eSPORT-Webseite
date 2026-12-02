import { Move, Tap } from "../geometry";
import { Monitor } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Turm aus Router, Konsole und Bildschirm, der bedenklich schwankt. Beim Antippen wird ein Kabel gezogen - „Puh“.

export default {
  kind: "negative",
  acc: "#c9ced6",
  Scene: () => (
    <>
      <rect x="18" y="72" width="66" height="10" fill="#3a2d22" />
      <Tap kind="swing" w={1} origin="44px 72px" vars={{ "--a": "12deg" }}>
        <Move kind="sway" d={10} origin="44px 72px" vars={{ "--a": "2.4deg" }}>
          <rect x="33" y="64" width="22" height="8" rx="1.4" fill="#e8ecf2" stroke="#8a919b" strokeWidth="0.6" />
          <path d="M36 64 L34 57 M52 64 L54 57" stroke="#e8ecf2" strokeWidth="1" strokeLinecap="round" />
          <circle cx="38" cy="68" r="0.8" fill="#6fdc8c" />
          <circle cx="41" cy="68" r="0.8" fill="#6fdc8c" />
          <rect x="35" y="56" width="18" height="8" rx="1.4" fill="#1b1d22" stroke="#5b616b" strokeWidth="0.6" />
          <path d="M38 60 h8" stroke="#7ad3ff" strokeWidth="1" />
          <g transform="rotate(-4 44 46)">
            <Monitor x={31} y={34} w={26} h={16} screen="#16324a" />
          </g>
        </Move>
      </Tap>
      <path d="M55 69 Q64 70 68 74" stroke="#1b1d22" strokeWidth="1.4" fill="none" />
      <Tap kind="slide" vars={{ "--x": "9px", "--y": "1px" }}>
        <path d="M68 74 Q72 76 76 74" stroke="#1b1d22" strokeWidth="1.4" fill="none" />
        <rect x="75" y="72" width="5" height="4" rx="0.8" fill="#c9ced6" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 6]],
    colors: ["#7ad3ff", "#c9ced6"],
    fx: [{ motion: "pop", svg: G.SAY("Puh …", { tail: "right" }), w: 48, x: 14, y: -30, i: 4, c: "#c9ced6" }],
  },
};

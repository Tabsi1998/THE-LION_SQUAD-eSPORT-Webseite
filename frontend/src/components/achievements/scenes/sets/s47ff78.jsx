import { Move, Tap } from "../geometry";
import { Figure, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Kamera mit Live-Punkt, davor singt eine Figur - nur die Notenzeichen bleiben blass. Beim Antippen: „??“ im Chat.

function Note({ x, y }) {
  return <path d={`M${x} ${y} V${y - 6} L${x + 4} ${y - 7} V${y - 1}`} fill="none" stroke="#cfe9ff" strokeWidth="0.9" />;
}

export default {
  kind: "negative",
  acc: "#ff5a4e",
  Scene: () => (
    <>
      <rect x="18" y="74" width="66" height="8" fill="#23272e" />
      <path d="M24 74 L29 52 L34 74 M29 52 V74" stroke="#8a919b" strokeWidth="0.9" fill="none" />
      <rect x="21" y="42" width="16" height="10" rx="1.4" fill="#3a3f47" />
      <circle cx="29" cy="47" r="3" fill="#16324a" stroke="#c9ced6" strokeWidth="0.7" />
      <Move kind="pulse" d={5}>
        <circle cx="23.6" cy="38" r="1.4" fill="#ff5a4e" />
      </Move>
      <Txt x={30} y={39.6} size={4} fill="#ff8f70">LIVE</Txt>
      <Figure x={52} y={74} s={1.15} shirt="#ff7ab8" arms="up" face="o" />
      {[0, 1].map((i) => (
        <Move key={i} kind="rise" d={11} w={i * 5} vars={{ "--y": "-14px" }}>
          <g opacity="0.35"><Note x={57 + i * 4} y={52} /></g>
        </Move>
      ))}
      <rect x="75" y="32" width="2" height="30" rx="1" fill="#3a3f47" />
      <Tap kind="lift" vars={{ "--y": "-20px" }}>
        <rect x="72.4" y="56" width="7.2" height="3.6" rx="1" fill="#7ad3ff" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["bubble", 8]],
    colors: ["#7ad3ff", "#e8f4ff"],
    fx: [
      { motion: "rise", svg: G.SAY("??"), w: 30, x: -14, y: -24, c: "#e8f4ff" },
      { motion: "rise", svg: G.SAY("??", { bg: "#e8f4ff", tail: "right" }), w: 26, x: 12, y: -30, i: 2, c: "#7ad3ff" },
    ],
  },
};

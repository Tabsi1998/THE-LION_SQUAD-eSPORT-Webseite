import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Kamera mit Live-Punkt, davor singt eine Figur - nur die Notenzeichen bleiben blass. Beim Antippen: „??“ im Chat.

function Note({ x, y }) {
  return (
    <g fill="#cfe9ff" stroke="#cfe9ff">
      <path d={`M${x} ${y} V${y - 9} L${x + 6} ${y - 10.4} V${y - 1.4}`} fill="none" strokeWidth="1.4" />
      <ellipse cx={x - 1.6} cy={y} rx="2" ry="1.5" strokeWidth="0" />
      <ellipse cx={x + 4.4} cy={y - 1.4} rx="2" ry="1.5" strokeWidth="0" />
    </g>
  );
}

export default {
  kind: "negative",
  acc: "#ff5a4e",
  Scene: () => (
    <>
      <rect x="18" y="74" width="66" height="8" fill="#23272e" />
      <path d="M21 74 L28 54 L35 74 M28 54 V74" stroke="#8a919b" strokeWidth="1.3" fill="none" />
      <rect x="18.6" y="40" width="20" height="14" rx="2" fill="#3a3f47" />
      <circle cx="28.6" cy="47" r="4.4" fill="#16324a" stroke="#c9ced6" strokeWidth="1.1" />
      <Move kind="pulse" d={5}>
        <circle cx="23" cy="33.6" r="3" fill="#ff5a4e" />
        <circle cx="23" cy="33.6" r="5" fill="#ff5a4e" opacity="0.25" />
      </Move>
      <Figure x={52} y={77} s={1.65} shirt="#ff7ab8" arms="up" face="o" />
      {[0, 1].map((i) => (
        <Move key={i} kind="rise" d={11} w={i * 5} vars={{ "--y": "-14px" }}>
          <g opacity="0.4"><Note x={60 + i * 7} y={44 + i * 4} /></g>
        </Move>
      ))}
      <rect x="77" y="30" width="2.4" height="34" rx="1.2" fill="#3a3f47" />
      <Tap kind="lift" vars={{ "--y": "-22px" }}>
        <rect x="74" y="58" width="8.4" height="4.6" rx="1.2" fill="#7ad3ff" />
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

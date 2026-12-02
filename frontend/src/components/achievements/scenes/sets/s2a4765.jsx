import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Bobby-Car mit Heckspoiler auf der Rennstrecke, Speed-Linien. Beim Antippen gibt es Gas - und der Spoiler fällt ab.

export default {
  kind: "negative",
  acc: "#ff5a4e",
  Scene: () => (
    <>
      <rect x="18" y="62" width="66" height="20" fill="#2b2f36" />
      {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => <rect key={i} x={18 + i * 8} y="60" width="8" height="2.4" fill={i % 2 ? "#f2f4f8" : "#e5484d"} />)}
      {[44, 50, 56].map((y, i) => (
        <Move key={y} kind="drift" d={6} w={i} vars={{ "--x": "-10px" }}>
          <path d={`M${22 + i * 2} ${y} h${10 - i * 2}`} stroke="#cfd5dd" strokeWidth="1" strokeLinecap="round" opacity="0.7" />
        </Move>
      ))}
      <Tap kind="slide" vars={{ "--x": "9px" }}>
        <path d="M38 64 Q36 54 44 53 H52 L54 48 H58 L60 53 Q68 53 68 60 V64Z" fill="#e5484d" stroke="#7a1c16" strokeWidth="0.8" strokeLinejoin="round" />
        <rect x="50" y="49" width="5" height="4" rx="1.2" fill="#1b1d22" />
        <path d="M60 52 L63 46" stroke="#1b1d22" strokeWidth="1.2" strokeLinecap="round" />
        <circle cx="63.4" cy="45.4" r="1.6" fill="none" stroke="#1b1d22" strokeWidth="1" />
        <circle cx="44" cy="65" r="3.6" fill="#f4f6f8" stroke="#1b1d22" strokeWidth="1" />
        <circle cx="62" cy="65" r="3.6" fill="#f4f6f8" stroke="#1b1d22" strokeWidth="1" />
        <Tap kind="fall" w={1} vars={{ "--x": "-10px", "--y": "16px", "--a": "-80deg" }}>
          <path d="M40 54 L37 47" stroke="#3a3f47" strokeWidth="1.2" />
          <rect x="32" y="44.6" width="10" height="2.8" rx="0.8" fill="#ffd27a" stroke="#3a2205" strokeWidth="0.5" />
        </Tap>
      </Tap>
    </>
  ),
  burst: {
    parts: [["streak", 8]],
    colors: ["#ff5a4e", "#ffd27a"],
    fx: [
      { motion: "pop", svg: G.BANG("Brumm", "#ffd27a", "#3a2205", 16), w: 56, x: -12, y: -28, c: "#ffd27a" },
      { motion: "rise", svg: G.PUFF("#c9ced6", "#6b717b"), w: 32, x: -28, y: 6, i: 1, c: "#c9ced6" },
    ],
  },
};

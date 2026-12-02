import { Move, Tap } from "../geometry";
import { SKIN } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Tastatur, auf der zwei Fingerfigürchen Handstand machen. Beim Antippen springen die Tasten wie Popcorn.

const KEYS = Array.from({ length: 21 }, (_, i) => [24 + (i % 7) * 7.6, 58 + Math.floor(i / 7) * 5.6, i]);

function Acrobat({ x, shirt }) {
  return (
    <Move kind="sway" d={8} origin={`${x}px 57px`} vars={{ "--a": "5deg" }}>
      <path d={`M${x - 1.6} 57 V52 M${x + 1.6} 57 V52`} stroke={SKIN} strokeWidth="1.3" strokeLinecap="round" />
      <circle cx={x} cy="54" r="2.4" fill={SKIN} />
      <rect x={x - 2.8} y="44" width="5.6" height="7.6" rx="2" fill={shirt} />
      <path d={`M${x - 1.4} 44 L${x - 3.4} 37.6 M${x + 1.4} 44 L${x + 3.4} 37.6`} stroke="#2b2f38" strokeWidth="1.6" strokeLinecap="round" />
    </Move>
  );
}

export default {
  kind: "negative",
  acc: "#cfd5dd",
  Scene: () => (
    <>
      <rect x="20" y="55" width="60" height="21" rx="2" fill="#2a2f38" stroke="#5b616b" strokeWidth="0.8" />
      {KEYS.map(([x, y, i]) => (
        <Tap key={i} kind="hop" w={(i * 7) % 11 * 0.35} vars={{ "--y": "-5px" }}>
          <rect x={x} y={y} width="6" height="4.4" rx="0.8" fill="#4a5262" stroke="#1b1d22" strokeWidth="0.4" />
        </Tap>
      ))}
      <Acrobat x={36} shirt="#ff7ab8" />
      <Acrobat x={62} shirt="#7ad3ff" />
    </>
  ),
  burst: {
    parts: [["chip", 10]],
    colors: ["#cfd5dd", "#7ad3ff", "#ff7ab8"],
    fx: [{ motion: "pop", svg: G.BANG("Klack!", "#e8ecf2", "#1b1d22", 16), w: 56, y: -34, i: 2, c: "#cfd5dd" }],
  },
};

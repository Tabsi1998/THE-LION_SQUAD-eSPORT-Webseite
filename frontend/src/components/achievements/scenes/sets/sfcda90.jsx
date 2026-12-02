import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Zwei Fenster wechseln sich ständig ab. Beim Antippen schnappen sie zu einem Mini-Pokal aus Fenstern zusammen.

const WINDOW_CUP = G.glyph("0 0 40 40", `<rect x="8" y="3" width="24" height="17" rx="2" fill="#16324a" stroke="#ffd27a" stroke-width="1.6"/><rect x="8" y="3" width="24" height="4.6" rx="2" fill="#ffd27a"/><rect x="11" y="10" width="8" height="7" fill="#7ad3ff"/><rect x="21" y="10" width="8" height="7" fill="#ff9a3c"/><path d="M8 6 H3 Q2 14 8 15 M32 6 H37 Q38 14 32 15" fill="none" stroke="#ffd27a" stroke-width="1.6"/><rect x="17.5" y="20" width="5" height="8" fill="#ffd27a"/><rect x="11" y="28" width="18" height="6" rx="1.4" fill="#ffd27a" stroke="#3a2205" stroke-width="1"/>`);

function Win({ x, y, bar, body }) {
  return (
    <g>
      <rect x={x} y={y} width="34" height="24" rx="1.4" fill={body} stroke="#111317" strokeWidth="0.8" />
      <rect x={x} y={y} width="34" height="5" rx="1.4" fill={bar} />
      <circle cx={x + 30.6} cy={y + 2.5} r="1" fill="#111317" />
      <path d={`M${x + 4} ${y + 11} h18 M${x + 4} ${y + 15} h24 M${x + 4} ${y + 19} h12`} stroke="#ffffff" strokeOpacity="0.35" strokeWidth="1.2" />
    </g>
  );
}

export default {
  kind: "negative",
  acc: "#7ad3ff",
  Scene: () => (
    <>
      <Tap kind="squeeze" origin="50px 46px">
        <Move kind="swap" d={6}>
          <Win x={22} y={27} bar="#7ad3ff" body="#1a3552" />
        </Move>
        <Move kind="swap" d={6} w={-3}>
          <Win x={44} y={36} bar="#ff9a3c" body="#3a2a1a" />
        </Move>
      </Tap>
      <rect x="18" y="64" width="66" height="18" fill="#1b1d22" />
      <rect x="22" y="66" width="22" height="12" rx="1.6" fill="#3a3f47" stroke="#8a919b" strokeWidth="0.8" />
      <Txt x={33} y={75.4} size={9.5} fill="#e8ecf2">Alt</Txt>
      <rect x="47" y="66" width="22" height="12" rx="1.6" fill="#3a3f47" stroke="#8a919b" strokeWidth="0.8" />
      <Txt x={58} y={75.4} size={9.5} fill="#e8ecf2">Tab</Txt>
    </>
  ),
  burst: {
    parts: [["confetti", 10]],
    colors: ["#7ad3ff", "#ff9a3c", "#ffd27a"],
    fx: [{ motion: "pop", svg: WINDOW_CUP, w: 42, y: -32, i: 1, c: "#ffd27a" }],
  },
};

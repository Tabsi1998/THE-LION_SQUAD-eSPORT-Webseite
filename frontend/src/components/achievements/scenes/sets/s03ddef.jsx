import { Move, Tap } from "../geometry";
import { Car, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Auto am Streckenrand mit Warndreieck, aus der Motorhaube kräuselt Dampf.

const WRENCH = G.glyph("0 0 30 30", `<path d="M7 25 L17.4 14.6 A6.5 6.5 0 0 1 24.8 5.2 L20.6 9.4 L21.4 12.6 L24.6 13.4 L28.8 9.2 A6.5 6.5 0 0 1 19.4 16.6 L9 27Z" fill="#c9ced6" stroke="#4a4f57" stroke-width="1.2" stroke-linejoin="round"/>`);

export default {
  kind: "negative",
  acc: "#9aa1aa",
  Scene: () => (
    <>
      <rect x="18" y="70" width="66" height="12" fill="#2b2f36" />
      <path d="M18 70 H84" stroke="#e8ecf2" strokeWidth="1.2" strokeDasharray="4 3" opacity="0.6" />
      <rect x="18" y="62" width="66" height="8" fill="#2f4a2c" />
      <Car x={38} y={70} s={1.4} body="#4f8fd6" />
      <Tap kind="tilt" origin="46.4px 58.6px" vars={{ "--a": "-38deg" }}>
        <path d="M46.4 58.6 L57.4 59.8 L57.2 61.6 L46.4 60.8Z" fill="#3a6ea8" />
      </Tap>
      {[0, 1, 2].map((i) => (
        <Move key={i} kind="rise" d={10} w={i * 3.2} vars={{ "--y": "-18px" }}>
          <circle cx={50 + i * 3.4} cy="54" r={2.8 + i * 0.8} fill="#e8ecf2" opacity="0.85" />
        </Move>
      ))}
      <path d="M72 42 L82 60 H62Z" fill="#1b1d22" stroke="#ff5a4e" strokeWidth="2.2" strokeLinejoin="round" />
      <Txt x={72} y={58} size={12} fill="#ff8f70">!</Txt>
    </>
  ),
  burst: {
    parts: [["wisp", 10]],
    colors: ["#ffffff", "#dfe4ea"],
    fx: [
      { motion: "pop", svg: G.PUFF("#eef1f5", "#9aa1aa"), w: 74, y: -22, c: "#eef1f5" },
      { motion: "rise", svg: G.BANG("Pfffff", "#eef1f5", "#3a3f47", 14), w: 62, y: -44, i: 2, c: "#eef1f5" },
      { motion: "spin", svg: WRENCH, w: 26, x: 30, y: -6, i: 1, c: "#c9ced6" },
    ],
  },
};

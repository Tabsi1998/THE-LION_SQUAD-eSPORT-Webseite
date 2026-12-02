import { Glint, Tap } from "../geometry";
import { Figure, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Figur mit Stirnband auf dem Siegerpodest, daneben ein glänzender Pokal. Beim Antippen: Gong - und der Pokal schrumpft.

export default {
  kind: "negative",
  acc: "#e3b23c",
  Scene: () => (
    <>
      <rect x="18" y="76" width="66" height="6" fill="#23262c" />
      <g transform="translate(50 76) scale(1.2) translate(-50 -76)">
      <rect x="25" y="62" width="16" height="14" fill="#5b616b" />
      <rect x="41" y="54" width="18" height="22" fill="#8a919b" />
      <rect x="59" y="66" width="16" height="10" fill="#4a4f57" />
      <Txt x={50} y={67} size={9} fill="#1b1d22">1</Txt>
      <Tap kind="hop" w={2} vars={{ "--y": "-3px" }}>
        <Figure x={47} y={54} s={1.15} shirt="#7ad3ff" arms="up" hat="band" hatColor="#ff5a4e" />
      </Tap>
      <Tap kind="zoom" w={1} origin="57px 54px" vars={{ "--k": "0.45" }}>
        <path d="M52 37 H62 V42 A5 5 0 0 1 52 42Z" fill="#e3b23c" stroke="#7a560a" strokeWidth="0.7" />
        <path d="M52 38.4 H49.6 Q49 42.4 52.6 43 M62 38.4 H64.4 Q65 42.4 61.4 43" fill="none" stroke="#e3b23c" strokeWidth="1" />
        <rect x="56" y="47" width="2" height="3.6" fill="#e3b23c" />
        <rect x="53" y="50.4" width="8" height="3.6" rx="0.8" fill="#e3b23c" stroke="#7a560a" strokeWidth="0.6" />
        <path d="M54 38.6 v3" stroke="#fff2b8" strokeWidth="1" strokeLinecap="round" />
      </Tap>
      <Glint x={64} y={35} r={3.2} w={2} />
      <Glint x={51} y={33} r={2.2} w={6} />
      </g>
    </>
  ),
  burst: {
    parts: [["star", 6]],
    colors: ["#ffd27a", "#fff2b8", "#e3b23c"],
    fx: [
      { motion: "slam", svg: G.BANG("Gong!", "#ffd27a", "#3a2205", 18), w: 54, x: -14, y: -30, c: "#ffd27a" },
      { motion: "ring", svg: G.RING("#e3b23c", 3), w: 92, i: 1, c: "#e3b23c" },
    ],
  },
};

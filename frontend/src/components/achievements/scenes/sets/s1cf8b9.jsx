import { Move, Tap } from "../geometry";
import { Ground } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Rakete mit Zündschnur - der Funke kriecht gemächlich die Schnur entlang.

export default {
  kind: "negative",
  acc: "#ff9a3c",
  field: ["#1a2030", "#0e1118"],
  Scene: () => (
    <>
      {[[26, 32], [66, 30], [74, 44], [58, 38]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="0.7" fill="#cfd8ff" opacity="0.7" />)}
      <Ground y={70} />
      <path d="M38 69 q3 -2 6 0 t6 0 t6 0 t6 0 t6 0 t6 0 t6 0" stroke="#c9a46a" strokeWidth="1" fill="none" strokeDasharray="2 1" />
      <Move kind="crawl" d={34} vars={{ "--x": "-36px" }}>
        <circle cx="79" cy="69" r="1.7" fill="#ffd27a" />
        <path d="M79 65.6 v-1.6 M82 67 l1.2 -1 M76 67 l-1.2 -1" stroke="#ffd27a" strokeWidth="0.8" strokeLinecap="round" />
      </Move>
      <Tap kind="hop" vars={{ "--y": "-12px" }}>
        <path d="M36 36 C42 42 42 55 40.4 62 H31.6 C30 55 30 42 36 36Z" fill="#e8ecf2" stroke="#8a919b" strokeWidth="0.8" />
        <circle cx="36" cy="48" r="2.6" fill="#7ad3ff" stroke="#5b616b" strokeWidth="0.7" />
        <path d="M32.4 55 L27.6 64 L32 62.2Z M39.6 55 L44.4 64 L40 62.2Z" fill="#e5484d" />
        <rect x="33.2" y="62" width="5.6" height="2.6" rx="0.6" fill="#5b616b" />
      </Tap>
      <path d="M31 70 L33 65 M41 70 L39 65" stroke="#8a919b" strokeWidth="1" />
    </>
  ),
  burst: {
    parts: [["ember", 8]],
    colors: ["#ffd27a", "#ff9a3c", "#fff2b8"],
    fx: [
      { motion: "pop", svg: G.BANG("Pfft", "#e8ecf2", "#2a2f38", 15), w: 46, x: 6, y: -30, c: "#e8ecf2" },
      { motion: "rise", svg: G.PUFF("#d5d9df", "#7b818b"), w: 40, x: -8, y: 18, i: 1, c: "#d5d9df" },
    ],
  },
};

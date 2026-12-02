import { Move, Tap } from "../geometry";
import { Monitor, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Bildschirm mit Ladebalken bei 99 % und einem Pflaster an der Ecke. Beim Antippen flattern Pflaster herab.

const PLASTER = G.glyph("0 0 34 14", `<rect x="1" y="1" width="32" height="12" rx="5.6" fill="#e8b98a" stroke="#a87444" stroke-width="1"/><rect x="12" y="2.6" width="10" height="8.8" rx="1" fill="#f3d2ae"/><circle cx="5.6" cy="7" r="0.9" fill="#a87444"/><circle cx="28.4" cy="7" r="0.9" fill="#a87444"/>`);

export default {
  kind: "negative",
  acc: "#e8b98a",
  Scene: () => (
    <>
      <rect x="18" y="70" width="66" height="12" fill="#23272e" />
      <Monitor x={27} y={30} w={46} h={30} screen="#16324a">
        <Tap kind="hide">
          <Txt x={50} y={43} size={7} fill="#cfe9ff">99 %</Txt>
        </Tap>
        <Tap kind="show" w={1}>
          <Txt x={50} y={43} size={7} fill="#ffd27a">98 %</Txt>
        </Tap>
        <rect x="32" y="47" width="36" height="4.4" rx="1.2" fill="#2a2f38" />
        <rect x="32.6" y="47.6" width="34.4" height="3.2" rx="0.8" fill="#6fdc8c" />
        <Move kind="pulse" d={6}>
          <rect x="66" y="47.6" width="1.4" height="3.2" fill="#ffffff" />
        </Move>
      </Monitor>
      <rect x="61.6" y="28.6" width="14" height="5" rx="2.4" fill="#e8b98a" stroke="#a87444" strokeWidth="0.6" transform="rotate(38 68.6 31)" />
      <rect x="66.6" y="29" width="4" height="4.2" rx="0.6" fill="#f3d2ae" transform="rotate(38 68.6 31)" />
    </>
  ),
  burst: {
    parts: [["confetti", 6]],
    colors: ["#e8b98a", "#fff6dc"],
    fx: [
      { motion: "fall", svg: PLASTER, w: 34, x: -24, c: "#e8b98a" },
      { motion: "fall", svg: PLASTER, w: 30, x: 2, i: 1, rotate: 30, c: "#e8b98a" },
      { motion: "fall", svg: PLASTER, w: 32, x: 26, i: 2, rotate: -24, c: "#e8b98a" },
    ],
  },
};

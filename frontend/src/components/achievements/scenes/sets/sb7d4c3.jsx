import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Der Countdown 3 – 2 – 1 läuft, daneben sinkt ein Download-Pfeil im Schneckentempo. Beim Antippen friert alles ein.

const HOURGLASS = G.glyph("0 0 26 34", `<rect x="2" y="1" width="22" height="3" rx="1" fill="#c9a46a"/><rect x="2" y="30" width="22" height="3" rx="1" fill="#c9a46a"/><path d="M5 4 H21 Q21 12 13 17 Q21 22 21 30 H5 Q5 22 13 17 Q5 12 5 4Z" fill="#d9f0ff" fill-opacity="0.35" stroke="#e8ecf2" stroke-width="1.2"/><path d="M8 8 H18 Q16 12 13 14 Q10 12 8 8Z M7.6 29 Q9 24 13 22 Q17 24 18.4 29Z" fill="#ffd27a"/>`);

export default {
  kind: "negative",
  acc: "#7ad3ff",
  Scene: () => (
    <>
      <rect x="22" y="27" width="58" height="16" rx="2" fill="#1b1d22" stroke="#5b616b" strokeWidth="0.8" />
      {["3", "2", "1"].map((digit, i) => (
        <Tap key={digit} kind="dim" w={i * 0.4}>
          <Move kind="chase" d={9} w={i * 3}>
            <Txt x={36 + i * 15} y={39.6} size={12} fill="#ffd27a">{digit}</Txt>
          </Move>
        </Tap>
      ))}
      <path d="M30 74 H70 V68 M30 74 V68" stroke="#7ad3ff" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <Move kind="sink" d={40} vars={{ "--y": "6px" }}>
        <path d="M47 48 H53 V58 H58 L50 66 L42 58 H47Z" fill="#7ad3ff" />
      </Move>
      <Txt x={66} y={62} size={5} fill="#cfe9ff">1 %</Txt>
    </>
  ),
  burst: {
    parts: [["dot", 5]],
    colors: ["#7ad3ff", "#ffd27a"],
    fx: [{ motion: "spin", svg: HOURGLASS, w: 26, x: 22, y: -26, i: 1, c: "#ffd27a" }],
  },
};

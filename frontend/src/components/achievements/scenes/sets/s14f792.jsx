import { Move, Tap } from "../geometry";
import { Car, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Die Startampel steht auf Grün, das Auto schläft, daneben ein Wecker. Beim Antippen rasselt er - das Auto hüpft vor Schreck.

export default {
  kind: "negative",
  acc: "#6fdc8c",
  Scene: () => (
    <>
      <rect x="18" y="70" width="66" height="12" fill="#2b2f36" />
      <path d="M50 24 V27" stroke="#5b616b" strokeWidth="2" />
      <rect x="43" y="27" width="14" height="30" rx="2.4" fill="#1b1d22" stroke="#5b616b" strokeWidth="0.8" />
      <circle cx="50" cy="32.6" r="3.2" fill="#4a1c1a" />
      <circle cx="50" cy="41.6" r="3.2" fill="#4a3a14" />
      <Move kind="pulse" d={6}>
        <circle cx="50" cy="50.6" r="3.6" fill="#6fdc8c" />
      </Move>
      <Tap kind="hop" vars={{ "--y": "-11px" }}>
        <Car x={34} y={76} s={1.3} body="#e5484d" />
      </Tap>
      <Move kind="rise" d={10} vars={{ "--y": "-10px" }}>
        <Txt x={30} y={56} size={11} fill="#cfe9ff">z</Txt>
      </Move>
      <Move kind="rise" d={10} w={4} vars={{ "--y": "-10px" }}>
        <Txt x={37} y={50} size={9} fill="#cfe9ff">z</Txt>
      </Move>
      <Tap kind="shake" origin="70px 62px">
        <g transform="translate(70 63) scale(1.4) translate(-70 -63)">
        <circle cx="66" cy="55.6" r="2.4" fill="#ffd27a" stroke="#3a2205" strokeWidth="0.6" />
        <circle cx="74" cy="55.6" r="2.4" fill="#ffd27a" stroke="#3a2205" strokeWidth="0.6" />
        <circle cx="70" cy="63" r="6.4" fill="#ffd27a" stroke="#3a2205" strokeWidth="0.8" />
        <circle cx="70" cy="63" r="4.8" fill="#fff6dc" />
        <path d="M70 63 V59.6 M70 63 L72.6 64.4" stroke="#1b1d22" strokeWidth="0.9" strokeLinecap="round" />
        <path d="M65.6 69 l-1.6 2 M74.4 69 l1.6 2" stroke="#3a2205" strokeWidth="1" />
        </g>
      </Tap>
    </>
  ),
  burst: {
    parts: [["star", 8]],
    colors: ["#ffd27a", "#ff9a3c"],
    fx: [{ motion: "wiggle", svg: G.BANG("RRRING!", "#ffd27a", "#3a2205", 15), w: 70, x: 10, y: -32, c: "#ffd27a" }],
  },
};

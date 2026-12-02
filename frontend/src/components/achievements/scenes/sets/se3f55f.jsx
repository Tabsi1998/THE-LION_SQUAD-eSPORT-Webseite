import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Bus mit Teamfahne fährt hinter der Haltestellenuhr her.

export default {
  kind: "negative",
  acc: "#ff9a3c",
  Scene: () => (
    <>
      <rect x="18" y="68" width="66" height="14" fill="#2b2f36" />
      <path d="M18 75 H84" stroke="#e8ecf2" strokeWidth="0.8" strokeDasharray="4 3" opacity="0.5" />
      <Move kind="crawl" d={30} vars={{ "--x": "18px" }}>
        <Tap kind="hop" vars={{ "--y": "-4px" }}>
          <path d="M28 46 V37 L32 36 L33 31 V46" stroke="#c9ced6" strokeWidth="0.8" fill="none" />
          <path d="M33 31 L39 33 L33 35Z" fill="#7ad3ff" />
          <rect x="18" y="46" width="32" height="20" rx="2.4" fill="#ff9a3c" />
          {[20.5, 28, 35.5].map((x) => <rect key={x} x={x} y="49" width="6" height="6" rx="0.8" fill="#cfe9ff" />)}
          <rect x="43" y="49" width="5" height="12" rx="0.8" fill="#16324a" />
          <rect x="18" y="58" width="32" height="1.4" fill="#c4701f" />
          <circle cx="25" cy="66.4" r="3" fill="#1b1d22" />
          <circle cx="42" cy="66.4" r="3" fill="#1b1d22" />
        </Tap>
      </Move>
      <path d="M72 34 V72" stroke="#c9ced6" strokeWidth="1.4" />
      <circle cx="72" cy="31" r="6.4" fill="#ffd27a" stroke="#1b1d22" strokeWidth="0.8" />
      <Txt x={72} y={34.6} size={10} fill="#1b1d22">H</Txt>
      <circle cx="72" cy="48" r="6.4" fill="#f2f4f8" stroke="#3a3f47" strokeWidth="1.2" />
      <path d="M72 48 L69.4 46" stroke="#1b1d22" strokeWidth="1.2" strokeLinecap="round" />
      <Tap kind="spin" origin="72px 48px">
        <Move kind="tick" d={25} origin="72px 48px">
          <path d="M72 48 V43" stroke="#e5484d" strokeWidth="1" strokeLinecap="round" />
        </Move>
      </Tap>
      <circle cx="72" cy="48" r="0.8" fill="#1b1d22" />
    </>
  ),
  burst: {
    parts: [["streak", 8]],
    colors: ["#ffd27a", "#ff9a3c"],
    fx: [{ motion: "pop", svg: G.BANG("Tüüt!", "#ffd27a", "#3a2205", 18), w: 54, x: -12, y: -30, c: "#ffd27a" }],
  },
};

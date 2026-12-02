import { Move, Tap } from "../geometry";
import { Car } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein durchsichtiges Geisterauto mit gestrichelter Kontur fährt seine Runde, daneben wartet eine Kamera.

const EMPTY_PHOTO = G.glyph("0 0 34 40", `<rect x="1" y="1" width="32" height="38" rx="1.5" fill="#f4f6f8" stroke="#8a919b" stroke-width="1"/><rect x="4" y="4" width="26" height="24" fill="#2b2f36"/><text x="17" y="23" text-anchor="middle" font-family="Rajdhani, sans-serif" font-weight="800" font-size="20" fill="#c9b6ff">?</text>`);

export default {
  kind: "negative",
  acc: "#c9b6ff",
  field: ["#1a1a2a", "#0c0c16"],
  Scene: () => (
    <>
      <rect x="18" y="68" width="66" height="14" fill="#30343d" />
      <path d="M18 75 H84" stroke="#8a919b" strokeWidth="1" fill="none" strokeDasharray="3 3" />
      <Tap kind="hide">
        <Move kind="crawl" d={22} vars={{ "--x": "14px" }}>
          <Car x={36} y={70} s={1.2} body="#d9c9ff" ghost />
        </Move>
      </Tap>
      <path d="M64 70 L71 47 L78 70 M71 47 V70" stroke="#8a919b" strokeWidth="1.4" fill="none" />
      <rect x="61" y="34" width="20" height="14" rx="2" fill="#3a3f47" />
      <rect x="73" y="30.8" width="5.6" height="3.6" rx="0.8" fill="#c9ced6" />
      <circle cx="68" cy="41" r="4.6" fill="#16324a" stroke="#c9ced6" strokeWidth="1.2" />
      <circle cx="66.6" cy="39.6" r="1.3" fill="#ffffff" opacity="0.8" />
    </>
  ),
  burst: {
    parts: [["wisp", 8]],
    colors: ["#c9b6ff", "#ffffff"],
    fx: [
      { motion: "glow", svg: G.RING("#ffffff", 8), w: 60, c: "#ffffff" },
      { motion: "pop", svg: EMPTY_PHOTO, w: 34, x: 22, y: -30, i: 2, c: "#c9b6ff" },
    ],
  },
};

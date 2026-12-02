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
      <path d="M14 74 Q50 58 88 74" stroke="#30343d" strokeWidth="10" fill="none" />
      <path d="M14 74 Q50 58 88 74" stroke="#8a919b" strokeWidth="0.6" fill="none" strokeDasharray="3 3" />
      <Tap kind="hide">
        <Move kind="crawl" d={22} vars={{ "--x": "30px" }}>
          <Car x={34} y={66} s={0.75} body="#c9b6ff" ghost />
        </Move>
      </Tap>
      <path d="M66 70 L72 50 L78 70 M72 50 V70" stroke="#8a919b" strokeWidth="1" fill="none" />
      <rect x="64.6" y="40" width="14.8" height="10" rx="1.4" fill="#3a3f47" />
      <rect x="74" y="37.6" width="4" height="2.6" rx="0.6" fill="#c9ced6" />
      <circle cx="70" cy="45" r="3.2" fill="#16324a" stroke="#c9ced6" strokeWidth="0.8" />
      <circle cx="69" cy="44" r="0.9" fill="#ffffff" opacity="0.8" />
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

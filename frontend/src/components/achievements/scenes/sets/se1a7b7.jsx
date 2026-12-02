import { Move, Tap } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Bettlaken-Gespenst mit Anmeldezettel, halb durchsichtig - es blendet ein und aus, nur die Augen bleiben.

export default {
  kind: "negative",
  acc: "#cfd5ff",
  field: ["#1c1a2c", "#0c0b16"],
  Scene: () => (
    <>
      <path d="M18 74 H84" stroke="#3a3650" strokeWidth="1" />
      <ellipse cx="50" cy="74" rx="12" ry="1.8" fill="#000" opacity="0.35" />
      <Tap kind="hide">
        <Move kind="ghost" d={14}>
          <path d="M37 70 V45 A13 13 0 0 1 63 45 V70 L58.6 66.4 L54.3 70 L50 66.4 L45.7 70 L41.3 66.4 Z" fill="#f2f4f8" />
          <path d="M61 52 Q66 54 66 58" stroke="#f2f4f8" strokeWidth="3" strokeLinecap="round" fill="none" />
          <g transform="rotate(10 66 60)">
            <rect x="61" y="55" width="11" height="13" rx="0.6" fill="#fff6dc" stroke="#c9b88a" strokeWidth="0.5" />
            <path d="M63 58 h7 M63 60.6 h7 M63 63.2 h4.4" stroke="#8a7a50" strokeWidth="0.6" />
            <rect x="69" y="65" width="2" height="2" fill="none" stroke="#e5484d" strokeWidth="0.5" />
          </g>
        </Move>
      </Tap>
      <Move kind="blink" d={19}>
        <ellipse cx="45.5" cy="47" rx="2" ry="2.8" fill="#1b1d22" />
        <ellipse cx="54.5" cy="47" rx="2" ry="2.8" fill="#1b1d22" />
        <circle cx="46.1" cy="46" r="0.6" fill="#fff" />
        <circle cx="55.1" cy="46" r="0.6" fill="#fff" />
      </Move>
    </>
  ),
  burst: {
    parts: [["wisp", 8]],
    colors: ["#f2f4f8", "#cfd5ff"],
    fx: [{ motion: "pop", svg: G.SAY("Huch!", { bg: "#f2f4f8" }), w: 52, x: 8, y: -32, i: 3, c: "#cfd5ff" }],
  },
};

import { Move, Tap } from "../geometry";
import { Monitor } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Über einem Bildschirm schwebt eine kleine lila Gewitterwolke. Beim Antippen trifft ein Mini-Blitz den Schraubenschlüssel.

export default {
  kind: "negative",
  acc: "#b48cff",
  field: ["#1e1a2c", "#0e0c16"],
  Scene: () => (
    <>
      <rect x="18" y="72" width="66" height="10" fill="#2b2633" />
      <Monitor x={26} y={46} w={30} h={20} screen="#241a38">
        <circle cx="37" cy="54" r="1" fill="#cfd5ff" />
        <circle cx="45" cy="54" r="1" fill="#cfd5ff" />
        <path d="M37 60 Q41 57 45 60" stroke="#cfd5ff" strokeWidth="0.9" fill="none" strokeLinecap="round" />
      </Monitor>
      <Move kind="float" d={10}>
        <path d="M30 40 Q26 40 27 35.6 Q27 31 32 32 Q33 26.6 39 27.6 Q44 25 46.6 30 Q52 29.6 52 35 Q53 40 48 40Z" fill="#5a428a" stroke="#b48cff" strokeWidth="0.9" />
        <path d="M34 42 l-1 3 M40 42 l-1 3 M46 42 l-1 3" stroke="#9fb7ff" strokeWidth="0.8" strokeLinecap="round" />
      </Move>
      <Tap kind="show">
        <path d="M48 39 L58 52 L54.6 53 L66 65 L57 55.4 L60.4 54.4 L50.4 41Z" fill="#ffd27a" stroke="#3a2205" strokeWidth="0.5" />
      </Tap>
      <Tap kind="spin" w={1} origin="70px 67px" vars={{ "--a": "540deg" }}>
        <path d="M63 72 L69.6 65.4 A4 4 0 0 1 74.4 59.6 L71.8 62.2 L72.4 64.2 L74.4 64.8 L77 62.2 A4 4 0 0 1 71.2 67 L64.6 73.6Z" fill="#c9ced6" stroke="#4a4f57" strokeWidth="0.7" strokeLinejoin="round" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["ember", 8]],
    colors: ["#ffd27a", "#b48cff"],
    fx: [{ motion: "rise", svg: G.PUFF("#8a7aa8", "#4a3a68"), w: 34, x: 18, y: 4, i: 3, c: "#8a7aa8" }],
  },
};

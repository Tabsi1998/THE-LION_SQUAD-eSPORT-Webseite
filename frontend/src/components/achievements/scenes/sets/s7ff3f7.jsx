import { Move, Tap } from "../geometry";
import { Figure } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Figur mit Rennhelm hält eine Spielkassette mit Fußball. Beim Antippen wird sie ausgeworfen und angepustet.

const DUST = G.PUFF("#d9dde3", "#8a919b");

export default {
  kind: "negative",
  acc: "#6fdc8c",
  Scene: () => (
    <>
      <rect x="18" y="74" width="66" height="8" fill="#23272e" />
      <rect x="62" y="56" width="18" height="18" rx="2" fill="#3a3f47" />
      <rect x="64.6" y="58.6" width="12.8" height="2.6" rx="1" fill="#111317" />
      <Move kind="pulse" d={6}>
        <circle cx="76" cy="70" r="1" fill="#6fdc8c" />
      </Move>
      <Move kind="float" d={9}>
        <path d="M66 52 q2 -3 4 0 t4 0" stroke="#6fdc8c" strokeWidth="0.8" fill="none" opacity="0.7" />
      </Move>
      <Figure x={40} y={74} s={1.25} shirt="#e5484d" arms="hold" hat="helmet" hatColor="#f4f6f8" />
      <path d="M36.4 59.2 h6" stroke="#7ad3ff" strokeWidth="1" opacity="0.8" />
      <Tap kind="fall" vars={{ "--x": "6px", "--y": "-20px", "--a": "-30deg" }}>
        <rect x="42" y="56" width="11" height="12" rx="1" fill="#5b616b" stroke="#1b1d22" strokeWidth="0.6" />
        <rect x="43.4" y="57.6" width="8.2" height="7" fill="#2f7a2a" />
        <circle cx="47.5" cy="61" r="2.4" fill="#f4f6f8" stroke="#1b1d22" strokeWidth="0.4" />
        <path d="M47.5 59.6 l1.2 0.9 -0.5 1.4 h-1.4 l-0.5 -1.4z" fill="#1b1d22" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 5]],
    colors: ["#d9dde3", "#6fdc8c"],
    fx: [
      { motion: "pop", svg: DUST, w: 22, x: -18, y: -24, c: "#d9dde3" },
      { motion: "pop", svg: DUST, w: 20, x: 0, y: -32, i: 2, c: "#d9dde3" },
      { motion: "pop", svg: DUST, w: 18, x: 16, y: -24, i: 4, c: "#d9dde3" },
    ],
  },
};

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
      <rect x="18" y="76" width="66" height="6" fill="#23272e" />
      <rect x="64" y="60" width="18" height="16" rx="2" fill="#3a3f47" />
      <rect x="66.4" y="62.6" width="13.2" height="3" rx="1" fill="#111317" />
      <Move kind="pulse" d={6}>
        <circle cx="78" cy="72" r="1.6" fill="#6fdc8c" />
      </Move>
      <Move kind="float" d={9}>
        <path d="M67 54 q2.4 -3.6 4.8 0 t4.8 0" stroke="#6fdc8c" strokeWidth="1.2" fill="none" opacity="0.8" />
      </Move>
      <Figure x={27} y={78} s={1.6} shirt="#e5484d" arms="hold" hat="helmet" hatColor="#f4f6f8" />
      <Tap kind="fall" vars={{ "--x": "6px", "--y": "-20px", "--a": "-30deg" }}>
        <path d="M34 42 H58 V68 H34Z" fill="#5b616b" stroke="#1b1d22" strokeWidth="1" />
        <path d="M34 42 H58 V46 H34Z" fill="#3a3f47" />
        <rect x="36.6" y="48" width="18.8" height="15" rx="1" fill="#2f7a2a" />
        <path d="M37 59 H55" stroke="#f4f6f8" strokeWidth="0.8" opacity="0.6" />
        <circle cx="46" cy="55.4" r="5.6" fill="#f4f6f8" stroke="#1b1d22" strokeWidth="0.8" />
        <path d="M46 52.2 l2.6 1.9 -1 3 h-3.2 l-1 -3z" fill="#1b1d22" />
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

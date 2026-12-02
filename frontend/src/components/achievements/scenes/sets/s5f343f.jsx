import { Move, Tap } from "../geometry";
import { Bubble, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein Headset mit durchgestrichenem Mikro, daneben eine leere Sprechblase, die auf- und zugeht.

export default {
  kind: "negative",
  acc: "#9aa1aa",
  Scene: () => (
    <>
      <path d="M28 54 A13 13 0 0 1 54 54" stroke="#3a3f47" strokeWidth="3.4" fill="none" />
      <path d="M28 54 A13 13 0 0 1 54 54" stroke="#5b616b" strokeWidth="1" fill="none" />
      <rect x="24.6" y="51" width="7" height="12" rx="2.6" fill="#4a5262" stroke="#1b1d22" strokeWidth="0.6" />
      <rect x="50.4" y="51" width="7" height="12" rx="2.6" fill="#4a5262" stroke="#1b1d22" strokeWidth="0.6" />
      <path d="M54 61 Q56 70 46 70.6" stroke="#3a3f47" strokeWidth="1.8" fill="none" strokeLinecap="round" />
      <circle cx="44.6" cy="70.6" r="2.4" fill="#5b616b" />
      <Tap kind="hide">
        <path d="M40.6 66.6 L48.6 74.6" stroke="#ff5a4e" strokeWidth="1.8" strokeLinecap="round" />
      </Tap>
      <Tap kind="show" w={1}>
        <circle cx="44.6" cy="70.6" r="1.3" fill="#6fdc8c" />
      </Tap>
      <Move kind="pulse" d={8}>
        <Bubble x={58} y={29} w={22} h={13} fill="#f4f6f8" stroke="#1b1d22" />
      </Move>
      <Tap kind="show">
        <Txt x={69} y={38} size={9} fill="#1b1d22">…</Txt>
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 5]],
    colors: ["#6fdc8c", "#e8ecf2"],
    fx: [{ motion: "pop", svg: G.SAY("Ups", { tail: "right" }), w: 40, x: 18, y: -30, i: 4, c: "#e8ecf2" }],
  },
};

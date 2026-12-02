import { Move, Tap } from "../geometry";
import { Bubble, Figure, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Eine Sprechblase voller „#@!*“ - die Zeichen turnen der Reihe nach hoch. Beim Antippen klebt ein Pflaster darüber.

const CHARS = [["#", "#ffd27a"], ["@", "#7ad3ff"], ["!", "#ff8f70"], ["*", "#c8f5a8"]];

export default {
  kind: "negative",
  acc: "#ff8f70",
  Scene: () => (
    <>
      <Bubble x={24} y={30} w={52} h={24} fill="#fff6dc" stroke="#1b1d22" />
      {CHARS.map(([char, color], i) => (
        <Move key={char} kind="hop" d={9} w={i * 1.3}>
          <Txt x={34 + i * 10.6} y={47} size={13} fill="#1b1d22" stroke={color} strokeWidth="0.6">{char}</Txt>
        </Move>
      ))}
      <Figure x={30} y={78} s={0.95} shirt="#ff8f70" face="o" />
      <Tap kind="drop">
        <g transform="rotate(-16 50 42)">
          <rect x="26" y="38" width="48" height="8.4" rx="3.4" fill="#e8b98a" stroke="#a87444" strokeWidth="0.8" />
          <rect x="44" y="38.6" width="12" height="7.2" rx="1" fill="#f3d2ae" />
          {[30, 35, 61, 66].map((x) => <circle key={x} cx={x} cy="42.2" r="0.6" fill="#a87444" />)}
        </g>
      </Tap>
    </>
  ),
  burst: {
    parts: [["dot", 6]],
    colors: ["#ffd27a", "#ff8f70", "#7ad3ff"],
    fx: [{ motion: "rise", svg: G.SAY("Pssst …", { bg: "#e8f4ff", tail: "right" }), w: 64, x: 8, y: -30, i: 2, c: "#e8f4ff" }],
  },
};

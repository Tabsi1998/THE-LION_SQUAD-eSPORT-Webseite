import { Move, Tap } from "../geometry";
import { Bubble, Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Zwei Sprechblasen jagen einander im Kreis - beim Antippen verknoten sie sich zu einem Mascherl.

const BOW = G.glyph("0 0 40 24", `<path d="M20 12 L4 3 Q0 12 4 21Z M20 12 L36 3 Q40 12 36 21Z" fill="#ff7ab8" stroke="#7a1c46" stroke-width="1.2" stroke-linejoin="round"/><circle cx="20" cy="12" r="3.8" fill="#ff9ccb" stroke="#7a1c46" stroke-width="1.2"/>`);

export default {
  kind: "negative",
  acc: "#ff7ab8",
  Scene: () => (
    <>
      <circle cx="50" cy="52" r="17" fill="none" stroke="#8a919b" strokeWidth="1" strokeDasharray="2 2" opacity="0.6" />
      <Tap kind="hide">
        <Move kind="spin" d={20} origin="50px 52px">
          <Bubble x={20} y={39} w={21} h={15} fill="#ffe1ec" stroke="#7a1c46">
            <Txt x={30.5} y={50.6} size={13} fill="#7a1c46">!</Txt>
          </Bubble>
          <Bubble x={59} y={47} w={21} h={15} fill="#d9f0ff" stroke="#12324a" tail="right">
            <Txt x={69.5} y={58.6} size={13} fill="#12324a">?</Txt>
          </Bubble>
        </Move>
      </Tap>
      <Tap kind="show">
        <path d="M50 52 L36 44 Q32 52 36 60Z M50 52 L64 44 Q68 52 64 60Z" fill="#ff7ab8" stroke="#7a1c46" strokeWidth="1" strokeLinejoin="round" />
        <circle cx="50" cy="52" r="3.4" fill="#ff9ccb" stroke="#7a1c46" strokeWidth="1" />
      </Tap>
    </>
  ),
  burst: {
    parts: [["confetti", 10]],
    colors: ["#ff7ab8", "#7ad3ff", "#ffd27a"],
    fx: [{ motion: "pop", svg: BOW, w: 48, y: -30, i: 2, c: "#ff7ab8" }],
  },
};

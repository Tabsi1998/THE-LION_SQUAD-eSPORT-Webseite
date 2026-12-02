import { Move, Tap } from "../geometry";
import { Txt } from "../plaqueParts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3, Teil B (#2741): Szene einer Blechplakette (Negativ und Fun) - eigener Baustein, geladen erst bei
// Bedarf (registry.js). Der Dateiname ist die neutrale Kennung der Stufe (scene_id); Code und Name stehen hier bewusst nicht.
// Ein WLAN-Zeichen, dessen Balken kommen und gehen, darüber eine Boss-Lebensleiste. Beim Antippen ruckelt alles in Lag-Sprüngen.

export default {
  kind: "negative",
  acc: "#ff9a3c",
  field: ["#1b1622", "#0d0b12"],
  Scene: () => (
    <>
      <Txt x={20} y={34.4} size={9.5} fill="#ff8f70" anchor="start">BOSS</Txt>
      <rect x="43" y="27" width="37" height="8" rx="1.6" fill="#2a2f38" stroke="#5b616b" strokeWidth="0.8" />
      <rect x="44.2" y="28.2" width="32" height="5.6" rx="1" fill="#e5484d" />
      <circle cx="50" cy="66" r="2.6" fill="#7ad3ff" />
      {[9, 16, 23].map((r, i) => (
        <Tap key={r} kind="dim" w={i}>
          <Move kind="chase" d={6} w={i * 1.5}>
            <path d={`M${50 - r * 0.72} ${66 - r * 0.7} A${r} ${r} 0 0 1 ${50 + r * 0.72} ${66 - r * 0.7}`} stroke="#7ad3ff" strokeWidth="2.6" fill="none" strokeLinecap="round" />
          </Move>
        </Tap>
      ))}
      
    </>
  ),
  burst: {
    shake: "lag",
    parts: [["pixel", 10]],
    colors: ["#7ad3ff", "#ff9a3c"],
    fx: [{ motion: "lag", svg: G.BANG("999 ms", "#ff9a3c", "#2a1405", 16), w: 66, y: -32, c: "#ff9a3c" }],
  },
};

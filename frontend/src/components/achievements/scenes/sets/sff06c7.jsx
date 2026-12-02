import { Move, polar } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#FFE14D", glass: ["#3d3612", "#1d1a08", "#0b0a04"],
  Scene: () => (
    <>
      <g transform="translate(100 0) scale(-1 1)">
        {range(5).map((i) => (
          <Move key={i} kind="glide" d={7} w={i * 1.4} vars={{ "--x": "50px" }}>
            <path d={`M60 ${36 + i * 7} H${78 - (i % 2) * 6}`} stroke="#FFE14D" strokeOpacity="0.6" strokeWidth="1" strokeLinecap="round" />
          </Move>
        ))}
      </g>
      <rect x="49.5" y="31.5" width="7" height="4" rx="1" fill="#FFE14D" />
      <rect x="51.5" y="34.5" width="3" height="3" fill="#c9a80a" />
      <path d="M65 38 l3 -3" stroke="#FFE14D" strokeWidth="2" strokeLinecap="round" />
      <circle cx="53" cy="55" r="17" fill="#fffbe6" stroke="#FFE14D" strokeWidth="2.4" />
      {range(12).map((i) => {
        const [x1, y1] = polar(i * 30 - 90, 13.5, 53, 55);
        const [x2, y2] = polar(i * 30 - 90, 15.4, 53, 55);
        return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#7a5a00" strokeWidth={i % 3 ? 0.6 : 1.2} />;
      })}
      <path d="M55 43 L47 56 H53 L50 67 L59 52 H53 Z" fill="#FFE14D" stroke="#7a5a00" strokeWidth="0.6" strokeLinejoin="round" />
      <Move kind="spin" d={4.17} origin="53px 55px">
        <line x1="53" y1="55" x2="53" y2="42.5" stroke="#d6303a" strokeWidth="1.3" strokeLinecap="round" />
      </Move>
      <circle cx="53" cy="55" r="1.6" fill="#1d1a08" />
      <path d="M14 80 Q50 72 88 80" fill="none" stroke="#FFE14D" strokeOpacity="0.25" strokeWidth="0.8" />
    </>
  ),
  burst: { parts: [["streak", 16]], spread: [150, 210], colors: ["#FFE14D", "#fff6b3", "#ffffff"], fx: [{ motion: "pop", svg: G.STOPWATCH, w: 30, y: -40, c: "#FFE14D" }] },
};

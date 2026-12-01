import { Move } from "../geometry";
import { Arrow, range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#7CFFB2", glass: ["#1f4a38", "#0d1f17", "#050c09"],
  Scene: () => {
    const inputs = ["up", "up", "down", "down", "left", "right", "left", "right", "B", "A"];
    return (
      <>
        <Move kind="scan" d={4}>
          <g stroke="#7CFFB2" strokeOpacity="0.09" strokeWidth="0.8">
            {range(30).map((i) => <path key={i} d={`M8 ${6 + i * 3}H92`} />)}
          </g>
        </Move>
        <ellipse cx="50" cy="50" rx="36" ry="30" fill="#7CFFB2" opacity="0.05" />
        {inputs.map((key, i) => {
          const x = 18.5 + i * 7;
          return (
            <Move key={i} kind="chase" d={12} w={i * 1.2}>
              {key === "A" || key === "B"
                ? <text x={x} y="35.2" textAnchor="middle" fontFamily="monospace" fontWeight="700" fontSize="6.4" fill="#FFE066">{key}</text>
                : <Arrow x={x} y={33} dir={key} fill="#7CFFB2" />}
            </Move>
          );
        })}
        <path d="M16 40 H84" stroke="#7CFFB2" strokeOpacity="0.25" strokeWidth="0.6" strokeDasharray="1.5 1.5" />
        {/* Steuerkreuz */}
        <path d="M29 49h8v7h7v8h-7v7h-8v-7h-7v-8h7z" fill="#2a3140" stroke="#9fb3c8" strokeWidth="0.9" strokeLinejoin="round" />
        <Arrow x={33} y={52.5} dir="up" fill="#7CFFB2" />
        <Arrow x={33} y={67.5} dir="down" fill="#7CFFB2" />
        <Arrow x={25.5} y={60} dir="left" fill="#7CFFB2" />
        <Arrow x={40.5} y={60} dir="right" fill="#7CFFB2" />
        <circle cx="33" cy="60" r="1.6" fill="#141a24" />
        {/* B und A */}
        <circle cx="60" cy="64" r="5.4" fill="#a8243a" stroke="#ff8aa0" strokeWidth="0.7" />
        <circle cx="72" cy="57" r="5.4" fill="#d8354f" stroke="#ff8aa0" strokeWidth="0.7" />
        <text x="60" y="66.2" textAnchor="middle" fontFamily="monospace" fontWeight="700" fontSize="6" fill="#fff">B</text>
        <text x="72" y="59.2" textAnchor="middle" fontFamily="monospace" fontWeight="700" fontSize="6" fill="#fff">A</text>
        <rect x="41" y="75" width="7" height="2.4" rx="1.2" fill="#3a4456" />
        <rect x="51" y="75" width="7" height="2.4" rx="1.2" fill="#3a4456" />
        {[[30, 20], [70, 20], [84, 46], [17, 48]].map(([x, y], i) => (
          <Move key={i} kind="twinkle" d={10} w={i * 2.6}><rect x={x - 0.9} y={y - 0.9} width="1.8" height="1.8" fill="#FFE066" /></Move>
        ))}
      </>
    );
  },
  burst: { parts: [["pixel", 14], ["star", 6]], colors: ["#7CFFB2", "#FFE066", "#FF6B8A"], fx: [{ motion: "rise", svg: G.PIXEL_HEART, w: 46, y: -34, c: "#FF6B8A" }] },
};

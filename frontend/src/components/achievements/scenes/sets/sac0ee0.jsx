import { Move, polar } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#8cffc8", glass: ["#1f5a4a", "#1a1030", "#0a0614"], glassAt: [0.5, 0.75, 0.9],
  Scene: ({ uid }) => (
    <>
      {range(6).map((i) => (
        <Move key={i} kind="rise" d={17.5} w={-i * 2.9} vars={{ "--y": "-30px" }}>
          <circle cx={22 + i * 11} cy="86" r={1.2 + (i % 3) * 0.5} fill="#8cffc8" opacity="0.7" />
        </Move>
      ))}
      {/* Turmuhr auf zwölf: der Minutenzeiger tickt knapp darüber */}
      <circle cx="70" cy="26" r="8" fill="#14202a" stroke="#8cffc8" strokeOpacity="0.6" strokeWidth="0.8" />
      {range(12).map((i) => {
        const [x1, y1] = polar(i * 30 - 90, 6.6, 70, 26);
        const [x2, y2] = polar(i * 30 - 90, 7.6, 70, 26);
        return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#f2fff8" strokeOpacity={i % 3 ? 0.4 : 0.9} strokeWidth="0.6" />;
      })}
      <line x1="70" y1="26" x2="70" y2="21.6" stroke="#f2fff8" strokeWidth="1.1" strokeLinecap="round" />
      <Move kind="tick" d={25} origin="70px 26px">
        <line x1="70" y1="26" x2="70" y2="19.4" stroke="#8cffc8" strokeWidth="0.7" strokeLinecap="round" />
      </Move>
      <circle cx="70" cy="26" r="0.8" fill="#f2fff8" />
      <g fill="#140a22"><path d="M14 92 V80 a6 6 0 0 1 12 0 V92Z" /><path d="M74 92 V82 a5 5 0 0 1 10 0 V92Z" /></g>
      <path d="M18 82 h4 M20 80 v5" stroke="#3a2c5a" strokeWidth="0.8" />
      <Move kind="drift" d={25} vars={{ "--x": "30px" }}>
        {[0, 1].map((i) => (
          <path key={i} transform={`translate(${22 + i * 30} ${30 + i * 6}) scale(${1 - i * 0.25})`} d="M0 0 q-3 -3 -6 0 q2 0 3 2 q-2 -1 -3 1 q3 -1 6 1 q3 -2 6 -1 q-1 -2 -3 -1 q1 -2 3 -2 q-3 -3 -6 0z" fill="#140a22" />
        ))}
      </Move>
      <circle cx="32" cy="88" r="3.2" fill="#ff8a2e" opacity="0.9" filter={`url(#${uid}-glow)`} />
      <path d="M30.5 87.5 l1 -1 1 1 1 -1 1 1" stroke="#3a1a05" strokeWidth="0.6" fill="none" />
      <Move kind="pulse" d={14}><ellipse cx="50" cy="86" rx="16" ry="3" fill="#000" opacity="0.45" /></Move>
      <path d="M36 74 V48 A 14 14 0 0 1 64 48 V74 L59.5 69.5 L55 74 L50 69.5 L45 74 L40.5 69.5 Z" fill="#8cffc8" opacity="0.35" filter={`url(#${uid}-soft)`} />
      <Move kind="float" d={14}>
        <path d="M36 74 V48 A 14 14 0 0 1 64 48 V74 L59.5 69.5 L55 74 L50 69.5 L45 74 L40.5 69.5 Z" fill="#f2fff8" />
        <Move kind="blink" d={19}>
          <ellipse cx="45" cy="50" rx="2.4" ry="3.4" fill="#1b0d2e" />
          <ellipse cx="55" cy="50" rx="2.4" ry="3.4" fill="#1b0d2e" />
        </Move>
        <ellipse cx="50" cy="60" rx="3" ry="3.8" fill="#1b0d2e" />
        <circle cx="40" cy="55" r="2" fill="#ff9ec8" opacity="0.5" />
        <circle cx="60" cy="55" r="2" fill="#ff9ec8" opacity="0.5" />
      </Move>
      <Move kind="spin" d={37} origin="50px 56px">
        {[0, 120, 240].map((a) => <circle key={a} cx={polar(a, 26, 50, 56)[0]} cy={polar(a, 26, 50, 56)[1]} r="1.6" fill="#8cffc8" />)}
      </Move>
    </>
  ),
  burst: {
    parts: [["wisp", 14], ["dot", 6]], colors: ["#8cffc8", "#f2fff8", "#c29cff"],
    fx: [{ motion: "boo", svg: G.GHOST, w: 46, y: -46, c: "#8cffc8" }, ...range(3).map((i) => ({ motion: "ring", svg: G.RING("#8cffc8"), w: 70, i: i * 2, c: "#8cffc8" }))],
  },
};

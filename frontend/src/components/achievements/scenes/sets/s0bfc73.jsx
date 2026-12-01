import { Glint, Move } from "../geometry";
import { range } from "../parts";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#ffd27a", glass: ["#3b2a6e", "#171034", "#08061a"], glassAt: [0.7, 0.25, 0.9],
  Scene: ({ uid }) => (
    <>
      {range(16).map((i) => <Glint key={i} x={16 + ((i * 41) % 68)} y={14 + ((i * 23) % 40)} r={i % 3 ? 0.7 : 1.1} w={((i * 0.41) % 2.6) / 0.24} d={(2 + (i % 4) * 0.6) / 0.24} />)}
      <Move kind="shoot" d={21}><path d="M20 20 L34 26" stroke={`url(#${uid}-shoot)`} strokeWidth="1.3" strokeLinecap="round" /></Move>
      <path d="M66 18 A 12 12 0 1 0 74 38 A 10 10 0 1 1 66 18Z" fill="#ffe8a8" filter={`url(#${uid}-glow)`} />
      <Move kind="glow" d={16}>
        <path d="M66 18 A 12 12 0 1 0 74 38 A 10 10 0 1 1 66 18Z" fill="#fff6d6" />
      </Move>
      <circle cx="61" cy="30" r="1.4" fill="#e3c47a" />
      <circle cx="64" cy="35" r="0.9" fill="#e3c47a" />
      <Move kind="drift" d={37}>
        <ellipse cx="30" cy="34" rx="9" ry="3" fill="#2a2150" opacity="0.85" />
        <ellipse cx="36" cy="32" rx="6" ry="3" fill="#2a2150" opacity="0.85" />
      </Move>
      <path d="M10 92 Q 26 70 40 78 Q 50 64 62 76 Q 76 68 92 90 V100 H10Z" fill="#0a0716" />
      <path d="M20 76 Q 45 70 84 74" stroke="#2a1a10" strokeWidth="2.4" strokeLinecap="round" fill="none" />
      <path d="M70 73 l5 -4 M30 74 l-3 -4" stroke="#2a1a10" strokeWidth="1.4" strokeLinecap="round" />
      <g transform="translate(50 64)">
        <ellipse cx="0" cy="6" rx="13" ry="14" fill="#1c1430" />
        <path d="M-12 -4 L-8 -11 L-4 -5 M12 -4 L8 -11 L4 -5" fill="#1c1430" stroke="#1c1430" strokeWidth="2" />
        <Move kind="blink" d={19}>
          <circle cx="-5" cy="0" r="4.2" fill="#ffd27a" />
          <circle cx="5" cy="0" r="4.2" fill="#ffd27a" />
          <circle cx="-5" cy="0" r="1.6" fill="#120c22" />
          <circle cx="5" cy="0" r="1.6" fill="#120c22" />
        </Move>
        <path d="M-1.6 4 L0 6.4 L1.6 4Z" fill="#e3b23c" />
        <path d="M-4 10 l1.4 1.6 1.4 -1.6 M1.2 10 l1.4 1.6 1.4 -1.6 M-1.5 14 l1.5 1.6 1.5 -1.6" stroke="#3a2c5a" strokeWidth="0.7" fill="none" />
        <path d="M-6 19 h3 M3 19 h3" stroke="#e3b23c" strokeWidth="1.2" strokeLinecap="round" />
      </g>
    </>
  ),
  burst: { parts: [["star", 10], ["feather", 8]], colors: ["#ffd27a", "#fff2b8", "#ffffff"], fx: [{ motion: "blink", svg: G.EYES, w: 70, y: -70, c: "#ffd27a" }] },
};

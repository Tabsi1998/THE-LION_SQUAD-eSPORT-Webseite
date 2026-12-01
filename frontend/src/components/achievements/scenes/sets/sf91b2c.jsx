import { Glint, Move } from "../geometry";
import * as G from "../glyphs";

// Erfolge neu, Stufe 3 (#2741): Szene eines geheimen Erfolgs - eigener Baustein, geladen erst bei Bedarf (registry.js).
// Der Dateiname ist die neutrale Kennung der Gruppe (scene_id); Code und Name stehen hier bewusst nicht.

export default {
  kind: "secret",
  acc: "#FFC46B", glass: ["#262b52", "#11142c", "#070815"],
  Scene: ({ uid }) => (
    <>
      <rect x="56" y="17" width="23" height="21" rx="1" fill="#0b0f2a" stroke="#3a3f6a" strokeWidth="1" />
      <path d="M67.5 17 V38 M56 27.5 H79" stroke="#3a3f6a" strokeWidth="0.9" />
      <path d="M73 20 A 4.5 4.5 0 1 0 76 26.5 A 3.6 3.6 0 1 1 73 20Z" fill="#ffe8a8" />
      <Glint x={60} y={21} r={1.3} fill="#ffffff" />
      <Glint x={63} y={33} r={1.1} w={4} fill="#ffffff" />
      <ellipse cx="48" cy="50" rx="22" ry="16" fill="#5ab8ff" opacity="0.14" filter={`url(#${uid}-soft)`} />
      <rect x="34" y="39" width="28" height="19" rx="1.6" fill="#0d2a44" stroke="#5aa9d6" strokeWidth="0.9" />
      <rect x="36" y="41" width="24" height="15" fill="#1d5f8a" opacity="0.75" />
      {[[38, 44, 12], [38, 47, 16], [41, 50, 9], [38, 53, 13]].map(([x, y, w], i) => <rect key={i} x={x} y={y - 0.6} width={w} height="1.2" rx="0.6" fill={i % 2 ? "#ffc46b" : "#bfe6ff"} opacity="0.85" />)}
      <Move kind="pulse" d={4}><rect x="52" y="52.4" width="1.6" height="1.6" fill="#ffffff" /></Move>
      <rect x="46" y="58" width="4" height="5" fill="#2a3245" />
      <rect x="41" y="62.6" width="14" height="1.6" rx="0.8" fill="#2a3245" />
      <rect x="12" y="66" width="76" height="3" fill="#4a3420" />
      <path d="M14 69 H86 V92 H14Z" fill="#2a1d12" />
      <rect x="58" y="64" width="20" height="2" rx="1" fill="#2a3245" />
      <path d="M20 56 H29 V64 Q29 66 27 66 H22 Q20 66 20 64Z" fill="#e8e2d6" />
      <path d="M29 58 Q33 58 33 61 Q33 64 29 64" fill="none" stroke="#e8e2d6" strokeWidth="1.2" />
      <ellipse cx="24.5" cy="56.4" rx="4.5" ry="1" fill="#5a3415" />
      {[0, 1, 2].map((i) => (
        <Move key={i} kind="rise" d={12} w={i * 4} vars={{ "--y": "-14px" }}>
          <path d={`M${22 + i * 2.2} 54 q-2 -3 0 -6 q2 -3 0 -6`} stroke="#ffffff" strokeOpacity="0.55" strokeWidth="0.8" fill="none" strokeLinecap="round" />
        </Move>
      ))}
      <g transform="rotate(-6 73 50)">
        <rect x="66" y="44" width="14" height="13" fill="#ffe58a" />
        <path d="M69 47 V54 M71.2 47 V54 M73.4 47 V54 M75.6 47 V54 M68 53 L77 47.6" stroke="#5a3d05" strokeWidth="0.7" strokeLinecap="round" />
      </g>
    </>
  ),
  burst: { parts: [["bean", 5], ["dot", 6]], colors: ["#6b3f1d", "#8a5530", "#FFC46B"], fx: [{ motion: "glow", svg: G.LAMP_CONE, w: 90, y: -24, c: "#FFC46B" }] },
};

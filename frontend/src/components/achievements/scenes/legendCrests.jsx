import { Move, polar, star5 } from "./geometry";
import * as G from "./glyphs";

// Erfolge neu, Stufe 3 (#2741): die Wappen der legendären Erfolge - freigegeben von Fabian am 01.12.2026
// (stufe3-vorschlaege.md, Abschnitt 2). Gemeinsam sind Rahmen, Kranz und Flammen (SceneArt.jsx, LegendMedal); je Erfolg
// eigen sind Edelstein (`gem`, acht Facetten), Wappen (`Emblem`), Flammenfarbe (`flames`, außen nach innen), Kranzart
// (`wreath`), Band-Zeichen (`Mark`) und die Farbe des Bandes. Kein Schriftzug „Legendär“, keine Strahlen - der Lichtschein
// (`ray`) ersetzt sie. Ehrenlöwe, Gründungsmitglied und Jahressieger kommen aus der abgenommenen Demo.
// Das Wappen bekommt `uid` (Verläufe: `-gold` für Blattgold, `-em` für das Metall des Wappens) und `year` (nur Silvester).

const range = (n) => Array.from({ length: n }, (_, i) => i);
const gold = (uid) => ({ fill: `url(#${uid}-gold)`, stroke: "#5a3d05", strokeWidth: 0.8, strokeLinejoin: "round" });
const metal = (uid, stroke = "#5a3d05") => ({ fill: `url(#${uid}-em)`, stroke, strokeWidth: 0.8, strokeLinejoin: "round" });

const GOLD_METAL = ["#fff2b8", "#e3b23c", "#7a560a"];
const GOLD_WHITE = ["#ffffff", "#fff0b0", "#c99a2a"];
const SILVER = ["#ffffff", "#c9d3e0", "#6b7684"];
const IRON = ["#e5e7eb", "#8d949e", "#3a3f47"];

function Stars3() {
  return [40, 50, 60].map((x, i) => (
    <Move key={x} kind="pulse" d={10} w={i * 1.7}>
      <path d={`M${x} 77.6l1.1 2.3 2.4.3-1.8 1.6.5 2.4-2.2-1.2-2.2 1.2.5-2.4-1.8-1.6 2.4-.3z`} fill="#ffe8a8" />
    </Move>
  ));
}

function MarkText({ children, size = 6.2 }) {
  return <text x="50" y="83.4" textAnchor="middle" fontFamily="Rajdhani, 'Bahnschrift Condensed', sans-serif" fontWeight="700" fontSize={size} letterSpacing="1.2" fill="#fff2b8">{children}</text>;
}

export const LEGEND_CRESTS = {
  ehrenloewe: {
    art: "honor-lion", flames: ["#b3150c", "#ff5a2e", "#ffd27a"], ray: "#ffd27a", wreath: "laurel", wreathColor: "gold", ribbon: "#c8231b", plate: "#5a0805", base: "#3a0503", metal: GOLD_METAL,
    gem: ["#ff5a4e", "#c41a10", "#8a0d07", "#e0362c", "#5e0805", "#b3150c", "#ff3b2e", "#7a0b06"], prism: ["#ffd27a", "#ff9b3c", "#ff5fb8", "#ffd27a", "#ff9b3c", "#ffe8a8", "#ff7a3c", "#ffb199"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        <path d="M33 61 L30 39 L40 47 L50 33 L60 47 L70 39 L67 61 Z" {...gold(uid)} />
        <rect x="32" y="61" width="36" height="5" rx="1" {...gold(uid)} />
        <circle cx="50" cy="52" r="3" fill="#ff3b2e" stroke="#fff2b8" strokeWidth="0.8" />
        <circle cx="40.5" cy="55" r="2" fill="#4fd1ff" stroke="#fff2b8" strokeWidth="0.6" />
        <circle cx="59.5" cy="55" r="2" fill="#4fd1ff" stroke="#fff2b8" strokeWidth="0.6" />
        <Move kind="gem" d={10}><circle cx="50" cy="52" r="3" fill="#ffffff" /></Move>
        <circle cx="30" cy="39" r="1.6" fill="#fff2b8" /><circle cx="50" cy="33" r="1.8" fill="#fff2b8" /><circle cx="70" cy="39" r="1.6" fill="#fff2b8" />
      </g>
    ),
    Mark: Stars3,
    burst: { parts: [["ember", 22], ["dot", 8]], colors: ["#ffd27a", "#ff5a2e", "#fff2b8"], fx: [{ motion: "ring", svg: G.FLAMERING, w: 150, c: "#ff5a2e" }] },
  },

  hall_of_fame: {
    art: "hall-of-fame", flames: ["#1e3a8a", "#9fb3d9", "#ffffff"], ray: "#d6e4ff", wreath: "stars", wreathColor: "#e8eef8", ribbon: "#1e3a8a", plate: "#0a1a4d", base: "#071233", metal: SILVER,
    gem: ["#4f7bff", "#1e40af", "#0f2366", "#3b63e0", "#0a1a4d", "#2a4fc9", "#7aa0ff", "#132c80"], prism: ["#ffffff", "#d6e4ff", "#a8c4ff", "#ffffff", "#c7d7ff", "#e8eef8", "#a8c4ff", "#ffffff"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        <path d="M32 42 L50 31 L68 42 Z" {...metal(uid, "#2a3550")} />
        <polygon points={star5(50, 38.6, 3)} fill="#fff6cc" />
        <rect x="32" y="42" width="36" height="3" {...metal(uid, "#2a3550")} />
        {[36, 44, 52, 60].map((x) => <rect key={x} x={x} y="45.5" width="4" height="15" {...metal(uid, "#2a3550")} />)}
        <rect x="31" y="61" width="38" height="2.6" {...metal(uid, "#2a3550")} />
        <rect x="29" y="63.6" width="42" height="2.6" {...metal(uid, "#2a3550")} />
      </g>
    ),
    Mark: () => <Move kind="pulse" d={10}><polygon points={star5(50, 81.6, 3.6)} fill="#ffffff" /></Move>,
    burst: { parts: [["star", 18]], colors: ["#ffffff", "#d6e4ff", "#7aa0ff"], fx: [{ motion: "pop", svg: G.CONSTELLATION, w: 90, y: -64, c: "#d6e4ff" }] },
  },

  iron_lion: {
    art: "iron-lion", flames: ["#7a1206", "#ff7a1a", "#fff3d6"], ray: "#ffb070", wreath: "oak", wreathColor: "#8d949e", ribbon: "#3a3f47", plate: "#1f2329", base: "#14171b", metal: IRON,
    gem: ["#6b7280", "#374151", "#1f2937", "#4b5563", "#111827", "#3f4652", "#9ca3af", "#2b3038"], prism: ["#ff9b3c", "#ffd27a", "#ff7a1a", "#ffd27a", "#ff9b3c", "#fff3d6", "#ff7a1a", "#ffb070"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        <path d="M34 34 H66 V50 Q66 62 50 69 Q34 62 34 50 Z" {...metal(uid, "#1f2329")} />
        {[[37, 37], [63, 37], [37, 52], [63, 52], [50, 65]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="1.1" fill="#eef1f4" stroke="#3a3f47" strokeWidth="0.4" />)}
        <g transform="translate(50 49)">
          <polygon points={range(20).map((i) => polar(i * 18, i % 2 ? 7.4 : 9.4, 0, 0).join(",")).join(" ")} fill="#c4721e" stroke="#5a3d05" strokeWidth="0.5" />
          <circle r="6" fill="#f2b25a" />
          <circle cx="-2.2" cy="-1" r="0.8" fill="#2a1606" /><circle cx="2.2" cy="-1" r="0.8" fill="#2a1606" />
          <path d="M-1.4 1.4 L1.4 1.4 L0 2.9Z" fill="#6b2f12" />
        </g>
      </g>
    ),
    Mark: () => range(12).map((i) => {
      const [x, y] = polar(200 + i * (140 / 11), 9, 50, 89);
      return <Move key={i} kind="chase" d={14} w={i * 1.17}><circle cx={x} cy={y} r="0.9" fill="#ffd2a8" /></Move>;
    }),
    burst: { parts: [["ember", 24], ["chip", 8]], spread: [200, 340], colors: ["#ffb070", "#ff7a1a", "#fff3d6"], fx: [{ motion: "slam", svg: G.HAMMER, w: 40, y: -52, c: "#ffb070" }] },
  },

  sponsor_friend: {
    art: "sponsor", flames: ["#b8860b", "#e3c04a", "#c8f08a"], ray: "#f5e6a0", wreath: "laurel", wreathColor: "#8fbf5a", ribbon: "#2e7d32", plate: "#4a3a05", base: "#2a2003", metal: GOLD_METAL,
    gem: ["#ffd84d", "#e0a800", "#9a6b00", "#ffc61a", "#6b4a00", "#c99400", "#fff08a", "#8a6000"], prism: ["#c8f08a", "#fff08a", "#ffd27a", "#c8f08a", "#fff08a", "#ffffff", "#ffd27a", "#c8f08a"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        <path d="M28 46 L39 42 L47 46 L44 50 L37 52 Z" {...gold(uid)} />
        <path d="M72 46 L61 42 L53 46 L56 50 L63 52 Z" fill="#f5d27a" stroke="#5a3d05" strokeWidth="0.8" strokeLinejoin="round" />
        <path d="M38 52 Q44 60 50 58 Q56 60 62 52 L56 47 Q50 44 44 47 Z" {...gold(uid)} />
        <path d="M44 51 l3 3 M47 50 l3 3 M50 50 l3 3" stroke="#5a3d05" strokeWidth="0.6" strokeLinecap="round" />
        <path d="M26 44 L30 54 M74 44 L70 54" stroke="#2e7d32" strokeWidth="2.4" strokeLinecap="round" />
      </g>
    ),
    Mark: () => (
      <g fill="none" strokeWidth="1"><circle cx="47.6" cy="81.8" r="2.6" stroke="#fff2b8" /><circle cx="52.4" cy="81.8" r="2.6" stroke="#c8f08a" /></g>
    ),
    burst: { parts: [["heart", 12], ["dot", 8]], colors: ["#ff6b8a", "#ffd27a", "#c8f08a"], fx: [{ motion: "slam", svg: G.HANDS, w: 60, y: -44, c: "#ffd27a" }] },
  },

  streamer_verified: {
    art: "verified-stream", flames: ["#5b21b6", "#d946ef", "#ffffff"], ray: "#e9d5ff", wreath: "laurel", wreathColor: "#d1d5db", ribbon: "#6d28d9", plate: "#2e1065", base: "#1c0a40", metal: SILVER,
    gem: ["#a970ff", "#7c3aed", "#4c1d95", "#9146ff", "#2e1065", "#6d28d9", "#c4a3ff", "#3b0f80"], prism: ["#ff7ab8", "#e9d5ff", "#ffffff", "#ff7ab8", "#e9d5ff", "#ffffff", "#ffb3d9", "#e9d5ff"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        <path d="M50 36 L42 66 M50 36 L58 66 M44.6 56 H55.4 M46.4 48 H53.6" stroke={`url(#${uid}-em)`} strokeWidth="2" strokeLinecap="round" fill="none" />
        <circle cx="50" cy="35" r="2.6" fill="#ff3b5c" />
        {[0, 1].map((k) => (
          <Move key={k} kind="chase" d={8} w={k * 1.6}>
            <path d={`M${43 - k * 4} ${30 - k * 2} Q${41 - k * 4} 35 ${43 - k * 4} ${40 + k * 2} M${57 + k * 4} ${30 - k * 2} Q${59 + k * 4} 35 ${57 + k * 4} ${40 + k * 2}`} stroke="#e9d5ff" strokeWidth="1.2" fill="none" strokeLinecap="round" />
          </Move>
        ))}
        <circle cx="61" cy="59" r="6" fill="#9146ff" stroke="#ffffff" strokeWidth="1" />
        <path d="M58 59 L60.4 61.4 L64.4 56.6" stroke="#ffffff" strokeWidth="1.5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    ),
    Mark: () => <Move kind="pulse" d={5}><circle cx="50" cy="81.8" r="2.4" fill="#ff3b5c" /></Move>,
    burst: { parts: [["heart", 14]], colors: ["#ff3b5c", "#ff7ab8", "#e9d5ff"], fx: range(3).map((i) => ({ motion: "ring", svg: G.LIVE_WAVE, w: 70, i: i * 2, c: "#ff3b5c" })) },
  },

  founding_member: {
    art: "founding-flag", flames: ["#0b6b40", "#3fd68a", "#e8ffb0"], ray: "#b8ffd9", wreath: "oak", wreathColor: "#5fbf6a", ribbon: "#0b6b40", plate: "#063a22", base: "#032415", metal: ["#f4ffb8", "#b8c84a", "#4a6a18"],
    gem: ["#5ff0a8", "#1fa86a", "#0b6b40", "#3fd68a", "#064a2c", "#169a5c", "#7affc0", "#0a5a36"], prism: ["#fff2b8", "#b8ffd9", "#ffe08a", "#d4ffb8", "#fff2b8", "#b8ffd9", "#ffe08a", "#d4ffb8"],
    Emblem: ({ uid }) => (
      <>
        <g filter={`url(#${uid}-glow)`}>
          <path d="M46 67 Q48 58 47 50 L53 50 Q52 58 54 67Z" {...gold(uid)} />
          <circle cx="50" cy="40" r="11" {...metal(uid, "#1f4a2a")} />
          <circle cx="39" cy="46" r="7.5" {...metal(uid, "#1f4a2a")} />
          <circle cx="61" cy="46" r="7.5" {...metal(uid, "#1f4a2a")} />
          <circle cx="50" cy="31" r="7" {...metal(uid, "#1f4a2a")} />
          <path d="M41 67 H59" stroke="#ffe8a8" strokeWidth="1.4" strokeLinecap="round" />
        </g>
        {range(3).map((i) => <Move key={i} kind="leaf" d={16} w={i * 5.4}><ellipse cx={44 + i * 6} cy="44" rx="1.8" ry="0.9" fill="#ffe08a" /></Move>)}
      </>
    ),
    Mark: () => (
      <>
        <Move kind="pulse" d={10}>
          <ellipse cx="50" cy="81.8" rx="2.4" ry="2.8" fill="#c98a3a" />
          <path d="M47.4 80.4 Q50 77.6 52.6 80.4Z" fill="#7a4a12" />
          <path d="M50 77.8v-1.6" stroke="#7a4a12" strokeWidth="0.7" />
        </Move>
        <path d="M36 82h7M57 82h7" stroke="#b8ffd9" strokeWidth="0.9" strokeLinecap="round" opacity="0.8" />
      </>
    ),
    burst: { parts: [["leaf", 16], ["dot", 6]], colors: ["#7fd88a", "#e8d36a", "#b8ffd9"], fx: [{ motion: "ring", svg: G.SPROUT, w: 130, c: "#b8ffd9" }] },
  },

  pioneer: {
    art: "pioneer", flames: ["#14532d", "#22c55e", "#facc15"], ray: "#d9f99d", wreath: "oak", wreathColor: "#3f8f4a", ribbon: "#166534", plate: "#052e1c", base: "#031a10", metal: GOLD_METAL,
    gem: ["#34d399", "#047857", "#064e3b", "#10b981", "#022c22", "#059669", "#6ee7b7", "#065f46"], prism: ["#facc15", "#d9f99d", "#fff2b8", "#facc15", "#d9f99d", "#ffffff", "#fff2b8", "#d9f99d"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        <path d="M30 66 L44 44 L50 52 L56 40 L70 66 Z" {...gold(uid)} />
        <path d="M52 47 L56 40 L60 47 L57 46 L55 48 Z" fill="#ffffff" />
        <path d="M56 40 V26" stroke="#5a3d05" strokeWidth="1.2" />
        <Move kind="sway" d={8} vars={{ "--a": "5deg" }} origin="56px 27px">
          <path d="M56.6 26.6 H67 L64 30 L67 33.4 H56.6 Z" fill="#22c55e" stroke="#14532d" strokeWidth="0.5" />
        </Move>
      </g>
    ),
    Mark: () => <g><path d="M48.4 78 V85.6" stroke="#fff2b8" strokeWidth="0.8" /><path d="M48.8 78.4 H53.8 L52.4 80 L53.8 81.6 H48.8Z" fill="#22c55e" /></g>,
    burst: { parts: [["chip", 14], ["dot", 6]], spread: [190, 350], colors: ["#8a5a2b", "#c9944f", "#facc15"], fx: [{ motion: "slam", svg: G.PENNANT, w: 30, y: -46, c: "#22c55e" }, { motion: "spin", svg: G.COMPASS, w: 30, x: 40, y: -20, i: 3, c: "#facc15" }] },
  },

  beta_tester: {
    art: "beta", flames: ["#4d7c0f", "#bef264", "#ffffff"], ray: "#ecfccb", wreath: "oak", wreathColor: "#84cc16", ribbon: "#3f6212", plate: "#1a2e05", base: "#101d03", metal: GOLD_METAL,
    gem: ["#d9f99d", "#84cc16", "#3f6212", "#a3e635", "#365314", "#65a30d", "#ecfccb", "#4d7c0f"], prism: ["#ffffff", "#ecfccb", "#fff2b8", "#ffffff", "#ecfccb", "#fff2b8", "#ffffff", "#d9f99d"],
    Emblem: ({ uid }) => (
      <>
        <g filter={`url(#${uid}-glow)`}>
          <path d="M45 32 H55 M46.5 32 V44 L36 62 Q34 67 39 67 H61 Q66 67 64 62 L53.5 44 V32" {...gold(uid)} />
          <path d="M39.6 57 H60.4 L63 62 Q64.6 65 61 65 H39 Q35.4 65 37 62 Z" fill="#bef264" opacity="0.9" />
        </g>
        {[[45, 60, 1.6], [51, 58, 1.2], [55, 61, 1.4], [48, 55, 1]].map(([x, y, r], i) => (
          <Move key={i} kind="rise" d={10} w={i * 2.5} vars={{ "--y": "-12px" }}><circle cx={x} cy={y} r={r} fill="none" stroke="#ffffff" strokeWidth="0.6" /></Move>
        ))}
      </>
    ),
    Mark: () => <MarkText size={7}>β</MarkText>,
    burst: {
      parts: [["bubble", 14]], colors: ["#bef264", "#ecfccb", "#ffffff"],
      fx: [[-30, -40], [10, -60], [34, -34], [-6, -76]].map(([x, y], i) => ({ motion: "pop", svg: G.FLASK_POP("#bef264"), w: 18, x, y, i: i * 2, c: "#bef264" })),
    },
  },

  lan_founder: {
    art: "lan-founder", flames: ["#0f766e", "#2dd4bf", "#a7f3d0"], ray: "#ccfbf1", wreath: "oak", wreathColor: "#2a9d8f", ribbon: "#0f766e", plate: "#042f2e", base: "#021c1b", metal: GOLD_METAL,
    gem: ["#5eead4", "#14b8a6", "#0f5f59", "#2dd4bf", "#134e4a", "#0d9488", "#99f6e4", "#115e59"], prism: ["#a7f3d0", "#ccfbf1", "#ffffff", "#a7f3d0", "#ccfbf1", "#ffffff", "#a7f3d0", "#ccfbf1"],
    Emblem: ({ uid }) => (
      <>
        <g filter={`url(#${uid}-glow)`}>
          <rect x="40" y="31" width="20" height="36" rx="2" {...gold(uid)} />
          {[36, 44, 52, 60].map((y) => <rect key={y} x="43" y={y} width="14" height="5" rx="1" fill="#0f2f2c" />)}
        </g>
        {[36, 44, 52, 60].map((y, i) => (
          <Move key={y} kind="chase" d={8} w={i * 2}><circle cx="54.5" cy={y + 2.5} r="1" fill="#2dd4bf" /></Move>
        ))}
        <path d="M50 67 V71 H38 M50 71 H62" stroke="#a7f3d0" strokeWidth="0.9" fill="none" />
      </>
    ),
    Mark: () => <g><rect x="47" y="79" width="6" height="5.4" rx="0.6" fill="#fff2b8" /><path d="M48.2 79 V80.6 M49.4 79 V80.6 M50.6 79 V80.6 M51.8 79 V80.6" stroke="#0f766e" strokeWidth="0.5" /><rect x="49" y="84.4" width="2" height="1.6" fill="#fff2b8" /></g>,
    burst: {
      parts: [["dot", 10]], colors: ["#2dd4bf", "#a7f3d0", "#ffffff"],
      fx: range(8).map((i) => ({ motion: "pop", svg: G.PACKET, w: 12, x: Math.round(Math.cos((i * 45 - 90) * Math.PI / 180) * 70), y: Math.round(Math.sin((i * 45 - 90) * Math.PI / 180) * 70), i, c: "#2dd4bf" })),
    },
  },

  season_mvp: {
    // Wie der Jahressieger (Demo), aber Imperial-Topas und ein blaues Band - die beiden sollen sich nicht verwechseln lassen.
    art: "mvp", flames: ["#c98a12", "#ffd27a", "#ffffff"], ray: "#fff6cc", wreath: "palm", wreathColor: "gold", ribbon: "#1e3a8a", plate: "#4a2a04", base: "#2a1602", metal: GOLD_WHITE,
    gem: ["#ffcf70", "#e8902a", "#9a5206", "#ffb347", "#6a3a04", "#c9741a", "#ffe2a8", "#84480a"], prism: ["#ffffff", "#ffe8a8", "#ff9b3c", "#fff2b8", "#ffffff", "#ffe8a8", "#ffd27a", "#fff2b8"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        <polygon points={star5(50, 42, 12)} {...metal(uid, "#6a4a08")} />
        <polygon points={star5(50, 42, 5)} fill="#ffffff" />
        <rect x="44" y="56" width="12" height="11" {...metal(uid, "#6a4a08")} />
        <rect x="33" y="60" width="11" height="7" {...metal(uid, "#6a4a08")} />
        <rect x="56" y="62" width="11" height="5" {...metal(uid, "#6a4a08")} />
        <text x="50" y="64.4" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="6" fill="#6a4a08">1</text>
      </g>
    ),
    Mark: () => <MarkText size={5.6}>MVP</MarkText>,
    burst: { parts: [["star", 18], ["dot", 6]], colors: ["#fff6cc", "#ffd27a", "#ffffff"], fx: [{ motion: "sweep", svg: G.SPOTLIGHT, w: 60, y: -60, c: "#fff6cc" }] },
  },

  grand_slam: {
    art: "grand-slam", flames: ["#b45309", "#fbbf24", "#ffffff"], ray: "#ffe7b0", wreath: "palm", wreathColor: "gold", ribbon: "#92400e", plate: "#451a03", base: "#2a1002", metal: GOLD_METAL,
    gem: ["#fbbf24", "#d97706", "#92400e", "#f59e0b", "#78350f", "#b45309", "#fde68a", "#7c2d12"], prism: ["#ffffff", "#fde68a", "#ffd27a", "#ffffff", "#fde68a", "#fff2b8", "#ffd27a", "#ffffff"],
    Emblem: ({ uid }) => (
      <g filter={`url(#${uid}-glow)`}>
        {[[38, 48, 0.78], [50, 40, 1], [62, 48, 0.78]].map(([x, y, s], i) => (
          <g key={i} transform={`translate(${x} ${y}) scale(${s})`}>
            <path d="M-7 -8 H7 V-1 A7 7 0 0 1 -7 -1 Z" {...gold(uid)} />
            <path d="M-7 -6 H-10 A3 3 0 0 0 -7 0 M7 -6 H10 A3 3 0 0 1 7 0" fill="none" stroke="#fff0b0" strokeWidth="1.2" />
            <rect x="-2" y="6" width="4" height="4" {...gold(uid)} />
            <rect x="-6" y="10" width="12" height="3.4" rx="0.8" {...gold(uid)} />
          </g>
        ))}
        <path d="M30 66 H70" stroke="#ffe7b0" strokeWidth="1.2" strokeLinecap="round" />
      </g>
    ),
    Mark: () => [45, 50, 55].map((x, i) => <Move key={x} kind="pulse" d={9} w={i * 1.5}><polygon points={`${x},79 ${x + 1.8},81.8 ${x},84.6 ${x - 1.8},81.8`} fill="#fff2b8" /></Move>),
    burst: {
      parts: [["star", 10], ["confetti", 8]], colors: ["#fbbf24", "#fde68a", "#ffffff"],
      fx: [-44, 0, 44].flatMap((x, i) => [{ motion: "pop", svg: G.CUP("#fbbf24"), w: 26, x, y: -54, i: i * 3, c: "#fbbf24" }, { motion: "ring", svg: G.RING("#fde68a", 1.4), w: 40, x, y: -54, i: i * 3, c: "#fde68a" }]),
    },
  },

  completionist: {
    art: "hundred", flames: ["#e0f2fe", "#22d3ee", "#a78bfa"], ray: "#e0f7ff", wreath: "ears", wreathColor: "gold", ribbon: "#4338ca", plate: "#1e1b4b", base: "#120f33", metal: SILVER,
    gem: ["#f0f9ff", "#a5f3fc", "#c4b5fd", "#fbcfe8", "#bae6fd", "#ddd6fe", "#ffffff", "#99f6e4"], prism: ["#ff8bf0", "#6be3ff", "#ffd36b", "#8cff9b", "#8f8bff", "#ff8bf0", "#6be3ff", "#ffd36b"],
    Emblem: ({ uid }) => (
      <>
        {range(12).map((i) => {
          const [x, y] = polar(i * 30 - 90, 14);
          return <Move key={i} kind="chase" d={14} w={i * 1.17}><circle cx={x} cy={y} r="1.6" fill="#e0f7ff" /></Move>;
        })}
        <g filter={`url(#${uid}-glow)`}>
          <circle cx="50" cy="50" r="10" fill="none" stroke={`url(#${uid}-em)`} strokeWidth="3" />
          <path d="M45 50 L48.6 53.6 L55.4 46.4" fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      </>
    ),
    Mark: () => <circle cx="50" cy="81.8" r="2.6" fill="none" stroke="#fff2b8" strokeWidth="1.1" />,
    burst: {
      parts: [["confetti", 20]], colors: ["#ff8bf0", "#6be3ff", "#ffd36b", "#8cff9b", "#8f8bff"],
      fx: [...range(12).map((i) => ({ motion: "pop", svg: G.SPARKLE("#e0f7ff"), w: 12, x: Math.round(Math.cos((i * 30 - 90) * Math.PI / 180) * 64), y: Math.round(Math.sin((i * 30 - 90) * Math.PI / 180) * 64), i: i * 0.6, c: "#e0f7ff" })),
        { motion: "glow", svg: G.CHECK_RING, w: 60, i: 8, c: "#bff6ff" }],
    },
  },

  gamers_heaven: {
    art: "gamers-heaven", flames: ["#7c3aed", "#f472b6", "#ffffff"], ray: "#f5d0fe", wreath: "stars", wreathColor: "#f5d0fe", ribbon: "#7e22ce", plate: "#2e1065", base: "#1c0a40", metal: SILVER,
    gem: ["#e9d5ff", "#c084fc", "#7e22ce", "#d8b4fe", "#581c87", "#a855f7", "#f3e8ff", "#6b21a8"], prism: ["#ffffff", "#fbcfe8", "#f5d0fe", "#ffffff", "#fbcfe8", "#f5d0fe", "#ffffff", "#fbcfe8"],
    Emblem: ({ uid }) => (
      <>
        <g fill="#f5d0fe" opacity="0.9">
          <ellipse cx="40" cy="63" rx="9" ry="4" /><ellipse cx="51" cy="61" rx="8" ry="5" /><ellipse cx="61" cy="64" rx="8" ry="3.6" />
        </g>
        <Move kind="float" d={12}>
          <g filter={`url(#${uid}-glow)`}>
            <path d="M50 30 C57 37 57 50 54.4 57 H45.6 C43 50 43 37 50 30Z" {...metal(uid, "#6b21a8")} />
            <circle cx="50" cy="42" r="2.8" fill="#7ad3ff" stroke="#6b21a8" strokeWidth="0.6" />
            <path d="M45.6 51 L41 58 L45.6 56.4Z M54.4 51 L59 58 L54.4 56.4Z" fill="#f472b6" />
          </g>
          <Move kind="tongue" d={2}><path d="M47.6 57.4 Q50 64 52.4 57.4Z" fill="#ffd27a" /></Move>
        </Move>
      </>
    ),
    Mark: () => <g fill="#ffffff"><ellipse cx="48.4" cy="82.6" rx="2.6" ry="1.6" /><ellipse cx="51.4" cy="81.6" rx="2.2" ry="1.8" /><ellipse cx="53" cy="82.8" rx="1.8" ry="1.3" /></g>,
    burst: { parts: [["wisp", 12], ["star", 6]], colors: ["#f5d0fe", "#ffffff", "#c084fc"], fx: [{ motion: "rise", svg: G.ROCKET, w: 24, y: -44, c: "#f472b6" }] },
  },

  new_year: {
    art: "fireworks", flames: ["#a16207", "#e5e7eb", "#ffffff"], ray: "#fef3c7", wreath: "stars", wreathColor: "#fde68a", ribbon: "#1e3a8a", plate: "#0b1437", base: "#060b22", metal: GOLD_WHITE,
    gem: ["#1e3a8a", "#172554", "#0b1437", "#1d4ed8", "#0a0f2c", "#1e40af", "#3b5bdb", "#111c4e"], prism: ["#fde68a", "#ffffff", "#fde68a", "#e5e7eb", "#fde68a", "#ffffff", "#fde68a", "#e5e7eb"],
    Emblem: ({ uid }) => (
      <>
        {[[37, 33, "#ff7ab8"], [63, 31, "#7ad3ff"], [50, 25, "#fde68a"]].map(([x, y, c], i) => (
          <Move key={i} kind="twinkle" d={12} w={i * 3}>
            <g>{range(8).map((k) => { const [x2, y2] = polar(k * 45, 4, x, y); return <path key={k} d={`M${x} ${y}L${x2} ${y2}`} stroke={c} strokeWidth="0.8" strokeLinecap="round" />; })}</g>
          </Move>
        ))}
        <g filter={`url(#${uid}-glow)`}>
          <path d="M41 68 V44 L50 35 L59 44 V68 Z" {...metal(uid, "#6a4a08")} />
          <circle cx="50" cy="50" r="6.6" fill="#fffbe6" stroke="#6a4a08" strokeWidth="0.8" />
          <path d="M50 50 V44.6 M50 50 V45.6" stroke="#1d1a08" strokeWidth="1" strokeLinecap="round" />
          <rect x="47" y="60" width="6" height="8" rx="3" fill="#0b1437" />
        </g>
      </>
    ),
    Mark: ({ year }) => <MarkText size={year ? 6.2 : 5.4}>{year || "00:00"}</MarkText>,
    burst: {
      parts: [["streak", 12], ["dot", 10]], colors: ["#fde68a", "#ff7ab8", "#7ad3ff", "#ffffff"],
      fx: [[-50, -40, "#ff7ab8"], [48, -50, "#7ad3ff"], [0, -72, "#fde68a"]].map(([x, y, c], i) => ({ motion: "pop", svg: G.FIREWORK(c), w: 40, x, y, i: i * 3, c })),
    },
  },

  advent_all: {
    art: "advent", flames: ["#991b1b", "#ef4444", "#fcd34d"], ray: "#fde68a", wreath: "fir", wreathColor: "#166534", ribbon: "#b91c1c", plate: "#3b0707", base: "#250404", metal: GOLD_METAL,
    gem: ["#dc2626", "#991b1b", "#5f0f0f", "#b91c1c", "#450a0a", "#7f1d1d", "#f87171", "#6b1212"], prism: ["#fcd34d", "#fde68a", "#ffffff", "#fcd34d", "#fde68a", "#ffffff", "#fcd34d", "#fde68a"],
    Emblem: ({ uid }) => (
      <>
        <ellipse cx="50" cy="62" rx="18" ry="5" fill="none" stroke="#166534" strokeWidth="4" />
        {range(10).map((i) => { const [x, y] = polar(i * 36, 18, 50, 62); return <circle key={i} cx={x} cy={y - 0.4 * (i % 2)} r="1" fill="#dc2626" />; })}
        <g filter={`url(#${uid}-glow)`}>
          {[36, 45, 55, 64].map((x, i) => <rect key={x} x={x - 2.2} y={44 + (i % 2) * 2} width="4.4" height={16 - (i % 2) * 2} rx="0.8" {...gold(uid)} />)}
        </g>
        {[36, 45, 55, 64].map((x, i) => (
          <Move key={x} kind="tongue" d={2.5} w={i * 0.6}><path d={`M${x} ${38.4 + (i % 2) * 2} Q${x + 2} ${41.4 + (i % 2) * 2} ${x} ${43.6 + (i % 2) * 2} Q${x - 2} ${41.4 + (i % 2) * 2} ${x} ${38.4 + (i % 2) * 2}Z`} fill="#fcd34d" /></Move>
        ))}
        <Move kind="twinkle" d={12}><path d="M50 26 L51.4 30 L55.4 31.4 L51.4 32.8 L50 36.8 L48.6 32.8 L44.6 31.4 L48.6 30Z" fill="#fff2b8" /></Move>
      </>
    ),
    Mark: () => <MarkText>24</MarkText>,
    burst: {
      parts: [["star", 8], ["ember", 10]], colors: ["#fcd34d", "#fde68a", "#ffffff"],
      fx: [...[-30, -10, 10, 30].map((x, i) => ({ motion: "pop", svg: G.CANDLE_STAR, w: 12, x, y: -44, i: i * 2, c: "#fcd34d" })), { motion: "pop", svg: G.CANDLE_STAR, w: 28, y: -70, i: 9, c: "#fff2b8" }],
    },
  },

  halloween: {
    art: "pumpkin-night", flames: ["#c2410c", "#fb923c", "#a855f7"], ray: "#fed7aa", wreath: "vine", wreathColor: "#4d7c0f", ribbon: "#6b21a8", plate: "#2a0e05", base: "#1a0803", metal: GOLD_METAL,
    gem: ["#fb923c", "#ea580c", "#9a3412", "#f97316", "#7c2d12", "#c2410c", "#fdba74", "#431407"], prism: ["#c084fc", "#fdba74", "#ffffff", "#c084fc", "#fdba74", "#fde68a", "#c084fc", "#fdba74"],
    Emblem: ({ uid }) => (
      <>
        <g filter={`url(#${uid}-glow)`}>
          <path d="M50 37 Q52 32 55 31" stroke="#4d7c0f" strokeWidth="2" fill="none" strokeLinecap="round" />
          <ellipse cx="42" cy="51" rx="8" ry="13" fill="#ea580c" stroke="#7c2d12" strokeWidth="0.8" />
          <ellipse cx="58" cy="51" rx="8" ry="13" fill="#ea580c" stroke="#7c2d12" strokeWidth="0.8" />
          <ellipse cx="50" cy="51" rx="9" ry="14" fill="#f97316" stroke="#7c2d12" strokeWidth="0.8" />
        </g>
        <Move kind="pulse" d={4}>
          <path d="M40 46 L45 42 L46 48Z M60 46 L55 42 L54 48Z" fill="#fde68a" />
          <path d="M38 55 L42 58 L46 55 L50 59 L54 55 L58 58 L62 55 L58 61 Q50 64 42 61Z" fill="#fde68a" />
        </Move>
      </>
    ),
    Mark: () => <path d="M50 82 q-3 -3 -7 -1 q2 0.6 2.6 2.6 q1.6 -1.4 2.6 -0.6 q1 -2 1.8 -3 q0.8 1 1.8 3 q1 -0.8 2.6 0.6 q0.6 -2 2.6 -2.6 q-4 -2 -7 1z" fill="#fff2b8" />,
    burst: {
      parts: [["ember", 10], ["dot", 6]], colors: ["#fb923c", "#fde68a", "#a855f7"],
      fx: [{ motion: "glow", svg: G.RING("#fb923c", 5), w: 80, c: "#fb923c" }, ...[[-34, -30], [0, -50], [34, -30]].map(([x, y], i) => ({ motion: "rise", svg: G.BAT, w: 30, x, y, i: i * 2, c: "#a855f7" }))],
    },
  },

  egg_king: {
    art: "egg-king", flames: ["#f9a8d4", "#fde68a", "#a7f3d0"], ray: "#fce7f3", wreath: "catkin", wreathColor: "#e5e7eb", ribbon: "#db2777", plate: "#500724", base: "#2f0415", metal: GOLD_METAL,
    gem: ["#fbcfe8", "#f472b6", "#9d174d", "#f9a8d4", "#831843", "#ec4899", "#fdf2f8", "#be185d"], prism: ["#fde68a", "#a7f3d0", "#ffffff", "#fde68a", "#a7f3d0", "#ffffff", "#fde68a", "#a7f3d0"],
    Emblem: ({ uid }) => (
      <>
        <g filter={`url(#${uid}-glow)`}>
          <path d="M43 32 L44.4 26 L47.6 29.4 L50 24 L52.4 29.4 L55.6 26 L57 32 Z" {...gold(uid)} />
        </g>
        {[[42, 45, "#f9a8d4"], [50, 42, "#a7f3d0"], [58, 45, "#fde68a"]].map(([x, y, c], i) => (
          <Move key={i} kind="hop" d={14} w={i * 1.6}><ellipse cx={x} cy={y} rx="4" ry="5.4" fill={c} stroke="#ffffff" strokeOpacity="0.6" strokeWidth="0.6" /></Move>
        ))}
        <g filter={`url(#${uid}-glow)`}>
          <path d="M33 52 H67 L63 66 H37 Z" {...gold(uid)} />
          <path d="M35 56 H65 M36 60 H64 M41 52 L40 66 M50 52 V66 M59 52 L60 66" stroke="#7a560a" strokeWidth="0.6" />
          <path d="M36 52 Q50 30 64 52" fill="none" stroke="#e3b23c" strokeWidth="1.4" />
        </g>
      </>
    ),
    Mark: () => <ellipse cx="50" cy="81.8" rx="2" ry="2.7" fill="#fde68a" stroke="#ffffff" strokeWidth="0.5" />,
    burst: {
      parts: [["dot", 10], ["confetti", 6]], colors: ["#f9a8d4", "#a7f3d0", "#fde68a", "#bfdbfe"],
      fx: [["#f9a8d4", -24], ["#a7f3d0", -8], ["#fde68a", 8], ["#bfdbfe", 24]].map(([c, x], i) => ({ motion: "rise", svg: G.EGG(c), w: 14, x, y: -26, i: i * 2, c })),
    },
  },

  year_champion: {
    art: "champion", flames: ["#c98a12", "#ffd27a", "#ffffff"], ray: "#fff6cc", wreath: "palm", wreathColor: "gold", ribbon: "#a3120a", plate: "#4a3004", base: "#2a1b02", metal: GOLD_WHITE,
    gem: ["#ffe08a", "#e3a21c", "#9a6a06", "#ffc94a", "#6a4604", "#c98a12", "#fff0b0", "#845a05"], prism: ["#ffffff", "#ffe8a8", "#ff9b3c", "#fff2b8", "#ffffff", "#ffe8a8", "#ffd27a", "#fff2b8"],
    Emblem: ({ uid }) => (
      <>
        <Move kind="pulse" d={12}><path d="M42 30 L36 4 L64 4 L58 30Z" fill="#fff6cc" opacity="0.35" /></Move>
        <g filter={`url(#${uid}-glow)`}>
          <path d="M38 33 H62 V43 A12 12 0 0 1 50 55 A12 12 0 0 1 38 43 Z" {...metal(uid, "#6a4a08")} />
          <path d="M38 36 H33 A5 5 0 0 0 38 46 M62 36 H67 A5 5 0 0 1 62 46" fill="none" stroke="#fff0b0" strokeWidth="2.2" />
          <rect x="47" y="55" width="6" height="6" {...metal(uid, "#6a4a08")} />
          <rect x="40" y="61" width="20" height="5" rx="1" {...metal(uid, "#6a4a08")} />
          <path d="M50 38 l1.4 2.8 3 .4-2.2 2.1.5 3-2.7-1.4-2.7 1.4.5-3-2.2-2.1 3-.4z" fill="#fff8d8" />
        </g>
      </>
    ),
    Mark: () => <MarkText size={5.6}>NR. 1</MarkText>,
    burst: { parts: [["confetti", 22], ["coin", 6]], colors: ["#fff2b8", "#ffd27a", "#ffffff", "#ff6b5e", "var(--tls-brand)"], fx: [{ motion: "glow", svg: G.BEAM, w: 70, y: -64, c: "#fff6cc" }] },
  },
};

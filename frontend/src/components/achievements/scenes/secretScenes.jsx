import { Glint, Move, flakePath, polar, star5 } from "./geometry";
import * as G from "./glyphs";

// Erfolge neu, Stufe 3 (#2741): die Szenen der geheimen Erfolge, fest im Code je Gruppen-Code - freigegeben von Fabian am
// 01.12.2026 (stufe3-vorschlaege.md). Schneekönig, Nachteule und Geisterstunde kommen aus der abgenommenen Demo.
// Jede Szene liegt im Glas der geheimen Medaille (Kreis um 50|50, Radius 39) und bekommt `uid` für eigene Verläufe.
// `glass` ist das Glas (hell, mitte, Rand), `acc` die Farbe von Rand und Antippen. `burst` beschreibt das Antippen:
// Teilchen (Art, Zahl), Farben und eigene Bilder (glyphs.js) mit ihrer Bewegung (scenes.css, .tls-scene-fx--…).

const range = (n) => Array.from({ length: n }, (_, i) => i);

function Arrow({ x, y, dir, fill }) {
  const r = 2.3;
  const shapes = {
    up: `${x},${y - r} ${x + r},${y + r * 0.7} ${x - r},${y + r * 0.7}`,
    down: `${x},${y + r} ${x + r},${y - r * 0.7} ${x - r},${y - r * 0.7}`,
    left: `${x - r},${y} ${x + r * 0.7},${y - r} ${x + r * 0.7},${y + r}`,
    right: `${x + r},${y} ${x - r * 0.7},${y - r} ${x - r * 0.7},${y + r}`,
  };
  return <polygon points={shapes[dir]} fill={fill} />;
}

const MANE = Array.from({ length: 24 }, (_, i) => polar(i * 15, i % 2 ? 7 : 8.8, 0, 0).join(",")).join(" ");

function Lion({ x, y, s = 1, mane = "#d98b2b", face = "#f2b25a" }) {
  // Ein kleiner Löwe von vorn: Mähne, Gesicht, Ohren, Augen, Nase - ohne Schrift.
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <polygon points={MANE} fill={mane} />
      <circle r="5.4" fill={face} />
      <circle cx="-3.6" cy="-4.2" r="1.6" fill={face} stroke={mane} strokeWidth="0.6" />
      <circle cx="3.6" cy="-4.2" r="1.6" fill={face} stroke={mane} strokeWidth="0.6" />
      <circle cx="-1.9" cy="-0.8" r="0.75" fill="#2a1606" />
      <circle cx="1.9" cy="-0.8" r="0.75" fill="#2a1606" />
      <path d="M-1.2 1.2 L1.2 1.2 L0 2.5Z" fill="#6b2f12" />
      <path d="M0 2.5 Q-1 3.6 -2 3 M0 2.5 Q1 3.6 2 3" stroke="#6b2f12" strokeWidth="0.5" fill="none" />
    </g>
  );
}

export const SECRET_SCENES = {
  konami: {
    art: "konami", acc: "#7CFFB2", glass: ["#1f4a38", "#0d1f17", "#050c09"],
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
  },

  lost: {
    art: "lost", acc: "#FFB86B", glass: ["#4a3520", "#21170c", "#0c0805"],
    Scene: () => (
      <>
        <text x="50" y="33" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="17" letterSpacing="1" fill="#FFB86B" opacity="0.12">404</text>
        {[[22, 24], [78, 30], [64, 16]].map(([x, y], i) => <Glint key={i} x={x} y={y} r={1.6} w={i * 3} fill="#ffe3b0" />)}
        <path d="M10 79 Q30 72 50 76 T90 74 V100 H10Z" fill="#2a1d10" />
        <path d="M40 80 Q52 84 64 80" fill="none" stroke="#FFB86B" strokeOpacity="0.4" strokeWidth="0.9" strokeDasharray="1.6 1.8" />
        {/* Wegweiser: drei Arme, einer wackelt unschlüssig */}
        <rect x="63" y="34" width="2.6" height="46" rx="0.8" fill="#8a5a2b" />
        <polygon points="63,37 50,37 46.5,40.5 50,44 63,44" fill="#c98a4b" stroke="#6b4320" strokeWidth="0.5" />
        <Move kind="sway" d={9} vars={{ "--a": "9deg" }} origin="64.3px 49.5px">
          <polygon points="65.6,46.5 79,46.5 82.5,49.5 79,52.5 65.6,52.5" fill="#b37a40" stroke="#6b4320" strokeWidth="0.5" />
          <path d="M68 49.5 H77" stroke="#6b4320" strokeWidth="0.5" />
        </Move>
        <polygon points="63,55.5 52,55.5 48.5,58.5 52,61.5 63,61.5" fill="#c98a4b" stroke="#6b4320" strokeWidth="0.5" />
        <path d="M52 40.5 H60 M54 58.5 H61" stroke="#6b4320" strokeWidth="0.5" />
        {/* der kleine Löwe mit der Karte */}
        <path d="M44 74 q5 -1 6 -6" fill="none" stroke="#e0a048" strokeWidth="1.2" strokeLinecap="round" />
        <circle cx="50" cy="67.6" r="1.2" fill="#c4721e" />
        <ellipse cx="38" cy="74" rx="8" ry="5" fill="#e0a048" />
        <Lion x={33} y={63} s={0.95} />
        <polygon points="31,70 40,68 46,70.5 46,78 40,76 31,78" fill="#f4e3b5" stroke="#8a6a3a" strokeWidth="0.5" />
        <path d="M40 68 V76" stroke="#8a6a3a" strokeWidth="0.4" />
        <path d="M33 74 Q36 71 38 73 T44 72" fill="none" stroke="#c0392b" strokeWidth="0.5" strokeDasharray="0.8 0.8" />
        <path d="M43 72.5 l1.4 1.4 m0 -1.4 l-1.4 1.4" stroke="#c0392b" strokeWidth="0.6" />
        <Move kind="pulse" d={9}>
          <text x="33" y="50" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="9" fill="#FFB86B">?</text>
        </Move>
      </>
    ),
    burst: {
      parts: [["dot", 8], ["leaf", 6]], colors: ["#FFB86B", "#ffe3b0", "#c98a4b"],
      fx: [{ motion: "spin", svg: G.COMPASS, w: 46, c: "#FFB86B" },
        ...range(6).map((i) => ({ motion: "pop", svg: G.PAW, w: 14, x: Math.round(Math.cos((i * 60 - 90) * Math.PI / 180) * 62), y: Math.round(Math.sin((i * 60 - 90) * Math.PI / 180) * 62), i: i + 1, c: "#FFB86B" }))],
    },
  },

  witching_hour: {
    art: "witching-hour", acc: "#8cffc8", glass: ["#1f5a4a", "#1a1030", "#0a0614"], glassAt: [0.5, 0.75, 0.9],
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
        <Move kind="float" d={14}>
          <path d="M36 74 V48 A 14 14 0 0 1 64 48 V74 L59.5 69.5 L55 74 L50 69.5 L45 74 L40.5 69.5 Z" fill="#f2fff8" filter={`url(#${uid}-glow)`} />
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
  },

  lucky_seven: {
    art: "seven", acc: "#7CE38B", glass: ["#245a32", "#10281a", "#06120b"],
    Scene: () => (
      <>
        {range(7).map((i) => {
          const [x, y] = polar(200 + i * (140 / 6), 30, 50, 54);
          return <Move key={i} kind="chase" d={10} w={i * 1.43}><polygon points={star5(x, y, 2.7)} fill="#FFE066" /></Move>;
        })}
        <path d="M12 82 Q22 74 30 80 T50 78 T72 80 T90 78 V100 H12Z" fill="#1f6b34" />
        {range(9).map((i) => <path key={i} d={`M${18 + i * 8} 84 q1 -5 ${i % 2 ? 3 : -2} -8`} stroke="#2f8a46" strokeWidth="1" fill="none" />)}
        <path d="M50 59 Q52 70 56 80" stroke="#2c8a43" strokeWidth="1.8" fill="none" strokeLinecap="round" />
        <Move kind="sway" d={14} vars={{ "--a": "4deg" }} origin="50px 59px">
          <g transform="translate(50 59) rotate(45)">
            {[0, 90, 180, 270].map((a) => (
              <g key={a} transform={`rotate(${a})`}>
                <path d="M0 0 C -2 -3 -9 -5 -9 -10.5 C -9 -14.5 -4 -15.5 0 -11.5 C 4 -15.5 9 -14.5 9 -10.5 C 9 -5 2 -3 0 0Z" fill="#3fae55" stroke="#1d6b31" strokeWidth="0.6" />
                <path d="M0 -1 L0 -10" stroke="#8fe39f" strokeOpacity="0.6" strokeWidth="0.6" />
              </g>
            ))}
          </g>
          <circle cx="50" cy="59" r="5.6" fill="#1d6b31" />
          <text x="50" y="63" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="11" fill="#FFD95A" stroke="#5a3d05" strokeWidth="0.4">7</text>
        </Move>
        <Glint x={36} y={66} r={2} w={2} fill="#e8ffe8" />
        <Glint x={66} y={50} r={1.6} w={6} fill="#e8ffe8" />
      </>
    ),
    burst: { parts: [["leaf", 14], ["star", 7]], colors: ["#7CE38B", "#3fae55", "#FFE066"], fx: [{ motion: "spin", svg: G.CLOVER, w: 44, c: "#7CE38B" }] },
  },

  palindrome: {
    art: "palindrome", acc: "#9FE3FF", glass: ["#1c3a5c", "#0d1b2e", "#060c17"],
    Scene: ({ uid }) => {
      const panel = (
        <>
          <rect x="17" y="30" width="66" height="18" rx="2" fill="#071321" stroke="#9FE3FF" strokeOpacity="0.55" strokeWidth="0.8" />
          <text x="50" y="43.6" textAnchor="middle" fontFamily="Rajdhani, 'Bahnschrift Condensed', monospace" fontWeight="700" fontSize="11" letterSpacing="0.6" fill="#9FE3FF">1:23.321</text>
        </>
      );
      return (
        <>
          <defs><clipPath id={`${uid}-mirror`}><rect x="10" y="52" width="80" height="34" /></clipPath></defs>
          {[[24, 20], [76, 22], [50, 16]].map(([x, y], i) => <Glint key={i} x={x} y={y} r={1.8} w={i * 3} fill="#cfefff" />)}
          <g filter={`url(#${uid}-glow)`}>{panel}</g>
          <path d="M50 22 V88" stroke="#9FE3FF" strokeOpacity="0.3" strokeWidth="0.6" strokeDasharray="1.5 2" />
          <rect x="10" y="52" width="80" height="34" fill="#9FE3FF" opacity="0.07" />
          <path d="M12 52 H88" stroke="#cfefff" strokeOpacity="0.75" strokeWidth="0.8" />
          <g transform="translate(0 104) scale(1 -1)" opacity="0.26">{panel}</g>
          <g clipPath={`url(#${uid}-mirror)`}>
            <Move kind="glide" d={17} vars={{ "--x": "70px" }}>
              <polygon points="22,52 28,52 20,86 14,86" fill="#ffffff" opacity="0.32" />
            </Move>
          </g>
          <polygon points="50,49.2 51.4,50.6 50,52 48.6,50.6" fill="#cfefff" />
        </>
      );
    },
    burst: {
      parts: [["star", 12], ["dot", 8]], colors: ["#9FE3FF", "#ffffff", "#cfefff"],
      fx: [{ motion: "flip", svg: G.DISPLAY("1:23.321", "#9FE3FF"), w: 76, y: -40, c: "#9FE3FF" },
        { motion: "pop", svg: G.SPARKLE("#ffffff"), w: 16, x: -44, y: -40, i: 3, c: "#9FE3FF" },
        { motion: "pop", svg: G.SPARKLE("#ffffff"), w: 16, x: 44, y: -40, i: 3, c: "#9FE3FF" }],
    },
  },

  echo: {
    art: "echo", acc: "#FFD27A", glass: ["#3d3216", "#1d170a", "#0c0904"],
    Scene: () => {
      const board = (
        <>
          <rect x="-14" y="-9" width="28" height="18" rx="2" fill="#1b1508" stroke="#FFD27A" strokeWidth="1" />
          <text x="0" y="4" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="11" fill="#FFD27A">2:1</text>
        </>
      );
      return (
        <>
          {[0, 1, 2].map((k) => {
            const r = 17 + k * 5.5;
            const [ax, ay] = polar(-32, r, 50, 54);
            const [bx, by] = polar(32, r, 50, 54);
            const [cx, cy] = polar(148, r, 50, 54);
            const [dx, dy] = polar(212, r, 50, 54);
            return (
              <Move key={k} kind="chase" d={9} w={k * 1.5}>
                <path d={`M${ax} ${ay} A ${r} ${r} 0 0 1 ${bx} ${by} M${cx} ${cy} A ${r} ${r} 0 0 1 ${dx} ${dy}`} fill="none" stroke="#FFD27A" strokeWidth="1.2" strokeLinecap="round" />
              </Move>
            );
          })}
          <g transform="translate(65 34) scale(0.56)" opacity="0.22">{board}</g>
          <g transform="translate(58.5 42) scale(0.76)" opacity="0.45">{board}</g>
          <path d="M44 63 V80 M56 63 V80" stroke="#6b5520" strokeWidth="1.6" />
          <g transform="translate(50 54)">{board}</g>
          <path d="M30 80 H70" stroke="#6b5520" strokeWidth="1.2" />
          <Glint x={26} y={30} r={1.8} fill="#fff2b8" />
          <Glint x={78} y={66} r={1.5} w={4} fill="#fff2b8" />
        </>
      );
    },
    burst: {
      parts: [["dot", 10]], colors: ["#FFD27A", "#fff2b8"],
      fx: [{ motion: "rise", svg: G.SCOREBOARD, w: 44, y: -30, i: 0, c: "#FFD27A" }, { motion: "rise", svg: G.SCOREBOARD, w: 34, y: -50, i: 3, c: "#FFD27A" },
        { motion: "rise", svg: G.SCOREBOARD, w: 24, y: -66, i: 6, c: "#FFD27A" }, { motion: "ring", svg: G.RING("#FFD27A", 1.4), w: 80, i: 1, c: "#FFD27A" }],
    },
  },

  night_shift: {
    art: "night-shift", acc: "#FFC46B", glass: ["#262b52", "#11142c", "#070815"],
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
  },

  explorer: {
    art: "explorer", acc: "#F5D08A", glass: ["#40361f", "#1d180d", "#0b0905"],
    Scene: () => {
      const route = [[24, 70], [31, 61], [39, 52], [50, 54], [60, 47], [68, 39]];
      return (
        <>
          <path d="M17 26 L30 24 L44 27 L58 24 L72 26 L84 25 L83 40 L85 55 L83 77 L66 78 L50 76 L34 78 L18 77 L16 60 L18 44 Z" fill="#e9d3a0" stroke="#8a6a3a" strokeWidth="0.8" />
          <path d="M17 26 L30 24 L44 27 L58 24 L72 26 L84 25 L83 40 L85 55 L83 77 L66 78 L50 76 L34 78 L18 77 L16 60 L18 44 Z" fill="none" stroke="#c9a868" strokeWidth="3" strokeOpacity="0.35" />
          <path d="M22 38 L27 31 L32 38 M28 40 L33 33 L38 40" fill="none" stroke="#8a6a3a" strokeWidth="0.8" />
          <path d="M60 64 Q66 60 70 66 T80 66" fill="none" stroke="#5a8fb8" strokeWidth="1.2" />
          {[[42, 34], [46, 37], [76, 54]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="2" fill="#6b8a3a" />)}
          <path d="M24 70 C30 64 30 56 39 52 S55 58 60 47 S66 38 74 35" fill="none" stroke="#7a3b1a" strokeWidth="1" strokeDasharray="2 1.6" />
          {route.map(([x, y], i) => <Move key={i} kind="chase" d={12} w={i * 2}><circle cx={x} cy={y} r="1.5" fill="#c0392b" /></Move>)}
          <path d="M72 32.5 l4.5 4.5 M76.5 32.5 l-4.5 4.5" stroke="#c0392b" strokeWidth="1.6" strokeLinecap="round" />
          <circle cx="68" cy="66" r="7.5" fill="#f4e3b5" stroke="#8a6a3a" strokeWidth="0.8" />
          <path d="M68 58.5 V60 M68 72 V73.5 M60.5 66 H62 M74 66 H75.5" stroke="#8a6a3a" strokeWidth="0.8" />
          <Move kind="sway" d={10} vars={{ "--a": "24deg" }} origin="68px 66px">
            <polygon points="68,60 69.6,66 68,72 66.4,66" fill="#fff4dd" stroke="#8a6a3a" strokeWidth="0.3" />
            <polygon points="68,60 69.6,66 66.4,66" fill="#c0392b" />
          </Move>
          <circle cx="68" cy="66" r="0.9" fill="#3a2a10" />
        </>
      );
    },
    burst: { parts: [["dot", 10], ["star", 4]], colors: ["#F5D08A", "#c0392b", "#fff2b8"], fx: [{ motion: "spin", svg: G.COMPASS, w: 46, c: "#F5D08A" }, { motion: "pop", svg: G.FLAG, w: 22, x: 34, y: -38, i: 5, c: "#c0392b" }] },
  },

  lion_tamer: {
    art: "lion-tamer", acc: "#FF8A5B", glass: ["#5a1e22", "#2a0d10", "#120507"],
    Scene: () => (
      <>
        {range(8).map((i) => <polygon key={i} points={`50,6 ${i * 12.5},72 ${(i + 1) * 12.5},72`} fill={i % 2 ? "#f1e3c8" : "#b3262e"} opacity="0.5" />)}
        <path d="M8 72 H92 V100 H8Z" fill="#2a0d10" />
        <path d="M14 26 Q50 40 86 26" fill="none" stroke="#e3b23c" strokeWidth="0.8" />
        {range(7).map((i) => {
          const x = 20 + i * 10;
          const y = 26 + 14 * (1 - ((x - 50) / 36) ** 2) * 0.55;
          return <Move key={i} kind="chase" d={10} w={i * 1.43}><circle cx={x} cy={y + 1.5} r="1.3" fill="#FFE066" /></Move>;
        })}
        <polygon points="44,8 56,8 70,80 30,80" fill="#fff6cc" opacity="0.07" />
        {/* Reifen */}
        <ellipse cx="47" cy="55" rx="3.6" ry="9.5" fill="none" stroke="#FF8A5B" strokeWidth="1.8" />
        <ellipse cx="47" cy="55" rx="3.6" ry="9.5" fill="none" stroke="#FFE066" strokeWidth="0.6" strokeDasharray="1.2 1.6" />
        {/* zwei Podeste */}
        {[[34, 77, 9], [57, 79, 7]].map(([x, y, r], i) => (
          <g key={i}>
            <rect x={x - r} y={y} width={r * 2} height="8" fill="#b3262e" />
            <path d={`M${x - r * 0.4} ${y} V${y + 8} M${x + r * 0.4} ${y} V${y + 8}`} stroke="#f1e3c8" strokeWidth="1.2" />
            <ellipse cx={x} cy={y} rx={r} ry="2.4" fill="#e3b23c" stroke="#7a560a" strokeWidth="0.5" />
          </g>
        ))}
        <Move kind="jump" d={21}>
          <ellipse cx="37.5" cy="72" rx="6" ry="3.6" fill="#e0a048" />
          <path d="M43 71 q3 -1 3 -4" fill="none" stroke="#e0a048" strokeWidth="1" strokeLinecap="round" />
          <Lion x={33} y={66} s={0.72} />
        </Move>
        <Glint x={22} y={44} r={1.6} fill="#fff2b8" />
        <Glint x={78} y={48} r={1.4} w={5} fill="#fff2b8" />
      </>
    ),
    burst: {
      parts: [["confetti", 18]], colors: ["var(--tls-brand)", "#ffffff", "#FFD27A", "#FF8A5B"],
      fx: [{ motion: "ring", svg: G.ROAR, w: 60, y: -30, i: 0, c: "#FF8A5B" }, { motion: "ring", svg: G.ROAR, w: 60, y: -30, i: 2, c: "#FFD27A" }],
    },
  },

  full_moon: {
    art: "full-moon", acc: "#F4F1DE", glass: ["#24305a", "#101630", "#070a17"],
    Scene: ({ uid }) => (
      <>
        {range(12).map((i) => <Glint key={i} x={16 + ((i * 37) % 68)} y={16 + ((i * 23) % 34)} r={i % 3 ? 0.9 : 1.4} w={(i * 1.7) % 10} d={9 + (i % 4) * 2} />)}
        <Move kind="glow" d={16}><circle cx="50" cy="40" r="20" fill="#fffbe6" opacity="0.5" filter={`url(#${uid}-soft)`} /></Move>
        <circle cx="50" cy="40" r="14" fill="#f4f1de" />
        {[[45, 35, 2.6], [55, 44, 3.2], [53, 33, 1.4], [44, 46, 1.8], [58, 37, 1.1]].map(([x, y, r], i) => <circle key={i} cx={x} cy={y} r={r} fill="#d9d3b5" />)}
        <Move kind="drift" d={40} vars={{ "--x": "18px" }}>
          <ellipse cx="34" cy="44" rx="12" ry="2.6" fill="#2d3766" opacity="0.85" />
          <ellipse cx="42" cy="42" rx="7" ry="2.2" fill="#2d3766" opacity="0.85" />
        </Move>
        <Move kind="drift" d={52} w={-20} vars={{ "--x": "-12px" }}>
          <ellipse cx="66" cy="50" rx="10" ry="2.2" fill="#323d70" opacity="0.8" />
        </Move>
        <path d="M10 80 L24 64 L32 70 L44 56 L56 70 L64 62 L76 72 L90 66 V100 H10Z" fill="#0c1024" />
        <path d="M44 56 L48 60.6 L45 60 L42 58.4Z M24 64 L27.4 67.6 L24.6 67 L21.6 66.6Z" fill="#cfd8ff" opacity="0.8" />
        <path d="M70 76 l2 -6 2 6z M76 78 l1.6 -5 1.6 5z" fill="#070a17" />
      </>
    ),
    burst: { parts: [["star", 14], ["dot", 6]], colors: ["#F4F1DE", "#fffbe6", "#9fb7ff"], fx: [{ motion: "glow", svg: G.RING("#fffbe6", 6), w: 70, c: "#F4F1DE" }, { motion: "rise", svg: G.HOWL, w: 34, y: -30, i: 2, c: "#F4F1DE" }] },
  },

  leap_day: {
    art: "leap-day", acc: "#C9B6FF", glass: ["#2e2357", "#15102b", "#080616"],
    Scene: () => {
      const spiral = range(90).map((i) => {
        const t = (i / 89) * Math.PI * 6;
        const r = 2 + 1.5 * t;
        return polar((t * 180) / Math.PI, r).join(",");
      }).join(" ");
      return (
        <>
          <Move kind="spin" d={62} origin="50px 50px"><polyline points={spiral} fill="none" stroke="#C9B6FF" strokeOpacity="0.32" strokeWidth="0.8" /></Move>
          {range(12).map((i) => {
            const [x1, y1] = polar(i * 30 - 90, 33);
            const [x2, y2] = polar(i * 30 - 90, 35.5);
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#C9B6FF" strokeOpacity="0.35" strokeWidth="0.8" />;
          })}
          <rect x="21" y="35" width="27" height="30" rx="2" fill="#f4f1ff" stroke="#8f7bd6" strokeWidth="0.6" />
          <rect x="21" y="35" width="27" height="8" rx="2" fill="#b04a6a" />
          <rect x="21" y="40" width="27" height="3" fill="#b04a6a" />
          <text x="34.5" y="41.4" textAnchor="middle" fontFamily="sans-serif" fontWeight="700" fontSize="4.6" letterSpacing="0.6" fill="#ffffff">FEB</text>
          <text x="34.5" y="59" textAnchor="middle" fontFamily="sans-serif" fontWeight="800" fontSize="14" fill="#2a1d4a">29</text>
          <circle cx="27" cy="34.6" r="1.2" fill="#4a3a80" />
          <circle cx="42" cy="34.6" r="1.2" fill="#4a3a80" />
          <path d="M48 58 L48 65 L42 65Z" fill="#d8d0f5" />
          <Move kind="flip" d={25} origin="67px 52px">
            <rect x="59.5" y="39.5" width="15" height="2.2" rx="1" fill="#c9a46a" />
            <rect x="59.5" y="62.3" width="15" height="2.2" rx="1" fill="#c9a46a" />
            <path d="M61 41.7 H73 L67 52 L73 62.3 H61 L67 52Z" fill="#C9B6FF" fillOpacity="0.2" stroke="#e8dcff" strokeWidth="0.7" />
            <path d="M63 44 H71 L67 50Z" fill="#ffd27a" />
            <path d="M62.6 62.3 Q67 56 71.4 62.3Z" fill="#ffd27a" />
            <path d="M67 51 V58" stroke="#ffd27a" strokeWidth="0.5" />
          </Move>
        </>
      );
    },
    burst: { parts: [["page", 10], ["star", 6]], colors: ["#f4f1ff", "#C9B6FF", "#ffd27a"], fx: [{ motion: "spin-back", svg: G.CLOCK, w: 46, c: "#C9B6FF" }] },
  },

  snow_king: {
    art: "snow-king", acc: "#9fe3ff", glass: ["#2f6f9a", "#132c47", "#0a1626"], glassAt: [0.5, 0.3, 0.85],
    Scene: ({ uid }) => (
      <>
        {range(14).map((i) => (
          <Move key={i} kind="fall" d={(3.2 + (i % 4) * 0.6) / 0.24} w={-((i * 0.53) % 4) / 0.24} vars={{ "--y0": `${(i * 37) % 70}px` }}>
            <path d={flakePath(16 + ((i * 29) % 68), 6, i % 3 ? 1.4 : 2.2)} stroke="#fff" strokeWidth="0.55" strokeLinecap="round" opacity={i % 3 ? 0.65 : 0.95} />
          </Move>
        ))}
        <path d="M14 84 Q 30 74 50 80 T 86 82 V100 H14Z" fill="#d9f4ff" opacity="0.85" />
        <path d="M14 84 Q 30 74 50 80 T 86 82" fill="none" stroke="#fff" strokeWidth="0.8" />
        <Move kind="spin" d={37.5} origin="50px 46px">
          <g filter={`url(#${uid}-glow)`}>
            <path d={flakePath(50, 46, 15)} stroke="#e8fbff" strokeWidth="2" strokeLinecap="round" />
            {[0, 60, 120, 180, 240, 300].map((a) => {
              const [x, y] = polar(a - 90, 10, 50, 46);
              const [ax, ay] = polar(a - 60, 3);
              const [bx, by] = polar(a - 120, 3);
              return <path key={a} d={`M${x} ${y}l${ax - 50} ${ay - 50}M${x} ${y}l${bx - 50} ${by - 50}`} stroke="#e8fbff" strokeWidth="1.4" strokeLinecap="round" />;
            })}
            <circle cx="50" cy="46" r="2.4" fill="#fff" />
          </g>
        </Move>
        <Move kind="float" d={11}>
          <path d="M43 27 L44.5 21 L47.5 24.5 L50 19.5 L52.5 24.5 L55.5 21 L57 27 Z" fill={`url(#${uid}-gold)`} stroke="#fff6cc" strokeWidth="0.4" />
          <circle cx="50" cy="25" r="0.9" fill="#9fe3ff" />
        </Move>
        {[16, 24, 33, 67, 76, 84].map((x, i) => <path key={x} d={`M${x - 2} 14 L${x + 2} 14 L${x} ${20 + (i % 3) * 3}Z`} fill="#e8fbff" opacity="0.8" />)}
        {range(9).map((i) => <Glint key={i} x={20 + i * 7.5} y={83 + (i % 2) * 2} r={0.9} w={i * 1.25} />)}
      </>
    ),
    burst: { parts: [["flake", 18], ["dot", 8]], colors: ["#ffffff", "#bdeefa", "#9fe3ff"], fx: [{ motion: "ring", svg: G.FROST, w: 150, c: "#bdeefa" }, { motion: "ring", svg: G.FROST, w: 150, i: 1, c: "#bdeefa", rotate: 30 }] },
  },

  first_egg: {
    art: "first-egg", acc: "#FFB3D9", glass: ["#2f5a3c", "#15281b", "#08110c"],
    Scene: () => (
      <>
        {[[24, 30, "#FFB3D9"], [74, 28, "#B3E5FF"], [30, 50, "#FFF3A6"], [76, 54, "#FFB3D9"]].map(([x, y, c], i) => (
          <g key={i}>
            {[0, 72, 144, 216, 288].map((a) => <circle key={a} cx={polar(a, 1.6, x, y)[0]} cy={polar(a, 1.6, x, y)[1]} r="1.2" fill={c} />)}
            <circle cx={x} cy={y} r="0.9" fill="#ffd27a" />
          </g>
        ))}
        <Glint x={50} y={20} r={1.6} fill="#fff6cc" />
        <path d="M10 84 Q30 76 50 80 T90 80 V100 H10Z" fill="#245a32" />
        <ellipse cx="50" cy="73" rx="18" ry="6.5" fill="#8a5a2b" />
        {range(9).map((i) => <path key={i} d={`M${34 + i * 4} 70 q2 3 ${i % 2 ? 4 : -3} 6`} stroke="#c9944f" strokeWidth="0.7" fill="none" />)}
        <Move kind="wobble" d={17} origin="50px 70px">
          <ellipse cx="50" cy="58" rx="9" ry="11.6" fill="#fff0f6" />
          <polyline points="41.4,55 44,52 47,55 50,52 53,55 56,52 58.6,55" fill="none" stroke="#ff7ab8" strokeWidth="1.4" strokeLinejoin="round" />
          <path d="M41.6 61.5 Q45 59.5 50 61.5 T58.4 61.5" fill="none" stroke="#ffd27a" strokeWidth="1.2" />
          {[[45, 65.6], [50, 66.6], [55, 65.6], [47, 48.6], [53, 48.6]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="0.9" fill="#7ad3ff" />)}
          <ellipse cx="46" cy="52" rx="2" ry="3.4" fill="#ffffff" opacity="0.55" />
        </Move>
        {range(7).map((i) => (
          <Move key={i} kind="sway" d={12 + (i % 3) * 2} w={-i} vars={{ "--a": "6deg" }} origin={`${30 + i * 6.6}px 82px`}>
            <path d={`M${30 + i * 6.6} 82 q${i % 2 ? 1 : -1} -6 ${i % 2 ? 3 : -2} -10`} stroke="#3faa5a" strokeWidth="1.1" fill="none" strokeLinecap="round" />
          </Move>
        ))}
      </>
    ),
    burst: { parts: [["dot", 14], ["confetti", 6]], colors: ["#FFB3D9", "#B3E5FF", "#FFF3A6", "#C8F7C5"], fx: [{ motion: "peek", svg: G.CHICK, w: 28, y: -26, c: "#FFE066" }] },
  },

  sprinter: {
    art: "lightning", acc: "#FFE14D", glass: ["#3d3612", "#1d1a08", "#0b0a04"],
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
  },

  night_owl: {
    art: "owl", acc: "#ffd27a", glass: ["#3b2a6e", "#171034", "#08061a"], glassAt: [0.7, 0.25, 0.9],
    Scene: ({ uid }) => (
      <>
        {range(16).map((i) => <Glint key={i} x={16 + ((i * 41) % 68)} y={14 + ((i * 23) % 40)} r={i % 3 ? 0.7 : 1.1} w={((i * 0.41) % 2.6) / 0.24} d={(2 + (i % 4) * 0.6) / 0.24} />)}
        <Move kind="shoot" d={21}><path d="M20 20 L34 26" stroke={`url(#${uid}-shoot)`} strokeWidth="1.3" strokeLinecap="round" /></Move>
        <Move kind="glow" d={16}>
          <path d="M66 18 A 12 12 0 1 0 74 38 A 10 10 0 1 1 66 18Z" fill="#ffe8a8" filter={`url(#${uid}-glow)`} />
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
  },
};

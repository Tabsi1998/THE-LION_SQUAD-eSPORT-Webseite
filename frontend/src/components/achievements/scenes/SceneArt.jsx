import { useId } from "react";
import { Glint, Move, polar, round, star5 } from "./geometry";

// Erfolge neu, Stufe 3 (#2741): die Ebenen der geheimen Medaille, des legendären Wappens und des Siegels im 100er-Raster -
// wie in der abgenommenen Demo vom 01.12.2026. Das <svg> drumherum baut Badge.jsx, die Bewegung steht in scenes.css und
// läuft nur mit .tls-badge--animate. Keine Rang-Kerben (Fabian, 01.12.2026).

function SharedDefs({ uid, glass, glassAt = [0.4, 0.32, 0.8], metal }) {
  const [cx, cy, r] = glassAt;
  return (
    <defs>
      <linearGradient id={`${uid}-sheen`} x1="0" x2="1">
        <stop offset="0" stopColor="#fff" stopOpacity="0" />
        <stop offset="0.5" stopColor="#fff" stopOpacity="0.55" />
        <stop offset="1" stopColor="#fff" stopOpacity="0" />
      </linearGradient>
      <linearGradient id={`${uid}-shoot`} x1="0" x2="1">
        <stop offset="0" stopColor="#fff" stopOpacity="0" />
        <stop offset="1" stopColor="#fff" />
      </linearGradient>
      <linearGradient id={`${uid}-gold`} x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stopColor="#fff2b8" />
        <stop offset="0.5" stopColor="#e3b23c" />
        <stop offset="1" stopColor="#7a560a" />
      </linearGradient>
      <linearGradient id={`${uid}-rim`} x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stopColor="#FFF0B0" />
        <stop offset="0.45" stopColor="#E3B23C" />
        <stop offset="1" stopColor="#7A560A" />
      </linearGradient>
      {metal && (
        <linearGradient id={`${uid}-em`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={metal[0]} />
          <stop offset="0.5" stopColor={metal[1]} />
          <stop offset="1" stopColor={metal[2]} />
        </linearGradient>
      )}
      {glass && (
        <radialGradient id={`${uid}-glass`} cx={cx} cy={cy} r={r}>
          <stop offset="0" stopColor={glass[0]} />
          <stop offset="0.6" stopColor={glass[1]} />
          <stop offset="1" stopColor={glass[2]} />
        </radialGradient>
      )}
      <radialGradient id={`${uid}-wax`} cx="0.38" cy="0.32" r="0.85">
        <stop offset="0" stopColor="#5b3a8f" />
        <stop offset="0.6" stopColor="#2b1748" />
        <stop offset="1" stopColor="#140a24" />
      </radialGradient>
      <clipPath id={`${uid}-inner`}><circle cx="50" cy="50" r="39" /></clipPath>
      <clipPath id={`${uid}-coin`}><circle cx="50" cy="50" r="46" /></clipPath>
      {/* Weiche Kanten nur an stillen Teilen - ein bewegter Blur rechnet in jedem Bild neu (Review #2739). */}
      <filter id={`${uid}-glow`} x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur stdDeviation="1.6" result="b" />
        <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
      </filter>
      <filter id={`${uid}-soft`} x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3" /></filter>
    </defs>
  );
}

function Sheen({ uid, clip, d = 25, width = 20, opacity = 0.55 }) {
  return (
    <g clipPath={`url(#${uid}-${clip})`}>
      <g transform="rotate(22 50 50)">
        <Move kind="sheen" d={d}><rect x="0" y="-20" width={width} height="140" fill={`url(#${uid}-sheen)`} opacity={opacity} /></Move>
      </g>
    </g>
  );
}

// Runenring der geheimen Medaille: kreist langsam, mit vier Rauten - beim Siegel blass.
function Runes({ dim = false, color = "#c29cff" }) {
  return (
    <>
      <Move kind="spin" d={58} origin="50px 50px">
        <circle cx="50" cy="50" r="48" fill="none" stroke={color} strokeOpacity={dim ? 0.25 : 0.7} strokeWidth="1.2" pathLength="120" strokeDasharray="1 3 5 3 2 6" />
      </Move>
      <Move kind="spin-back" d={92} origin="50px 50px">
        {[0, 90, 180, 270].map((a) => {
          const [x, y] = polar(a, 44.5);
          return <rect key={a} x={x - 1.6} y={y - 1.6} width="3.2" height="3.2" transform={`rotate(45 ${x} ${y})`} fill="#ead6ff" opacity={dim ? 0.3 : 0.9} />;
        })}
      </Move>
    </>
  );
}

/** Geheim, gefunden: Runenring, dunkles Glas mit der Szene, Glanz, zwei Sterne. */
export function SecretMedal({ uid, scene }) {
  const { Scene } = scene;
  return (
    <>
      <SharedDefs uid={uid} glass={scene.glass} glassAt={scene.glassAt} />
      <Runes />
      <circle cx="50" cy="50" r="42" fill="#3a1677" />
      <circle cx="50" cy="50" r="42" fill="none" stroke={scene.acc} strokeWidth="1.1" />
      <circle cx="50" cy="50" r="39" fill={`url(#${uid}-glass)`} />
      <g clipPath={`url(#${uid}-inner)`} data-scene-body>
        <Scene uid={uid} />
      </g>
      <path d="M18 40 A 34 34 0 0 1 82 40" fill="none" stroke="#fff" strokeOpacity="0.22" strokeWidth="1.2" />
      <Sheen uid={uid} clip="inner" d={25} />
      <Glint x={86} y={16} r={6} w={1.7} />
      <Glint x={14} y={78} r={4.5} w={6.7} />
    </>
  );
}

/** Geheim, noch nicht gefunden: violettes Wachssiegel mit Fragezeichen - ohne jeden Hinweis auf den Erfolg. */
export function SealMedal({ uid }) {
  return (
    <>
      <SharedDefs uid={uid} />
      <Runes dim />
      <circle cx="50" cy="50" r="41" fill={`url(#${uid}-wax)`} />
      <path d="M50 9 C 58 10, 62 6, 68 11 C 74 9, 78 15, 83 18 C 88 23, 88 28, 91 33 C 92 40, 89 44, 91 50 C 92 57, 88 62, 89 68 C 86 74, 81 77, 78 82 C 72 86, 67 85, 61 89 C 55 91, 50 88, 44 90 C 38 91, 33 87, 27 86 C 21 82, 18 78, 14 73 C 11 67, 12 62, 9 56 C 8 50, 11 44, 10 38 C 12 31, 16 27, 19 21 C 24 15, 30 14, 35 10 C 40 8, 45 10, 50 9Z" fill="none" stroke="#7d55c2" strokeOpacity="0.55" strokeWidth="1.2" />
      <circle cx="50" cy="50" r="31" fill="none" stroke="#a37ae6" strokeOpacity="0.45" strokeWidth="1" strokeDasharray="2 2" />
      <Move kind="pulse" d={11.7} data-seal-mark>
        <g transform="translate(29 29) scale(1.75)" fill="none" stroke="#d9c2ff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <path d="M8.5 8.5a3.5 3.5 0 1 1 5 3.2c-1 .5-1.5 1.2-1.5 2.3v.5M12 18.5h.01" />
        </g>
      </Move>
    </>
  );
}

// ------------------------------------------------------------------ Negativ & Fun (Teil B)

const PLATE = "M14 18 H80 L88 26 V82 Q88 88 82 88 H18 Q12 88 12 82 V24 Q12 18 18 18Z";
const FIELD = "M18 24 H78 L82 28 V80 H18Z";
const RIVETS = [[16, 22], [84, 30], [16, 84], [84, 84]];

/**
 * Negativ und Fun: keine Medaille, sondern eine verbeulte Blechplakette - schief, mit Klebeband, Nieten und einer Delle,
 * im dunklen Feld (18–82 × 24–80) die eigene Szene. Der Rand trägt die Farbe der Szene (`acc`), ohne Kerben und ohne
 * Strahlen (Fabian, 02.12.2026). Der Schatten ist ein stiller Pfad - kein drop-shadow, denn beim Antippen wackelt die
 * ganze Plakette.
 */
export function PlaqueMedal({ uid, scene }) {
  const { Scene } = scene;
  const [top, bottom] = scene.field || ["#1b1e24", "#0f1114"];
  return (
    <>
      <defs>
        <linearGradient id={`${uid}-tin`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#a3aab3" />
          <stop offset="0.45" stopColor="#5f666f" />
          <stop offset="0.7" stopColor="#7d848e" />
          <stop offset="1" stopColor="#3a3f47" />
        </linearGradient>
        <linearGradient id={`${uid}-field`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={top} />
          <stop offset="1" stopColor={bottom} />
        </linearGradient>
        <clipPath id={`${uid}-plate`}><path d={FIELD} /></clipPath>
      </defs>
      <g transform="rotate(-6 50 50)" data-plaque>
        <path d={PLATE} fill="#000" opacity="0.4" transform="translate(1.6 2.2)" />
        <path d={PLATE} fill={`url(#${uid}-tin)`} stroke={scene.acc} strokeOpacity="0.6" strokeWidth="1.6" />
        <path d="M80 18 L88 26 L81 25Z" fill="#c7ccd3" opacity="0.7" />
        <ellipse cx="30" cy="85" rx="7" ry="1.3" fill="#fff" opacity="0.16" />
        <path d={FIELD} fill={`url(#${uid}-field)`} />
        <g clipPath={`url(#${uid}-plate)`} data-scene-body>
          <Scene uid={uid} />
        </g>
        <path d={FIELD} fill="none" stroke="#000" strokeOpacity="0.45" strokeWidth="0.8" />
        {RIVETS.map(([x, y]) => (
          <g key={`${x}-${y}`}>
            <circle cx={x} cy={y} r="1.7" fill="#7a5a3a" />
            <circle cx={x - 0.5} cy={y - 0.5} r="0.6" fill="#e8c9a0" opacity="0.8" />
          </g>
        ))}
      </g>
      <rect x="6" y="6" width="22" height="8" rx="1" fill="#e8dcb0" opacity="0.88" transform="rotate(-38 17 10)" />
    </>
  );
}

// ------------------------------------------------------------------ Legendär

const OAK = "M-6 0 q1.5 -2.6 3 -1 q1 -2.2 3 -.6 q1.4 -2 3 0 l0 0 q-1.6 2 -3 0 q-1 2.2 -3 .6 q-1.5 2.6 -3 1z";
const PALM = "M-7 0 Q0 -3.4 7 0 Q0 3.4 -7 0Z M-6 0 H6";

function wreathColor(crest, uid) {
  return crest.wreathColor === "gold" ? `url(#${uid}-gold)` : crest.wreathColor;
}

/** Ein Blatt (oder Stern, Ähre …) des Kranzes an (x|y), gedreht um `rot`. */
function WreathLeaf({ kind, x, y, rot, fill }) {
  const at = `translate(${x} ${y}) rotate(${rot})`;
  switch (kind) {
    case "oak":
      return <path transform={at} d={OAK} fill={fill} stroke="#1f3a1a" strokeWidth="0.4" />;
    case "palm":
      return <path transform={at} d={PALM} fill={fill} stroke="#7a560a" strokeWidth="0.4" />;
    case "stars":
      return <polygon points={star5(x, y, 2.6)} fill={fill} stroke="#3a3f6a" strokeWidth="0.3" />;
    case "fir":
      return (
        <g transform={at} stroke={fill} strokeWidth="0.8" strokeLinecap="round">
          <path d="M-6 0 H6" />
          <path d="M-4 0 l-1.4 -2 M-1.5 0 l-1.4 -2 M1 0 l-1.4 -2 M3.5 0 l-1.4 -2 M-4 0 l-1.4 2 M-1.5 0 l-1.4 2 M1 0 l-1.4 2 M3.5 0 l-1.4 2" />
        </g>
      );
    case "ears":
      return (
        <g transform={at} fill={fill} stroke="#7a560a" strokeWidth="0.3">
          {[-4, -1.5, 1, 3.5].map((dx) => <ellipse key={dx} cx={dx} cy="-1.1" rx="1.3" ry="0.8" transform={`rotate(-30 ${dx} -1.1)`} />)}
          {[-3, -0.5, 2].map((dx) => <ellipse key={dx} cx={dx} cy="1.1" rx="1.3" ry="0.8" transform={`rotate(30 ${dx} 1.1)`} />)}
        </g>
      );
    case "vine":
      return (
        <g transform={at}>
          <path d="M-6 0 Q-2 -2 2 0 Q4 1 3 2.6 Q1.6 3.4 1.2 2" fill="none" stroke={fill} strokeWidth="0.8" strokeLinecap="round" />
          <path d="M-2 -1 q-1 -3 2 -3 q0 3 -2 3z" fill={fill} />
        </g>
      );
    case "catkin":
      return (
        <g transform={at}>
          <path d="M-6 0 H6" stroke="#8a5a2b" strokeWidth="0.6" />
          {[-3.5, 0, 3.5].map((dx) => <ellipse key={dx} cx={dx} cy="-1.4" rx="1.6" ry="1.1" fill={fill} />)}
        </g>
      );
    default:
      return <ellipse cx={x} cy={y} rx="5.6" ry="2.3" transform={`rotate(${rot} ${x} ${y})`} fill={fill} stroke="#5a3d05" strokeWidth="0.4" />;
  }
}

function Wreath({ crest, uid }) {
  const fill = wreathColor(crest, uid);
  const step = crest.wreath === "palm" ? 11 : crest.wreath === "stars" ? 17 : 14;
  const leaves = [];
  for (let a = 105; a <= 245; a += step) leaves.push([a, 55]);
  for (let a = 75; a >= -65; a -= step) leaves.push([a, -55]);
  return (
    <g data-wreath={crest.wreath}>
      {leaves.map(([a, turn]) => {
        const [x, y] = polar(a, 43.5);
        return <WreathLeaf key={`${a}${turn}`} kind={crest.wreath} x={x} y={y} rot={a + turn} fill={fill} />;
      })}
    </g>
  );
}

function Flames({ n, len, w, color, d, off }) {
  return Array.from({ length: n }, (_, i) => (
    <g key={i} transform={`rotate(${round((i * 360) / n + off)} 50 50)`}>
      <Move kind="tongue" d={d} w={(i % 5) * 0.55}>
        <path d={`M50 ${8 - len} C ${50 - w} ${8 - len * 0.35}, ${50 - w * 0.8} 8, 50 10 C ${50 + w * 0.8} 8, ${50 + w} ${8 - len * 0.35}, 50 ${8 - len}Z`} fill={color} />
      </Move>
    </g>
  ));
}

const GEM_POINTS = Array.from({ length: 8 }, (_, i) => polar(i * 45 - 112.5, 34));
const PLATE_POINTS = Array.from({ length: 8 }, (_, i) => polar(i * 45 - 112.5, 20).join(",")).join(" ");
const RIM_POINTS = Array.from({ length: 24 }, (_, i) => polar(i * 15 - 90, i % 2 ? 37 : 44).join(",")).join(" ");
const facet = (i) => `50,50 ${GEM_POINTS[i].join(",")} ${GEM_POINTS[(i + 1) % 8].join(",")}`;

/** Nur das Wappen eines legendären Erfolgs - für das Tuch der Banner in der Verleihung. */
export function CrestEmblem({ crest, size = 72 }) {
  const uid = `crest${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const { Emblem } = crest;
  return (
    <svg viewBox="24 20 52 52" width={size} height={size} aria-hidden="true" data-crest-emblem>
      <SharedDefs uid={uid} metal={crest.metal} />
      <Emblem uid={uid} />
    </svg>
  );
}

/** Legendär: Lichtschein (statt Strahlen), drei Lagen Flammen, Kranz, Sternenrand, Edelstein, Wappen, Band mit Zeichen. */
export function LegendMedal({ uid, crest, year, awardYear }) {
  const { Emblem, Mark } = crest;
  // Lichtring je Wappen mit eigenem Muster (Anzahl, Breite der Lichtpunkte) - wie rayN/rayW in der Demo.
  const [rayN, rayW] = crest.rays || [18, 3.5];
  return (
    <>
      <SharedDefs uid={uid} metal={crest.metal} />
      <defs>
        <radialGradient id={`${uid}-halo`}>
          <stop offset="0.6" stopColor={crest.ray} stopOpacity="0.35" />
          <stop offset="1" stopColor={crest.ray} stopOpacity="0" />
        </radialGradient>
      </defs>
      {/* Lichtschein als Verlauf - kein Weichzeichner in einer bewegten Ebene. */}
      <g data-light data-rays={rayN}>
        <Move kind="glow" d={11}><circle cx="50" cy="50" r="60" fill={`url(#${uid}-halo)`} /></Move>
        <Move kind="spin" d={167} origin="50px 50px">
          <circle cx="50" cy="50" r="55" fill="none" stroke={crest.ray} strokeWidth="0.8" strokeOpacity="0.7" pathLength="100" strokeDasharray={`${rayW} ${round((100 / rayN) * 3 - rayW)}`} />
        </Move>
      </g>
      <g data-flames>
        <Flames n={12} len={13} w={5.5} color={crest.flames[0]} d={6.25} off={15} />
        <Flames n={12} len={10} w={4.5} color={crest.flames[1]} d={4.8} off={0} />
        <Flames n={12} len={6} w={3} color={crest.flames[2]} d={3.75} off={7} />
      </g>
      <Wreath crest={crest} uid={uid} />
      <Move kind="spin-back" d={58} origin="50px 50px">
        <polygon points={RIM_POINTS} fill={`url(#${uid}-rim)`} stroke="#fff2b8" strokeOpacity="0.8" strokeWidth="0.6" />
      </Move>
      <circle cx="50" cy="50" r="36" fill={crest.base} stroke="#e3b23c" strokeWidth="1.4" />
      <g data-gem>
        {GEM_POINTS.map((_, i) => <polygon key={i} points={facet(i)} fill={crest.gem[i]} />)}
        <Move kind="warm" d={15}>
          {GEM_POINTS.map((_, i) => <polygon key={i} points={facet(i)} fill={crest.prism[i]} />)}
        </Move>
        {GEM_POINTS.map((_, i) => <Move key={i} kind="facet" d={13} w={i * 1.46}><polygon points={facet(i)} fill="#fff" /></Move>)}
        <polygon points={GEM_POINTS.map((p) => p.join(",")).join(" ")} fill="none" stroke="#ffe8a8" strokeWidth="1" />
        <polygon points={PLATE_POINTS} fill={crest.plate} fillOpacity="0.55" stroke="#ffd27a" strokeOpacity="0.7" strokeWidth="0.7" />
      </g>
      <g clipPath={`url(#${uid}-coin)`}>
        {Array.from({ length: 7 }, (_, i) => (
          <Move key={i} kind="sparkup" d={13} w={i * 1.9} vars={{ "--dx": `${(i % 3 - 1) * 6}px` }}>
            <circle cx={36 + i * 4.5} cy="58" r={i % 2 ? 0.9 : 1.3} fill={crest.flames[2]} />
          </Move>
        ))}
      </g>
      <g data-emblem><Emblem uid={uid} /></g>
      <Sheen uid={uid} clip="coin" d={16.7} width={22} opacity={1} />
      <path d="M18 80 L26 76 L74 76 L82 80 L76 84 L82 88 L70 88 L68 84 L32 84 L30 88 L18 88 L24 84 Z" fill={crest.ribbon} stroke="#e3b23c" strokeWidth="0.7" />
      <g data-mark><Mark year={year} awardYear={awardYear} /></g>
      <Glint x={88} y={12} r={6} />
      <Glint x={12} y={20} r={4.5} w={5} />
      <Glint x={90} y={64} r={4} w={8.3} />
    </>
  );
}

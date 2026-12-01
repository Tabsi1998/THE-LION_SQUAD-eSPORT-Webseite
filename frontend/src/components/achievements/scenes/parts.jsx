import { Move, polar, star5 } from "./geometry";

// Erfolge neu, Stufe 3 (#2741): Bausteine, die mehrere Szenen bzw. Wappen teilen (sets/*.jsx). Nichts hier verrät einen
// bestimmten Erfolg.

export const range = (n) => Array.from({ length: n }, (_, i) => i);

export function Arrow({ x, y, dir, fill }) {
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

/** Ein kleiner Löwe von vorn: Mähne, Gesicht, Ohren, Augen, Nase - ohne Schrift. */
export function Lion({ x, y, s = 1, mane = "#d98b2b", face = "#f2b25a" }) {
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

// ------------------------------------------------------------------ Wappen

export const gold = (uid) => ({ fill: `url(#${uid}-gold)`, stroke: "#5a3d05", strokeWidth: 0.8, strokeLinejoin: "round" });
export const metal = (uid, stroke = "#5a3d05") => ({ fill: `url(#${uid}-em)`, stroke, strokeWidth: 0.8, strokeLinejoin: "round" });

export const GOLD_METAL = ["#fff2b8", "#e3b23c", "#7a560a"];
export const GOLD_WHITE = ["#ffffff", "#fff0b0", "#c99a2a"];
export const SILVER = ["#ffffff", "#c9d3e0", "#6b7684"];
export const IRON = ["#e5e7eb", "#8d949e", "#3a3f47"];

export function Stars3() {
  return [40, 50, 60].map((x, i) => (
    <Move key={x} kind="pulse" d={10} w={i * 1.7}>
      <path d={`M${x} 77.6l1.1 2.3 2.4.3-1.8 1.6.5 2.4-2.2-1.2-2.2 1.2.5-2.4-1.8-1.6 2.4-.3z`} fill="#ffe8a8" />
    </Move>
  ));
}

export function MarkText({ children, size = 6.2 }) {
  return <text x="50" y="83.4" textAnchor="middle" fontFamily="Rajdhani, 'Bahnschrift Condensed', sans-serif" fontWeight="700" fontSize={size} letterSpacing="1.2" fill="#fff2b8">{children}</text>;
}

/** Band mit der Jahreszahl der Saison (#2741) - ohne bekannte Saison ein Stern statt einer erfundenen Zahl. */
export function BandYear({ year }) {
  if (year) return <MarkText>{year}</MarkText>;
  return <polygon points={star5(50, 81.8, 3.2)} fill="#fff2b8" data-band-star />;
}

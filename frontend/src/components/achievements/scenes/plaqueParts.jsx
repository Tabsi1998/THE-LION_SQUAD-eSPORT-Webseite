// Erfolge neu, Stufe 3, Teil B (#2741): Bausteine, die mehrere Szenen der Blechplaketten teilen (sets/*.jsx) - eine kleine
// Figur, ein Auto von der Seite, Bildschirm, Controller, Sprechblase und Schrift. Alles im 100er-Raster, das Feld der
// Plakette reicht von 18–82 × 24–80. Nichts hier verrät einen bestimmten Erfolg.

export const FONT = "Rajdhani, 'Bahnschrift Condensed', sans-serif";
export const SKIN = "#f2c79a";

/** Schrift in der Plakette - fett, mittig. */
export function Txt({ x, y, size = 7, fill = "#fff", anchor = "middle", weight = 700, children, ...rest }) {
  return <text x={x} y={y} textAnchor={anchor} fontFamily={FONT} fontWeight={weight} fontSize={size} fill={fill} {...rest}>{children}</text>;
}

const HATS = {
  band: (c) => <rect x="-3.6" y="-14.2" width="7.2" height="1.6" rx="0.6" fill={c} />,
  helmet: (c) => <path d="M-3.8 -10.6 A3.9 3.9 0 0 1 3.8 -10.6 L4.4 -9.6 H-1 Z" fill={c} />,
  sun: (c) => <><ellipse cx="0" cy="-13.4" rx="5.6" ry="1.2" fill={c} /><path d="M-2.6 -13.6 Q0 -17.2 2.6 -13.6Z" fill={c} /></>,
  cap: (c) => <path d="M-3.2 -12.6 Q0 -16 3.2 -12.6 L5.6 -12.4 L3.2 -12 H-3.2Z" fill={c} />,
};

/**
 * Kleine Figur, Fuß bei (x|y), etwa 18 Einheiten hoch. `arms`: down, up, wave, out, hold. `hat`: band, helmet, sun, cap.
 * `face`: smile, o (staunt), flat.
 */
export function Figure({ x, y, s = 1, shirt = "#4f8fd6", pants = "#2b2f38", skin = SKIN, arms = "down", hat, hatColor = "#ff5a4e", face = "smile", glasses = false, flip = false }) {
  const armPath = {
    down: "M-3 -7 L-4.6 -2.4 M3 -7 L4.6 -2.4",
    up: "M-3 -7 L-5 -11.6 M3 -7 L5 -11.6",
    wave: "M-3 -7 L-4.6 -2.4 M3 -7 L6.2 -10.4",
    out: "M-3 -7 L-7 -6 M3 -7 L7 -6",
    hold: "M-3 -7 L1 -4.6 M3 -7 L5.4 -4.4",
  }[arms];
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -s : s} ${s})`}>
      <path d="M-1.6 -1 L-2.2 0 M1.6 -1 L2.2 0" stroke={pants} strokeWidth="1.6" strokeLinecap="round" />
      <rect x="-2.6" y="-2.6" width="5.2" height="2.6" rx="0.8" fill={pants} />
      <rect x="-3.2" y="-8.4" width="6.4" height="6.2" rx="2" fill={shirt} />
      <path d={armPath} stroke={shirt} strokeWidth="1.5" strokeLinecap="round" />
      <circle cx="0" cy="-11.6" r="3.2" fill={skin} />
      {face === "o" ? <circle cx="0.9" cy="-10.4" r="0.7" fill="#3a2410" />
        : face === "flat" ? <path d="M-0.3 -10.3 H1.7" stroke="#3a2410" strokeWidth="0.6" strokeLinecap="round" />
          : <path d="M-0.2 -10.6 Q0.8 -9.8 1.8 -10.6" stroke="#3a2410" strokeWidth="0.6" fill="none" strokeLinecap="round" />}
      <circle cx="-0.6" cy="-12.2" r="0.5" fill="#3a2410" />
      <circle cx="1.6" cy="-12.2" r="0.5" fill="#3a2410" />
      {glasses && <path d="M-1.6 -12.2 h1.6 M0.8 -12.2 h1.8 M0 -12.2 h0.8" stroke="#e8f4ff" strokeWidth="0.5" />}
      {hat && HATS[hat]?.(hatColor)}
    </g>
  );
}

/** Auto von der Seite, Front rechts, Boden bei (x|y), 28 Einheiten lang. `ghost`: durchsichtig mit gestrichelter Kontur. */
export function Car({ x, y, s = 1, body = "#e5484d", cabin = "#9fd8ff", flip = false, ghost = false }) {
  // Das Geisterauto bleibt auch bei 56 px erkennbar: kräftige gestrichelte Kontur, deutlich sichtbare Fläche.
  const line = ghost ? 1.4 / s : 1;
  const paint = ghost ? { fill: body, fillOpacity: 0.32, stroke: body, strokeWidth: line, strokeDasharray: "2.4 1.4" } : { fill: body };
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -s : s} ${s})`}>
      <path d="M-14 -3 Q-14 -7 -10 -7.4 L-5 -8 L-1.6 -12 H6 L10 -8 Q14 -7.6 14 -4 V-2 H-14Z" {...paint} />
      <path d="M-0.6 -11 H5.6 L8.6 -8 H-3.4Z" fill={ghost ? body : cabin} fillOpacity={ghost ? 0.2 : undefined} stroke={ghost ? body : "none"} strokeWidth={ghost ? line * 0.8 : 0.8} strokeDasharray={ghost ? "1.8 1.2" : undefined} />
      <circle cx="-8" cy="-1.6" r="3.2" fill={ghost ? "none" : "#1b1d22"} stroke={ghost ? body : "#5b616b"} strokeWidth={line} strokeDasharray={ghost ? "1.8 1.2" : undefined} />
      <circle cx="8" cy="-1.6" r="3.2" fill={ghost ? "none" : "#1b1d22"} stroke={ghost ? body : "#5b616b"} strokeWidth={line} strokeDasharray={ghost ? "1.8 1.2" : undefined} />
    </g>
  );
}

/** Bildschirm mit Fuß; (x|y) ist die linke obere Ecke. */
export function Monitor({ x, y, w = 26, h = 17, screen = "#1d3348", frame = "#3a3f47", children }) {
  return (
    <g>
      <rect x={x + w / 2 - 2} y={y + h} width="4" height="4" fill={frame} />
      <rect x={x + w / 2 - 6} y={y + h + 3.4} width="12" height="1.8" rx="0.8" fill={frame} />
      <rect x={x} y={y} width={w} height={h} rx="1.6" fill={frame} />
      <rect x={x + 1.4} y={y + 1.4} width={w - 2.8} height={h - 2.8} rx="0.8" fill={screen} />
      {children}
    </g>
  );
}

/** Controller von vorn, Mitte bei (x|y), etwa 20 Einheiten breit. */
export function Controller({ x, y, s = 1, fill = "#3b4250", light = "#7ad3ff" }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path d="M-10 -3 Q-10 -6 -6.6 -6 H6.6 Q10 -6 10 -3 L11 4 Q11.4 7 8.6 7 Q6.8 7 5.6 4.6 L4.4 3 H-4.4 L-5.6 4.6 Q-6.8 7 -8.6 7 Q-11.4 7 -11 4Z" fill={fill} stroke="#1b1d22" strokeWidth="0.8" />
      <path d="M-7.4 -1 h3.6 M-5.6 -2.8 v3.6" stroke="#cfd5dd" strokeWidth="1.1" strokeLinecap="round" />
      <circle cx="5" cy="-2.2" r="0.95" fill="#ff8f70" />
      <circle cx="7.2" cy="-0.4" r="0.95" fill="#ffd27a" />
      <circle cx="0" cy="-3.6" r="0.8" fill={light} />
    </g>
  );
}

/** Sprechblase; (x|y) ist die linke obere Ecke, der Zipfel zeigt nach unten links bzw. rechts. */
export function Bubble({ x, y, w, h, fill = "#fff6dc", stroke = "#1b1d22", tail = "left", children }) {
  const tx = tail === "left" ? x + 5 : x + w - 5;
  const d = tail === "left" ? 1 : -1;
  return (
    <g>
      <path d={`M${x + 2} ${y} H${x + w - 2} Q${x + w} ${y} ${x + w} ${y + 2} V${y + h - 2} Q${x + w} ${y + h} ${x + w - 2} ${y + h} H${tx + 4 * d} L${tx} ${y + h + 4} L${tx + 0.6 * d} ${y + h} H${x + 2} Q${x} ${y + h} ${x} ${y + h - 2} V${y + 2} Q${x} ${y} ${x + 2} ${y}Z`} fill={fill} stroke={stroke} strokeWidth="0.9" strokeLinejoin="round" />
      {children}
    </g>
  );
}

/** Boden der Szene: eine Linie bzw. Fläche bei y. */
export function Ground({ y = 70, fill = "#262a31", line = "#4a4f57" }) {
  return (
    <>
      <rect x="16" y={y} width="70" height={84 - y} fill={fill} />
      <path d={`M16 ${y} H86`} stroke={line} strokeWidth="1" />
    </>
  );
}

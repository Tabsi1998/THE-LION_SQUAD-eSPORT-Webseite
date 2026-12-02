// Erfolge neu, Stufe 3 (#2741): kleine Bilder für die Ebene beim Antippen (sceneBurst.js) - je Szene eigene, als SVG-Text.
// Sie liegen in einem <i> über der Seite und bewegen sich nur über transform und opacity (scenes.css, .tls-scene-fx--…).

const svg = (viewBox, body) => `<svg viewBox="${viewBox}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${body}</svg>`;

// 8-Bit-Herz mit „+1“ (Konami)
const HEART_PIXELS = ["0110110", "1111111", "1111111", "0111110", "0011100", "0001000"];
export const PIXEL_HEART = svg("0 0 40 30", `${HEART_PIXELS.map((row, y) => [...row].map((on, x) => (on === "1" ? `<rect x="${x * 3 + 2}" y="${y * 3 + 4}" width="3" height="3" fill="#FF6B8A"/>` : "")).join("")).join("")}<text x="31" y="18" font-family="monospace" font-weight="700" font-size="9" fill="#FFE066">+1</text>`);

export const COMPASS = svg("0 0 40 40", `<circle cx="20" cy="20" r="17" fill="#2a1d10" stroke="#FFB86B" stroke-width="2"/><path d="M20 5v4M20 31v4M5 20h4M31 20h4" stroke="#FFB86B" stroke-width="1.6"/><path d="M20 8 L24 20 L20 32 L16 20Z" fill="#fff4dd"/><path d="M20 8 L24 20 L16 20Z" fill="#e0453a"/><circle cx="20" cy="20" r="2" fill="#2a1d10"/>`);

export const PAW = svg("0 0 20 20", `<ellipse cx="10" cy="13" rx="5" ry="4" fill="#FFB86B"/><circle cx="4.5" cy="7.5" r="2" fill="#FFB86B"/><circle cx="8.3" cy="4.6" r="2" fill="#FFB86B"/><circle cx="12" cy="4.6" r="2" fill="#FFB86B"/><circle cx="15.6" cy="7.5" r="2" fill="#FFB86B"/>`);

export const GHOST = svg("0 0 40 46", `<path d="M4 44 V18 A16 16 0 0 1 36 18 V44 L30.5 39 L25 44 L20 39 L15 44 L9.5 39 Z" fill="#f2fff8"/><ellipse cx="14" cy="20" rx="2.6" ry="3.6" fill="#1b0d2e"/><ellipse cx="26" cy="20" rx="2.6" ry="3.6" fill="#1b0d2e"/><ellipse cx="20" cy="30" rx="3" ry="4" fill="#1b0d2e"/>`);

export const RING = (color, width = 2) => svg("0 0 40 40", `<circle cx="20" cy="20" r="18" fill="none" stroke="${color}" stroke-width="${width}"/>`);

export const CLOVER = svg("0 0 40 40", `<g transform="translate(20 20) rotate(45)">${[0, 90, 180, 270].map((a) => `<path transform="rotate(${a})" d="M0 0 C -2 -3 -8 -4 -8 -9 C -8 -13 -3 -14 0 -10 C 3 -14 8 -13 8 -9 C 8 -4 2 -3 0 0Z" fill="#3fae55" stroke="#1d6b31" stroke-width="0.8"/>`).join("")}</g><text x="20" y="24" text-anchor="middle" font-family="sans-serif" font-weight="800" font-size="11" fill="#FFE066">7</text>`);

export const DISPLAY = (text, color) => svg("0 0 80 22", `<rect x="1" y="1" width="78" height="20" rx="3" fill="#071321" stroke="${color}" stroke-width="1.2"/><text x="40" y="16" text-anchor="middle" font-family="monospace" font-weight="700" font-size="13" fill="${color}">${text}</text>`);

export const SPARKLE = (color) => svg("0 0 20 20", `<path d="M10 0L12.2 7.8L20 10L12.2 12.2L10 20L7.8 12.2L0 10L7.8 7.8Z" fill="${color}"/>`);

export const SCOREBOARD = svg("0 0 40 26", `<rect x="1" y="1" width="38" height="24" rx="3" fill="#1b1508" stroke="#FFD27A" stroke-width="1.5"/><text x="20" y="18" text-anchor="middle" font-family="sans-serif" font-weight="800" font-size="13" fill="#FFD27A">2:1</text>`);

export const LAMP_CONE = svg("0 0 90 70", `<defs><linearGradient id="lc" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFE9B0" stop-opacity="0.85"/><stop offset="1" stop-color="#FFC46B" stop-opacity="0"/></linearGradient></defs><path d="M38 6 H52 L84 68 H6 Z" fill="url(#lc)"/><path d="M36 0 H54 L52 8 H38 Z" fill="#3a3f6a"/>`);

export const FLAG = svg("0 0 24 30", `<path d="M4 2 V28" stroke="#5a3d10" stroke-width="2"/><path d="M5 3 H21 L17 8 L21 13 H5 Z" fill="#c0392b"/>`);

export const ROAR = svg("0 0 60 40", `<path d="M10 34 Q30 0 50 34" fill="none" stroke="#FF8A5B" stroke-width="3" stroke-linecap="round"/><path d="M18 34 Q30 12 42 34" fill="none" stroke="#FFD27A" stroke-width="2" stroke-linecap="round"/>`);

export const HOWL = svg("0 0 40 36", `<path d="M6 34 L10 22 Q8 14 14 10 L18 4 L20 10 Q28 10 30 18 L36 20 L30 24 Q28 30 22 34 Z" fill="#F4F1DE"/><circle cx="21" cy="15" r="1.2" fill="#101630"/>`);

export const CLOCK = svg("0 0 40 40", `<circle cx="20" cy="20" r="17" fill="#1c1636" stroke="#C9B6FF" stroke-width="2"/>${Array.from({ length: 12 }, (_, i) => `<path transform="rotate(${i * 30} 20 20)" d="M20 5v3" stroke="#C9B6FF" stroke-width="1.4"/>`).join("")}<path d="M20 20 V9" stroke="#fff" stroke-width="2" stroke-linecap="round"/><path d="M20 20 L27 24" stroke="#ffd27a" stroke-width="2" stroke-linecap="round"/>`);

export const CHICK = svg("0 0 30 26", `<path d="M3 26 L6 14 L10 20 L14 12 L18 20 L22 13 L26 26 Z" fill="#fff0f6" stroke="#ff7ab8" stroke-width="1"/><circle cx="15" cy="11" r="8" fill="#FFE066"/><circle cx="12" cy="9.5" r="1.1" fill="#3a2a10"/><circle cx="18" cy="9.5" r="1.1" fill="#3a2a10"/><path d="M13.5 12.5 L16.5 12.5 L15 14.6Z" fill="#ff9a3c"/>`);

export const STOPWATCH = svg("0 0 34 38", `<rect x="14" y="1" width="6" height="4" rx="1" fill="#FFE14D"/><circle cx="17" cy="21" r="15" fill="#fffbe6" stroke="#FFE14D" stroke-width="3"/><path d="M17 21 V10" stroke="#d6303a" stroke-width="2.2" stroke-linecap="round"/><circle cx="17" cy="21" r="2" fill="#1d1a08"/>`);

export const EYES = svg("0 0 70 26", `<circle cx="13" cy="13" r="12" fill="#ffd27a"/><circle cx="57" cy="13" r="12" fill="#ffd27a"/><circle cx="13" cy="13" r="5" fill="#120c22"/><circle cx="57" cy="13" r="5" fill="#120c22"/>`);

export const FROST = svg("0 0 60 60", `<polygon points="15,4 45,4 58,30 45,56 15,56 2,30" fill="none" stroke="#e8fbff" stroke-width="1.6"/>`);

// ---------------------------------------------------------------- Legendär
export const FLAMERING = svg("0 0 60 60", `<circle cx="30" cy="30" r="24" fill="none" stroke="#ff5a2e" stroke-width="5" stroke-opacity="0.8"/><circle cx="30" cy="30" r="27" fill="none" stroke="#ffd27a" stroke-width="2" stroke-opacity="0.7"/>`);
export const SPROUT = svg("0 0 60 60", `<circle cx="30" cy="30" r="26" fill="none" stroke="#b8ffd9" stroke-width="1.6" stroke-dasharray="4 4"/>`);
export const BEAM = svg("0 0 70 120", `<defs><linearGradient id="bm" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#fff6cc" stop-opacity="0.8"/><stop offset="1" stop-color="#fff6cc" stop-opacity="0"/></linearGradient></defs><path d="M24 120 H46 L70 0 H0 Z" fill="url(#bm)"/>`);
export const CONSTELLATION = svg("0 0 60 40", `<path d="M6 30 L20 12 L34 20 L48 6 L56 22" fill="none" stroke="#d6e4ff" stroke-width="0.8" stroke-opacity="0.7"/>${[[6, 30], [20, 12], [34, 20], [48, 6], [56, 22]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2" fill="#ffffff"/>`).join("")}`);
export const HAMMER = svg("0 0 40 40", `<rect x="6" y="6" width="22" height="10" rx="2" fill="#8d949e" stroke="#3a3f47" stroke-width="1.4"/><rect x="16" y="15" width="4" height="22" rx="1.5" fill="#8a5a2b"/>`);
export const HANDS = svg("0 0 60 30", `<path d="M2 16 L18 10 L28 14 L22 20 L10 22 Z" fill="#e3b23c" stroke="#5a3d05" stroke-width="1"/><path d="M58 16 L42 10 L32 14 L38 20 L50 22 Z" fill="#f5d27a" stroke="#5a3d05" stroke-width="1"/>`);
export const LIVE_WAVE = svg("0 0 40 40", `<circle cx="20" cy="20" r="17" fill="none" stroke="#ff3b5c" stroke-width="2.4"/>`);
export const PENNANT = svg("0 0 30 40", `<path d="M6 2 V38" stroke="#3a2a10" stroke-width="2.4"/><path d="M7 4 H27 L21 11 L27 18 H7 Z" fill="#2fbf71"/>`);
export const FLASK_POP = (color) => svg("0 0 20 20", `<circle cx="10" cy="10" r="8" fill="none" stroke="${color}" stroke-width="1.8"/><circle cx="7" cy="7" r="2" fill="#fff" fill-opacity="0.7"/>`);
export const PACKET = svg("0 0 12 12", `<rect x="1" y="1" width="10" height="10" rx="2" fill="#3fe0d0"/><path d="M3 6 H9" stroke="#063a36" stroke-width="1.4"/>`);
export const SPOTLIGHT = svg("0 0 60 120", `<defs><linearGradient id="sp" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff6cc" stop-opacity="0"/><stop offset="1" stop-color="#fff6cc" stop-opacity="0.75"/></linearGradient></defs><path d="M26 0 H34 L60 120 H0 Z" fill="url(#sp)"/>`);
export const CUP = (color) => svg("0 0 30 34", `<path d="M7 3 H23 V11 A8 8 0 0 1 7 11 Z" fill="${color}" stroke="#5a3d05" stroke-width="1"/><path d="M7 5 H3 A4 4 0 0 0 7 13 M23 5 H27 A4 4 0 0 1 23 13" fill="none" stroke="${color}" stroke-width="1.6"/><rect x="13" y="19" width="4" height="6" fill="${color}"/><rect x="8" y="25" width="14" height="5" rx="1" fill="${color}" stroke="#5a3d05" stroke-width="1"/>`);
export const CHECK_RING = svg("0 0 40 40", `<circle cx="20" cy="20" r="16" fill="none" stroke="#bff6ff" stroke-width="2.4"/><path d="M12 20 L18 26 L29 14" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`);
export const ROCKET = svg("0 0 24 44", `<path d="M12 2 C20 10 20 24 17 32 H7 C4 24 4 10 12 2Z" fill="#f2e9ff" stroke="#7a4bd6" stroke-width="1.2"/><circle cx="12" cy="15" r="3" fill="#7ad3ff" stroke="#7a4bd6" stroke-width="1"/><path d="M7 26 L2 34 L7 32Z M17 26 L22 34 L17 32Z" fill="#ff7ab8"/><path d="M9 33 Q12 43 15 33" fill="#ffd27a"/>`);
export const FIREWORK = (color) => svg("0 0 40 40", `${Array.from({ length: 10 }, (_, i) => `<path transform="rotate(${i * 36} 20 20)" d="M20 9 V3" stroke="${color}" stroke-width="2" stroke-linecap="round"/>`).join("")}<circle cx="20" cy="20" r="2.5" fill="#fff"/>`);
export const CANDLE_STAR = svg("0 0 30 30", `<path d="M15 1 L18.5 11.5 L29 15 L18.5 18.5 L15 29 L11.5 18.5 L1 15 L11.5 11.5Z" fill="#fff2b8"/>`);
export const BAT = svg("0 0 30 14", `<path d="M15 6 q-6 -6 -14 -2 q4 1 5 5 q3 -3 5 -1 q2 -4 4 -6 q2 2 4 6 q2 -2 5 1 q1 -4 5 -5 q-8 -4 -14 2z" fill="#1b0d2e" stroke="#ff9a3c" stroke-width="0.8"/>`);
export const EGG = (color) => svg("0 0 20 26", `<ellipse cx="10" cy="14" rx="8" ry="11" fill="${color}" stroke="#ffffff" stroke-opacity="0.6" stroke-width="1"/><path d="M3 14 L6 11 L9 14 L12 11 L15 14 L17 12" fill="none" stroke="#ffffff" stroke-width="1.2"/>`);

// ---------------------------------------------------------------- Blechplaketten (Teil B)
// Sprechblasen, Ausrufe und kleine Dinge, die beim Antippen einer Plakette aus ihr herauskommen. Texte sind Geräusche und
// Ausrufe - nie Code oder Name eines Erfolgs.
const FONT = "Rajdhani, 'Bahnschrift Condensed', sans-serif";

/** Ein eigenes kleines Bild einer Szene als SVG-Text (viewBox, Inhalt). */
export const glyph = svg;

/** Sprechblase mit Text (dunkle Schrift auf hellem Grund, über 4,5 : 1). `tail` links oder rechts unten. */
export const SAY = (text, { bg = "#fff6dc", fg = "#1b1d22", line = "#1b1d22", tail = "left", size = 12 } = {}) => {
  const w = Math.round(16 + String(text).length * size * 0.58);
  const tx = tail === "left" ? 10 : w - 10;
  const dir = tail === "left" ? 1 : -1;
  return svg(`0 0 ${w + 2} 30`, `<path d="M3 1 H${w - 1} Q${w + 1} 1 ${w + 1} 3 V19 Q${w + 1} 21 ${w - 1} 21 H${tx + 7 * dir} L${tx} 28 L${tx + 1 * dir} 21 H3 Q1 21 1 19 V3 Q1 1 3 1Z" fill="${bg}" stroke="${line}" stroke-width="1.4" stroke-linejoin="round"/><text x="${(w + 2) / 2}" y="15.4" text-anchor="middle" font-family="${FONT}" font-weight="700" font-size="${size}" fill="${fg}">${text}</text>`);
};

/** Comic-Ausruf mit Kontur (BONK!, Tock!, Puh …). */
export const BANG = (text, color = "#ffd27a", line = "#3a1a05", size = 18) => {
  const w = Math.round(10 + String(text).length * size * 0.62);
  return svg(`0 0 ${w} ${size + 8}`, `<text x="${w / 2}" y="${size + 2}" text-anchor="middle" font-family="${FONT}" font-weight="800" font-size="${size}" fill="${color}" stroke="${line}" stroke-width="2.6" paint-order="stroke" stroke-linejoin="round">${text}</text>`);
};

/** Ein Wölkchen (Staub, Dampf, Rauch). */
export const PUFF = (color = "#c9ced6", edge = "#7b818b") => svg("0 0 40 26", `<path d="M8 22 Q2 22 3 16 Q3 10 10 11 Q11 4 19 5 Q26 3 28 10 Q36 9 37 16 Q38 22 31 22Z" fill="${color}" stroke="${edge}" stroke-width="1.2"/>`);

/** Zwei Notenzeichen. */
export const NOTES = (color) => svg("0 0 30 30", `<path d="M10 22 V6 L24 3 V19" fill="none" stroke="${color}" stroke-width="2"/><ellipse cx="7.5" cy="22.5" rx="3.6" ry="2.8" fill="${color}"/><ellipse cx="21.5" cy="19.5" rx="3.6" ry="2.8" fill="${color}"/>`);

/** Großes Zeichen in einem Kreis (?, !, §). */
export const MARK = (text, color, ring = color) => svg("0 0 40 40", `<circle cx="20" cy="20" r="17" fill="#15171b" stroke="${ring}" stroke-width="2.4"/><text x="20" y="28" text-anchor="middle" font-family="${FONT}" font-weight="800" font-size="24" fill="${color}">${text}</text>`);

// Erfolge neu, Stufe 3 (#2741): kleine Bausteine für die Szenen und Wappen - alles im 100er-Raster der Medaille.

/** Punkt auf einem Kreis um (cx|cy): Winkel in Grad, 0° rechts, im Uhrzeigersinn. Auf zwei Stellen gerundet. */
export function polar(deg, r, cx = 50, cy = 50) {
  const rad = (deg * Math.PI) / 180;
  return [round(cx + r * Math.cos(rad)), round(cy + r * Math.sin(rad))];
}

export function round(value) {
  return Math.round(value * 100) / 100;
}

/** Vierzackiger Funkelstern als Pfad. */
export function starPath(x, y, r) {
  const k = r * 0.22;
  return `M${x} ${y - r}L${x + k} ${y - k}L${x + r} ${y}L${x + k} ${y + k}L${x} ${y + r}L${x - k} ${y + k}L${x - r} ${y}L${x - k} ${y - k}Z`;
}

/** Fünfzackiger Stern (Spitze oben) als Punkte für <polygon>. */
export function star5(x, y, r, inner = 0.45) {
  return Array.from({ length: 10 }, (_, i) => polar(i * 36 - 90, i % 2 ? r * inner : r, x, y).join(",")).join(" ");
}

/** Schneeflocke aus drei Strichen. */
export function flakePath(x, y, r) {
  const a = round(r * 0.87);
  const b = round(r / 2);
  return `M${x} ${y - r}V${y + r}M${x - a} ${y - b}L${x + a} ${y + b}M${x - a} ${y + b}L${x + a} ${y - b}`;
}

/**
 * Ein bewegtes Element: `kind` wählt die Bewegung aus scenes.css (tls-sc-…), `d` die Dauer und `w` die Verzögerung als
 * Vielfache von --tls-motion-mid, `origin` den Drehpunkt im 100er-Raster (dann um diesen Punkt statt um die eigene Mitte).
 * Ein Element mit eigenem `transform`-Attribut wird hier hineingelegt - die Animation würde es sonst überschreiben.
 */
export function Move({ kind, d, w, origin, vars, className = "", children, ...rest }) {
  const style = { ...(d != null ? { "--d": d } : {}), ...(w != null ? { "--w": w } : {}), ...(vars || {}) };
  if (origin) style.transformOrigin = origin;
  return (
    <g className={`tls-sc tls-sc-${kind}${origin ? " tls-sc--vb" : ""}${className ? ` ${className}` : ""}`} style={style} {...rest}>
      {children}
    </g>
  );
}

/**
 * Ein Teil, das beim Antippen der Plakette (Teil B, #2741) einmal etwas tut: `kind` wählt die Bewegung aus scenes.css
 * (tls-tp-…), `w` die Verzögerung als Vielfaches von --tls-motion-fast, `origin` den Drehpunkt im 100er-Raster. Es läuft
 * nur, solange sceneBurst.js die Medaille als angetippt markiert (data-tapped) - nie bei „Bewegung reduzieren“.
 * Teile mit `kind="show"` stehen in Ruhe unsichtbar da und tauchen nur beim Antippen auf.
 */
export function Tap({ kind, w, origin, vars, children, ...rest }) {
  const style = { ...(w != null ? { "--tw": w } : {}), ...(vars || {}) };
  if (origin) style.transformOrigin = origin;
  return (
    <g className={`tls-tp tls-tp-${kind}${origin ? " tls-sc--vb" : ""}`} style={style} {...rest}>
      {children}
    </g>
  );
}

/** Funkelnder Stern am Rand (wie bei Gold): steht ohne Bewegung halb hell da. */
export function Glint({ x, y, r, w = 0, d = 11, fill = "#fff" }) {
  return (
    <Move kind="twinkle" d={d} w={w}>
      <path d={starPath(x, y, r)} fill={fill} />
    </Move>
  );
}

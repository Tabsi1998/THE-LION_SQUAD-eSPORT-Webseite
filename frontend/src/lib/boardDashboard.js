// Vorstands-Dashboard (#1694): kleine, reine Helfer für die Seite - Beträge, Kurvenpunkte, Veränderung zum Vorjahr.
// Die Zahlen selbst rechnet der Server (backend/services/board_dashboard.py); hier wird nur geschrieben und gezeichnet.

// Tausender mit Punkt wie im PDF („1.250“) - `toLocaleString("de-AT")` schreibt je nach ICU ein schmales Leerzeichen.
function grouped(value) {
  return String(Math.trunc(Math.abs(value))).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

/** Cent als Euro-Text wie im PDF: „1.250,25 €“, mit `sign` auch „+950,00 €“; negativ mit echtem Minus. */
export function formatEuro(cents, { sign = false } = {}) {
  if (cents === null || cents === undefined || !Number.isFinite(Number(cents))) return "–";
  const value = Math.abs(Math.round(Number(cents)));
  const text = `${grouped(Math.floor(value / 100))},${String(value % 100).padStart(2, "0")} €`;
  if (Number(cents) < 0) return `−${text}`;
  return sign && Number(cents) > 0 ? `+${text}` : text;
}

/** Stunden mit höchstens einer Nachkommastelle, deutsch geschrieben („4“, „2,5“). */
export function formatHours(hours) {
  const value = Math.round((Number(hours) || 0) * 10) / 10;
  return Number.isInteger(value) ? grouped(value) : `${grouped(value)},${Math.round(Math.abs(value) * 10) % 10}`;
}

/** Die Veränderung zum Vorjahr als Text („+3 zum Vorjahr“) - ohne Vorjahr oder ohne Änderung leer. */
export function deltaText(trend, key) {
  if (!Array.isArray(trend) || trend.length < 2) return "";
  const diff = Number(trend[trend.length - 1][key]) - Number(trend[trend.length - 2][key]);
  if (!Number.isFinite(diff) || diff === 0) return "";
  const rounded = Math.round(diff * 10) / 10;
  const text = Number.isInteger(rounded) ? grouped(rounded) : formatHours(Math.abs(rounded));
  return `${rounded > 0 ? "+" : "−"}${text} zum Vorjahr`;
}

/**
 * Punkte einer Kurve in einem Feld `width` × `height` mit `pad` Rand: x gleichmäßig über die Jahre, y von 0 bis zum
 * größten Wert (eine Achse ab null - kleine Schwankungen sehen nicht wie Einbrüche aus). Ein einzelnes Jahr steht mittig.
 */
export function trendPoints(values, { width = 240, height = 72, pad = 6 } = {}) {
  const list = (values || []).map((value) => Math.max(0, Number(value) || 0));
  if (!list.length) return [];
  const top = Math.max(...list) || 1;
  const step = list.length > 1 ? (width - pad * 2) / (list.length - 1) : 0;
  return list.map((value, index) => ({
    x: list.length > 1 ? pad + index * step : width / 2,
    y: height - pad - (value / top) * (height - pad * 2),
    value,
  }));
}

/** Der Pfad für `<path d>` aus den Punkten. */
export function trendPath(points) {
  return points.map((point, index) => `${index ? "L" : "M"}${point.x.toFixed(1)} ${point.y.toFixed(1)}`).join(" ");
}

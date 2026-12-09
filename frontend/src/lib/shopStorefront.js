// Shop-Seiten (#1712): Farbe und Größe wählen, die passende Variante finden und eine Position in den Warenkorb legen.
// Preise und Sichtbarkeit bestimmt der Server (GET /api/shop/products…); hier wird nie ein Preis gerechnet.

/** Die Farben einer Produktseite in der Reihenfolge der Varianten - je Farbe einmal, mit Farbcode. */
export function colorsOf(variants) {
  const out = [];
  for (const row of variants || []) {
    if (!row.color || out.some((entry) => entry.color === row.color)) continue;
    out.push({ color: row.color, label: row.color_label || row.color, code: row.color_code || null,
      orderable: (variants || []).some((other) => other.color === row.color && other.orderable) });
  }
  return out;
}

/** Die Größen einer Farbe (ohne Farben: alle) - je Größe einmal, mit „bestellbar“. */
export function sizesOf(variants, color) {
  const out = [];
  for (const row of variants || []) {
    if (!row.size || (color && row.color !== color)) continue;
    const known = out.find((entry) => entry.size === row.size);
    if (known) { known.orderable = known.orderable || row.orderable; continue; }
    out.push({ size: row.size, label: row.size_label || row.size, orderable: Boolean(row.orderable) });
  }
  return out;
}

/** Die Variante zu Farbe und Größe - fehlt eine Achse beim Produkt, zählt sie nicht. */
export function pickVariant(variants, { color, size } = {}) {
  return (variants || []).find((row) => (!row.color || row.color === color) && (!row.size || row.size === size)) || null;
}

/** Was die Seite anfangs wählt: die erste bestellbare Variante, sonst die erste. */
export function initialChoice(variants) {
  const first = (variants || []).find((row) => row.orderable) || (variants || [])[0];
  return first ? { color: first.color || null, size: first.size || null } : { color: null, size: null };
}

/** Eine andere Farbe: die Größe bleibt, wenn es sie dort gibt, sonst die erste bestellbare Größe der Farbe. */
export function chooseColor(variants, choice, color) {
  const sizes = sizesOf(variants, color);
  const keep = sizes.find((entry) => entry.size === choice.size && entry.orderable);
  const next = keep || sizes.find((entry) => entry.orderable) || sizes[0];
  return { color, size: next ? next.size : null };
}

/**
 * Die Positionen für PUT /api/shop/cart: der bisherige Warenkorb plus die neue Position. Dieselbe Variante mit demselben
 * Gamertag zählt zusammen (höchstens `max`). Nur, was der Server annimmt: Variante, Menge, Gamertag.
 */
export function cartWithLine(items, line, max = 20) {
  const gamertag = (line.gamertag || "").trim() || null;
  const rows = (items || []).map((row) => ({ variant_id: row.variant_id, quantity: row.quantity, gamertag: row.gamertag || null }));
  const same = rows.find((row) => row.variant_id === line.variant_id && row.gamertag === gamertag);
  if (same) same.quantity = Math.min(max, same.quantity + line.quantity);
  else rows.push({ variant_id: line.variant_id, quantity: Math.min(max, line.quantity), gamertag });
  return rows;
}

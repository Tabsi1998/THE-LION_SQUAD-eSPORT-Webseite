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

// ---------------------------------------------------------------- Rest von #1712

/** Ein Maß in cm, wie es in der Größentabelle steht: deutsches Komma, ohne „,0“; leer heißt „–“. */
export function cmText(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "–";
  return String(Math.round(Number(value) * 10) / 10).replace(".", ",");
}

/**
 * Die Größentabelle für die Seite (Maße aus dem Admin, in cm). Die gewählte Größe ist markiert - verglichen mit Kennung
 * und Anzeigename der Größe, ohne Groß- und Kleinschreibung. Ohne Maße oder Zeilen: `null`.
 */
export function sizeChartView(chart, selected = null) {
  if (!chart || !chart.measures?.length || !chart.rows?.length) return null;
  const wanted = (selected ? [selected.size, selected.label] : []).filter(Boolean).map((value) => String(value).toLowerCase());
  return {
    measures: chart.measures,
    note: chart.note || "",
    rows: chart.rows.map((row) => ({
      size: row.size,
      cells: chart.measures.map((_, index) => cmText(row.values?.[index])),
      selected: wanted.includes(String(row.size).toLowerCase()),
    })),
  };
}

/** Muss der Käufer das Druckbild bestätigen? Sobald ein eigener Gamertag auf einer Fläche mit Gamertag steht. */
export function needsPrintConfirmation(areas, gamertag) {
  return Boolean((gamertag || "").trim()) && (areas || []).some((area) => area.gamertag);
}

/** Was die Bestätigung trägt: Fläche, Farbe und Text. Ändert sich eins davon, gilt sie nicht mehr. */
export function printConfirmationKey(areas, color, gamertag) {
  return JSON.stringify([(areas || []).map((area) => area.key), color || null, (gamertag || "").trim()]);
}

/** Schlüssel für den Vorschau-Speicher im Browser. `stamp` kommt vom Server und ändert sich mit Konto, Produktstand und
 * gedruckter Vereinsnummer (#3133) - so kommt nach Kontowechsel oder Produktänderung kein altes Bild. */
export function previewCacheKey({ slug, area, color, gamertag, stamp }) {
  return JSON.stringify([stamp || null, slug, area, color || null, (gamertag || "").trim()]);
}

/** Die Fehlermeldung einer Bild-Antwort (`responseType: "blob"`): der JSON-Text `detail` des Servers, sonst `fallback`. */
export async function blobErrorText(error, fallback) {
  const data = error?.response?.data;
  if (data && typeof data.text === "function") {
    try {
      const detail = JSON.parse(await data.text())?.detail;
      if (typeof detail === "string" && detail) return detail;
    } catch {
      // kein JSON - der feste Satz reicht
    }
  }
  if (error?.response?.status === 429) return "Zu viele Vorschauen hintereinander. Bitte kurz warten.";
  return fallback;
}

/** Ein Produkttitel mit einem langen Wort („Vereinsmitgliedershirt“, #3100) kommt eine Schriftstufe kleiner, damit das
 * Wort nicht mitten drin umbricht. Ab 14 Buchstaben in einem Wort. */
export function hasLongWord(title, limit = 14) {
  return String(title || "").split(/[\s/-]+/).some((word) => word.length >= limit);
}

// ---------------------------------------------------------------- Übersicht und Galerie nach dem Entwurf (#3100)

const MEMBERS_FILTER = { key: "members", label: "Nur Mitglieder" };

/** Die Filter-Chips: „Alle“, je vorhandener Art einer (Reihenfolge wie im Shop), „Nur Mitglieder“ nur, wenn es
 * Mitglieder- und andere Produkte gibt. Mit nur einer Art und ohne Mitgliederfilter: keine Chips. */
export function filterChips(products) {
  const kinds = [];
  for (const row of products || []) {
    if (row.category?.key && !kinds.some((entry) => entry.key === row.category.key)) kinds.push({ key: row.category.key, label: row.category.label });
  }
  const members = (products || []).some((row) => row.members_only) && (products || []).some((row) => !row.members_only);
  const chips = [...(kinds.length > 1 ? kinds : []), ...(members ? [MEMBERS_FILTER] : [])];
  return chips.length ? [{ key: "all", label: "Alle" }, ...chips] : [];
}

export function filterProducts(products, filter) {
  if (!filter || filter === "all") return products || [];
  if (filter === MEMBERS_FILTER.key) return (products || []).filter((row) => row.members_only);
  return (products || []).filter((row) => row.category?.key === filter);
}

export const SORTS = [
  { key: "popular", label: "Beliebt" },
  { key: "price-asc", label: "Preis aufsteigend" },
  { key: "price-desc", label: "Preis absteigend" },
  { key: "name", label: "Name" },
];

/** Sortieren - „Beliebt“ ist die Reihenfolge aus der Produktverwaltung. Ohne Preis ganz hinten. */
export function sortProducts(products, sort) {
  const rows = [...(products || [])];
  const price = (row) => (Number.isInteger(row.price_from_cents) ? row.price_from_cents : null);
  if (sort === "name") return rows.sort((a, b) => String(a.title).localeCompare(String(b.title), "de"));
  if (sort === "price-asc" || sort === "price-desc") {
    const sign = sort === "price-asc" ? 1 : -1;
    return rows.sort((a, b) => {
      if (price(a) === null || price(b) === null) return (price(a) === null) - (price(b) === null);
      return sign * (price(a) - price(b));
    });
  }
  return rows;
}

/** Höchstens zwei Abzeichen: „Nur Mitglieder“ (Gold), dann „Name + Nummer“ bzw. „Mit Gamertag“ (Schwarz). */
export function badgesOf(product) {
  const badges = [];
  if (product?.members_only) badges.push({ key: "members", label: "Nur Mitglieder", tone: "honor" });
  const { gamertag, number } = product?.personalization || {};
  if (gamertag && number) badges.push({ key: "name-number", label: "Name + Nummer", tone: "dark" });
  else if (gamertag) badges.push({ key: "gamertag", label: "Mit Gamertag", tone: "dark" });
  else if (number) badges.push({ key: "number", label: "Mit Nummer", tone: "dark" });
  return badges.slice(0, 2);
}

/** Heller Studio-Grund hinter Produktbildern, damit dunkle Shirts wie Shop-Fotos wirken (Entwurf: #EDEDF0 → #D6D6DC). */
export const STUDIO = "radial-gradient(120% 90% at 50% 35%, #EDEDF0 0%, #D6D6DC 100%)";

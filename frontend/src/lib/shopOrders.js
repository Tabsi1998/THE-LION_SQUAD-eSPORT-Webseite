// Bestellübersicht des Shops (#1723): Filter als Abfrage und Name der CSV-Datei. Die Auswahl selbst trifft der Server.

export const FILTER_KEYS = ["quick", "status", "from", "to", "buyer_kind", "product", "source"];

// Nur gesetzte Filter - leere Felder fragen nichts ab.
export function orderParams(filters = {}) {
  const params = {};
  for (const key of FILTER_KEYS) {
    const value = String(filters[key] ?? "").trim();
    if (value) params[key] = value;
  }
  return params;
}

// Filter aus der Adresse (?quick=release aus der Startseite) - unbekannte Schlüssel fallen weg.
export function filtersFromSearch(search) {
  const query = new URLSearchParams(search || "");
  return Object.fromEntries(FILTER_KEYS.map((key) => [key, query.get(key) || ""]));
}

export function periodBackwards(filters = {}) {
  return !!filters.from && !!filters.to && filters.from > filters.to;
}

export function exportFilename(today, filters = {}) {
  const period = [filters.from, filters.to].filter(Boolean).join("-bis-");
  return `shop-bestellungen-${period || today}.csv`;
}

// Die Zahl der Aufgaben für die Startseite: was Finanzen anfassen muss.
export function openTasks(counts) {
  if (!counts) return 0;
  return ["release", "failed", "review", "held"].reduce((sum, key) => sum + Number(counts[key] || 0), 0);
}

// Der erste Schnellfilter mit Inhalt - in dieser Reihenfolge der Dringlichkeit.
export function firstQuick(counts) {
  if (!counts) return "";
  return ["held", "failed", "review", "release"].find((key) => Number(counts[key] || 0) > 0) || "";
}

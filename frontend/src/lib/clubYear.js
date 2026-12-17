// Vereinsjahr in Zahlen (#1959): Schalter, Folien der Beamer-Ansicht und Tasten - ohne React, damit es sich testen lässt.
// Das Dokument kommt fertig vom Server (services/club_year.py) - Verwaltung, Beamer, öffentliche Seite und PDF zeigen dieselben
// Abschnitte; hier wird nichts gezählt.

/** Abschnitt ein- oder ausschalten; die Reihenfolge bleibt die der Liste `order`. */
export function toggleHidden(hidden, key, shown, order = []) {
  const next = new Set(hidden || []);
  if (shown) next.delete(key);
  else next.add(key);
  const known = order.length ? order : [...next];
  return known.filter((item) => next.has(item));
}

/** Was gespeichert wird: nur die Auswahl, keine Zahl. */
export function settingsBody(settings) {
  return { intro: String(settings?.intro || ""), hidden: [...(settings?.hidden || [])], public: Boolean(settings?.public) };
}

/** Die Folien der Beamer-Ansicht: zuerst der Titel (Jahr und Einleitung), dann je Abschnitt eine, am Ende der Dank. */
export function slidesOf(doc) {
  if (!doc) return [];
  return [
    { kind: "title", key: "title" },
    ...(doc.sections || []).map((section) => ({ kind: "section", key: section.key, section })),
    { kind: "end", key: "end" },
  ];
}

/** Nächste Folie für eine Taste - Pfeile, Leertaste, Bild auf/ab, Pos1, Ende; sonst `null`. Am Rand bleibt es stehen. */
export function slideForKey(key, index, count) {
  const last = Math.max(0, count - 1);
  switch (key) {
    case "ArrowRight":
    case "ArrowDown":
    case "PageDown":
    case " ":
      return Math.min(last, index + 1);
    case "ArrowLeft":
    case "ArrowUp":
    case "PageUp":
      return Math.max(0, index - 1);
    case "Home":
      return 0;
    case "End":
      return last;
    default:
      return null;
  }
}

/** Die Einleitung in Absätze - leere fallen weg. */
export function introParagraphs(text) {
  return String(text || "").split("\n").map((part) => part.trim()).filter(Boolean);
}

/** Ganze Zahlen mit Tausenderpunkt („1.615“) - genau wie im PDF, damit Seite, Beamer und PDF dieselbe Zahl schreiben. */
export function formatYearCount(value) {
  return String(Math.trunc(Number(value) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

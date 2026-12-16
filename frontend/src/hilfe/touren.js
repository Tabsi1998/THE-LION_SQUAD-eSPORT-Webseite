import touren from "./touren.json";

// Geführte Tour „Zeig mir wie“ (#2296): hebt auf der echten Seite Schritt für Schritt die richtige Stelle hervor und
// erklärt sie. Eine Tour ist nur eine Liste von Schritt-Ids aus den FAQ-Themen (./themen) mit einem Ziel auf der Seite
// (data-testid). Die Texte selbst kommen aus den Themen - dieselben wie in der FAQ. Ohne Ziel (z. B. ein Fenster, das
// erst später aufgeht) steht der Schritt als Karte in der Mitte. Diese Datei hängt am Knopf und bleibt deshalb klein;
// die Texte und die Tour-Ebene lädt erst der Klick (TourOverlay.jsx).

export const TOUREN = touren;
export const TOUREN_GESEHEN_KEY = "tls-touren-gesehen";

export function tour(id) {
  return TOUREN[id] || null;
}

function gesehenListe(storage) {
  try {
    const list = JSON.parse(storage?.getItem(TOUREN_GESEHEN_KEY) || "[]");
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

const browserStorage = () => (typeof window === "undefined" ? null : window.localStorage);

/** Hat dieser Browser die Tour schon gesehen? Ohne Browser-Speicher: nein. */
export function tourGesehen(id, storage = browserStorage()) {
  return gesehenListe(storage).includes(id);
}

/** Merkt sich die Tour als gesehen - ohne Browser-Speicher still nichts. */
export function merkeTour(id, storage = browserStorage()) {
  try {
    const list = gesehenListe(storage);
    if (!list.includes(id)) storage?.setItem(TOUREN_GESEHEN_KEY, JSON.stringify([...list, id]));
  } catch {
    // Privater Modus oder voller Speicher: Die Tour geht trotzdem, nur der Punkt bleibt.
  }
}

/** Die Schritte einer Tour mit Titel, Text und Hinweis aus dem FAQ-Thema. Unbekannte Schritte fallen weg. */
export function tourSchritte(tourDef, thema) {
  const schritte = new Map((thema?.abschnitte || []).flatMap((abschnitt) => abschnitt.schritte.map((schritt) => [schritt.id, schritt])));
  return (tourDef?.schritte || []).flatMap(({ schritt, ziel }) => {
    const text = schritte.get(schritt);
    return text ? [{ id: schritt, titel: text.titel, text: text.text, hinweis: text.hinweis || null, ziel: ziel || null }] : [];
  });
}

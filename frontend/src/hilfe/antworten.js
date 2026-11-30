import fragen from "./fragen.json";
import { fragePfad } from "./pfade";
import { punkte } from "@/lib/searchMatch";

// Antworten in der Suche (#1237): die öffentlichen Fragen der FAQ (nur `sichtbar_fuer: alle`) sucht die Website selbst -
// der Server kennt fragen.json nicht. Geschützte Antworten liefert GET /api/search nach Rechteprüfung dazu (Art „faq“).
// Diese Datei lädt die Suche erst beim Öffnen nach, damit der Start der Website die Fragen nicht mitlädt.

/** Treffer wie die des Servers: `{ kind: "faq", title, url, subtitle, id }`, beste zuerst, Frage zählt mehr als Antwort. */
export function sucheAntworten(anfrage, { limit = 3, liste = fragen } = {}) {
  return liste
    .filter((frage) => frage.sichtbar_fuer === "alle")
    .map((frage, index) => ({ frage, index, wert: punkte(anfrage, frage.frage, frage.antwort) }))
    .filter((treffer) => treffer.wert > 0)
    .sort((a, b) => b.wert - a.wert || a.index - b.index)
    .slice(0, limit)
    .map(({ frage }) => ({ kind: "faq", id: frage.id, title: frage.frage, url: fragePfad(frage.id), subtitle: frage.antwort }));
}

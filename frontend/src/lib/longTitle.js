// Lange Titel (#1314): Titel werden nie mit „…“ gekürzt. Sie dürfen zwei Zeilen haben; ist ein Titel länger, kommt er
// eine Schriftstufe kleiner und steht trotzdem ganz da (Umbruch an Wortgrenzen, `.tls-wrap` in index.css). Ab 70 Zeichen
// füllt ein Titel in einer großen Karte am Handy mehr als zwei Zeilen.

export const LONG_TITLE = 70;

export function isLongTitle(title, limit = LONG_TITLE) {
  return String(title || "").trim().length >= limit;
}

// Seitentitel (tls-type-title, Unbounded) neben dem Teilen-Knopf: am Handy (390 px) passen gut 14 Zeichen in eine
// Zeile. Ab 30 Zeichen wären es mehr als zwei Zeilen - dann eine Stufe kleiner (`tls-title--long`: auf jeder Breite
// 0,82 des normalen Seitentitels, index.css).
export const LONG_PAGE_TITLE = 30;

/** Die Klassen für einen Seitentitel: Umbruch nur an Wortgrenzen, ein langer Titel eine Stufe kleiner. */
export function pageTitleClass(title) {
  return isLongTitle(title, LONG_PAGE_TITLE) ? "tls-wrap tls-wrap--title tls-title--long" : "tls-wrap tls-wrap--title";
}

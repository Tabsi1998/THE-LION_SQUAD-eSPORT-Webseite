// Namen im Kopf (#1218): Spieler- und Vereinsprofil und das Dashboard zeigen den Namen ganz. Ab 16 Zeichen gilt ein
// Name als lang und kommt eine Schriftstufe kleiner; reicht das nicht, bricht er in eine weitere Zeile um - nie mit „…“
// (#1314, Regel `.tls-head-name` in index.css).

export const LONG_HEAD_NAME = 16;

export function isLongHeadName(name) {
  return String(name || "").trim().length >= LONG_HEAD_NAME;
}

/** Die Klassen für den Namen im Kopf: immer `tls-head-name`, bei langen Namen dazu die kleinere Stufe. */
export function headNameClass(name) {
  return isLongHeadName(name) ? "tls-head-name tls-head-name--long" : "tls-head-name";
}

// Namen in Karten und Zeilen (#1314, Stufe 2): Umbruch an Leerzeichen und am eigenen Bindestrich, ohne Silbentrennung
// im Namen („Fitz-gerald“, `tls-wrap--name`). Hat ein Name ein Wort ab 13 Zeichen („Weltmeisterschaftsqualifikant“),
// passt es in einer schmalen Spalte allein nicht in die Zeile - dann trennt der Browser es mit Trennstrich (`tls-wrap`)
// statt es mitten im Wort zu zerreißen. Nach `_`, `.` und `@` darf ein Name ohnehin umbrechen (<BreakableName>,
// lib/breakableName.js) - dort zählen die Teile als Wörter („xX_Nebelwolf_Xx.Rudel“ ist kein langes Wort).
export const LONG_NAME_WORD = 13;

/** Die Umbruch-Klassen für einen Namen in einer Karte oder Zeile. */
export function nameWrapClass(name) {
  const longWord = String(name || "").split(/[\s\-–—/·_.@]+/).some((word) => word.length >= LONG_NAME_WORD);
  return longWord ? "tls-wrap" : "tls-wrap tls-wrap--name";
}

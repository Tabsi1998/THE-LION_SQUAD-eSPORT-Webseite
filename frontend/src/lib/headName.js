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

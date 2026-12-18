// Die Uhr des Geräts an einer Stelle (#3188). Die Regel react-hooks/purity verbietet `Date.now()` und
// `performance.now()` direkt in Komponenten und Hooks: Der React-Compiler darf solche Werte zwischenspeichern, dann
// stünde eine Anzeige still. Diese Website nutzt den Compiler nicht. Anzeigen, die beim Rendern nach der Uhr gehen
// (Fristen, Countdowns, TV-Balken), lesen sie deshalb wie bisher bei jedem Rendern - aber über diesen Helfer, damit
// jede Stelle auffindbar bleibt. Wer den Compiler einschaltet, stellt die Aufrufe hier auf eine Uhr im Zustand um.

/** Jetzt nach der Geräteuhr (ms seit 1970). */
export function deviceNow() {
  return Date.now();
}

/** Eine stetige Uhr (ms) für Abstände und Bewegung - springt nicht, wenn jemand die Geräteuhr stellt. */
export function steadyNow() {
  return performance.now();
}

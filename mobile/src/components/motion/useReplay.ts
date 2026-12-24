import { useEffect, useRef } from "react";

// Anstoß für die Mikro-Rückmeldung (#1680, wie useReplay im Web): ruft `play` auf, sobald sich `trigger` ändert - nie
// beim ersten Zeichnen, nie für einen leeren Wert (undefined, null, false, ""). Die Rückgabe von `play` räumt auf
// (Animation abbrechen), wenn der nächste Anstoß kommt oder der Baustein verschwindet.
export function useReplay(trigger: unknown, play: () => void | (() => void)) {
  // Vergleich mit dem zuletzt gesehenen Wert statt einer „erstes Mal“-Sperre: im StrictMode läuft der Effekt beim
  // ersten Zeichnen doppelt, der Wert ist dabei aber derselbe - so spielt nichts zu früh.
  const seen = useRef(trigger);
  const latest = useRef(play);
  latest.current = play;
  useEffect(() => {
    if (Object.is(seen.current, trigger)) return undefined;
    seen.current = trigger;
    if (trigger === undefined || trigger === null || trigger === false || trigger === "") return undefined;
    return latest.current() || undefined;
  }, [trigger]);
}

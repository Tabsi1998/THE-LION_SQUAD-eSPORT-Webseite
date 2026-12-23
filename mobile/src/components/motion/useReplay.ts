import { useEffect, useRef } from "react";

// Anstoß für die Mikro-Rückmeldung (#1680, wie useReplay im Web): ruft `play` auf, sobald sich `trigger` ändert - nie
// beim ersten Zeichnen, nie für einen leeren Wert (undefined, null, false, ""). Die Rückgabe von `play` räumt auf
// (Animation abbrechen), wenn der nächste Anstoß kommt oder der Baustein verschwindet.
export function useReplay(trigger: unknown, play: () => void | (() => void)) {
  const first = useRef(true);
  const latest = useRef(play);
  latest.current = play;
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return undefined;
    }
    if (trigger === undefined || trigger === null || trigger === false || trigger === "") return undefined;
    return latest.current() || undefined;
  }, [trigger]);
}

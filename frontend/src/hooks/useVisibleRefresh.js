import { useEffect, useRef } from "react";

const hidden = () => typeof document !== "undefined" && document.visibilityState === "hidden";

/**
 * Lädt im Takt `ms` neu, solange die Seite sichtbar ist - in versteckten Tabs nie (Getränke-Strichliste, Bestand aus
 * Dolibarr #2655). Wird die Seite wieder sichtbar und ist das letzte Laden älter als der Takt, lädt sie sofort nach.
 * Nie zwei Abfragen zugleich: läuft eine noch, fällt der Takt aus. Das erste Laden macht die Seite selbst.
 *
 * Anders als `useLiveRefresh` hängt das nicht am Änderungsstrom: der Bestand ändert sich in Dolibarr, das meldet keiner.
 *
 * @param {() => unknown} load  lädt die Daten der Ansicht
 * @param {number} ms           Takt in Millisekunden
 * @param {{ enabled?: boolean }} options
 */
export function useVisibleRefresh(load, ms, { enabled = true } = {}) {
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  }, [load]);

  useEffect(() => {
    if (!enabled || !ms) return undefined;
    let running = false;
    let last = Date.now();
    const run = () => {
      if (running || hidden()) return;
      running = true;
      last = Date.now();
      let result;
      try {
        result = loadRef.current?.();
      } catch {
        running = false;
        return;
      }
      // Bewusst still: den Ladefehler zeigt die Seite selbst, der nächste Takt fragt wieder.
      if (result && typeof result.then === "function") Promise.resolve(result).catch(() => {}).finally(() => { running = false; });
      else running = false;
    };
    const timer = setInterval(run, ms);
    const onVisibility = () => {
      if (!hidden() && Date.now() - last >= ms) run();
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [enabled, ms]);
}

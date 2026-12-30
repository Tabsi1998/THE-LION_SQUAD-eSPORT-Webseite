// Sichtbarkeit der Sponsoren (#1955, TAB-527): ein Logo zählt einmal je Seitenaufruf, wenn es mindestens zur Hälfte im Bild ist -
// nur auf Seiten, wo es fest steht (Sponsorenseite, Event-Seite), nie im Laufband. Gemeldet wird gesammelt und nur die Kennungen
// der Sponsoren; der Server speichert Tagessummen, keine IP, kein Cookie.
import { useCallback, useEffect, useRef } from "react";
import { keepaliveRequest } from "./api";

export const IMPRESSION_THRESHOLD = 0.5;
export const IMPRESSION_FLUSH_MS = 1500;

/** Ein Sammler je Seite: `seen(id)` merkt sich ein Logo einmal, `drain()` gibt die neuen Kennungen zum Melden. */
export function createImpressionLog() {
  const counted = new Set();
  let pending = [];
  return {
    seen(id) {
      if (!id || counted.has(id)) return false;
      counted.add(id);
      pending.push(id);
      return true;
    },
    drain() {
      const out = pending;
      pending = [];
      return out;
    },
  };
}

/** Gibt `track(id)` zurück - als `ref` an das Logo: `<a ref={track(s.id)} …>`. */
export function useSponsorImpressions(source) {
  const log = useRef(null);
  const observer = useRef(null);
  const timer = useRef(null);
  const ids = useRef(new WeakMap());
  if (log.current === null) log.current = createImpressionLog();

  const flush = useCallback(() => {
    window.clearTimeout(timer.current);
    timer.current = null;
    const sponsorIds = log.current.drain();
    if (!sponsorIds.length) return;
    // Bewusst still: eine verlorene Meldung kostet nur eine Zahl im Bericht - die Seite soll davon nichts merken.
    keepaliveRequest("POST", "/sponsors/sichtbar", { quelle: source, sponsor_ids: sponsorIds }).catch(() => {});
  }, [source]);

  const watcher = useCallback(() => {
    if (observer.current || typeof window === "undefined" || typeof window.IntersectionObserver !== "function") return observer.current;
    observer.current = new window.IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting || entry.intersectionRatio < IMPRESSION_THRESHOLD) continue;
        observer.current?.unobserve(entry.target);
        if (log.current.seen(ids.current.get(entry.target)) && !timer.current) timer.current = window.setTimeout(flush, IMPRESSION_FLUSH_MS);
      }
    }, { threshold: IMPRESSION_THRESHOLD });
    return observer.current;
  }, [flush]);

  useEffect(() => () => {
    observer.current?.disconnect();
    observer.current = null;
    flush();
  }, [flush]);

  return useCallback((id) => (node) => {
    if (!node || !id) return;
    const watch = watcher();
    if (!watch) return;
    ids.current.set(node, id);
    watch.observe(node);
  }, [watcher]);
}

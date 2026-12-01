import { useEffect, useState } from "react";

// Erfolge neu, Stufe 1 (#2739): Medaillen bewegen sich nur, solange man sie sieht. Ein gemeinsamer IntersectionObserver
// für alle Abzeichen der Seite statt einem je Abzeichen - auf der Vorschau der Verwaltung stehen über tausend.
// Ohne IntersectionObserver (alte Browser, Tests ohne Attrappe) gilt alles als sichtbar.

const MARGIN = "120px";
let shared = null;
const watchers = new Map();

function sharedObserver() {
  if (shared) return shared;
  const Observer = globalThis.IntersectionObserver;
  if (typeof Observer !== "function") return null;
  shared = new Observer((entries) => {
    for (const entry of entries) watchers.get(entry.target)?.(entry.isIntersecting);
  }, { rootMargin: MARGIN });
  return shared;
}

/** Ist das Element mit `ref` gerade im Bild (mit etwas Vorlauf)? Beobachtet nur, solange `enabled` gilt. */
export function useInView(ref, enabled = true) {
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!enabled || !node) return undefined;
    const observer = sharedObserver();
    if (!observer) {
      setInView(true);
      return undefined;
    }
    watchers.set(node, setInView);
    observer.observe(node);
    return () => {
      observer.unobserve(node);
      watchers.delete(node);
    };
  }, [enabled, ref]);
  return enabled && inView;
}

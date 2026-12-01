import { useSyncExternalStore } from "react";

// Erst-Hinweise nacheinander (#2690): der Rundgang, der Abo-Hinweis (#1788) und die Frage nach Browser-Benachrichtigungen
// (#1163) stehen nie zugleich da. Wer gerade sichtbar ist, meldet sich hier an (`claimOverlay`) und beim Verschwinden
// wieder ab; die anderen warten, bis frei ist. Die Zeremonie der Erfolge wartet, solange der Rundgang läuft.
// Ein kleiner Speicher ohne Abhängigkeiten - React liest ihn über useSyncExternalStore.

export const TOUR_OVERLAY = "tour";
export const CALENDAR_OVERLAY = "calendar-hint";
export const PUSH_OVERLAY = "web-push";

const holders = new Set();
const listeners = new Set();
let snapshot = "";

function emit() {
  snapshot = [...holders].sort().join(",");
  listeners.forEach((listener) => listener());
}

/** Ein Hinweis ist jetzt sichtbar. */
export function claimOverlay(name) {
  if (holders.has(name)) return;
  holders.add(name);
  emit();
}

/** Der Hinweis ist weg - die anderen dürfen. */
export function releaseOverlay(name) {
  if (holders.delete(name)) emit();
}

/** Steht ein anderer Hinweis als `except` gerade da? */
export function overlayBusy(except = "") {
  return [...holders].some((name) => name !== except);
}

/** Steht genau dieser Hinweis gerade da? */
export function overlayHeld(name) {
  return holders.has(name);
}

export function subscribeOverlays(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Für Tests: alles freigeben. */
export function resetOverlays() {
  holders.clear();
  emit();
}

const getSnapshot = () => snapshot;

/** Neu zeichnen, wenn sich etwas ändert - und dann `overlayBusy`/`overlayHeld` fragen. */
export function useOverlays() {
  return useSyncExternalStore(subscribeOverlays, getSnapshot, getSnapshot);
}

/** Läuft gerade der Rundgang? Dann warten die anderen Hinweise und die Zeremonie. */
export function useTourOpen() {
  return useOverlays().split(",").includes(TOUR_OVERLAY);
}

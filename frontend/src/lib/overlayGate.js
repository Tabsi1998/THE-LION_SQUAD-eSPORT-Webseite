import { useSyncExternalStore } from "react";

// Erst-Hinweise nacheinander (#2690): der Rundgang, der Abo-Hinweis (#1788), die Frage nach Browser-Benachrichtigungen
// (#1163) und die Kronen-Feier stehen nie zugleich da. Wer gerade sichtbar ist, meldet sich hier an (`claimOverlay`) und
// beim Verschwinden wieder ab; die anderen warten, bis frei ist. Die Zeremonie der Erfolge wartet, solange der Rundgang
// läuft. Ausnahme Abstimmung (#844): Sie ist zeitkritisch und hat Vorrang - meldet sie sich an, pausiert der Rundgang
// (ohne Abschluss), erst dann erscheint sie; danach geht der Rundgang beim selben Schritt weiter.
// Ein kleiner Speicher ohne Abhängigkeiten - React liest ihn über useSyncExternalStore.

export const TOUR_OVERLAY = "tour";
// Geführte Tour „Zeig mir wie“ (#2296): startet nur auf Klick, die anderen Hinweise warten so lange.
export const GUIDE_OVERLAY = "guide";
export const CALENDAR_OVERLAY = "calendar-hint";
export const PUSH_OVERLAY = "web-push";
export const CROWN_OVERLAY = "crown";
export const BALLOT_OVERLAY = "ballot";
// Aufruf „Du bist dran“ (#1164): zeitkritisch wie die Abstimmung - er wartet auf niemanden, die anderen warten auf ihn.
export const CALL_OVERLAY = "match-call";
/** Das Fenster-Ereignis, mit dem die Glocke der Aufruf-Karte einen Aufruf meldet (lib/matchCallAlert). */
export const MATCH_CALL_EVENT = "tls-match-call";

const holders = new Set();
const listeners = new Set();
let snapshot = "";

function emit() {
  snapshot = [...holders].sort().join(",");
  listeners.forEach((listener) => listener());
}

/** Ein Hinweis ist jetzt sichtbar (bzw. will es sein - die Abstimmung). */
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

/** Steht gerade dieser Hinweis da? Zeichnet neu, wenn er kommt oder geht. */
export function useOverlayHeld(name) {
  return useOverlays().split(",").includes(name);
}

/** Läuft gerade der Rundgang? Dann warten die anderen Hinweise, die Kronen-Feier und die Zeremonie. */
export function useTourOpen() {
  return useOverlayHeld(TOUR_OVERLAY);
}

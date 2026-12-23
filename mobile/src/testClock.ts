// Feste Uhr für Tests mit Datums-Texten (#1307): formatWhen lässt das laufende Jahr weg und sagt „heute“/„morgen“ -
// ohne feste Uhr kippt ein Test zum Jahreswechsel von selbst. Gefälscht wird nur `Date`; Timer, Promises und
// Animationen laufen echt weiter, damit `waitFor` und Reanimated unberührt bleiben.
export const TEST_CLOCK_REAL = [
  "hrtime", "nextTick", "performance", "queueMicrotask", "requestAnimationFrame", "cancelAnimationFrame",
  "requestIdleCallback", "cancelIdleCallback", "setImmediate", "clearImmediate", "setInterval", "clearInterval",
  "setTimeout", "clearTimeout",
] as const;

/** Stellt für alle Tests der Datei die Uhr auf `iso` (Standard: Mo 15. Juni 2026, 12:00 Wiener Zeit). */
export function useTestClock(iso = "2026-06-15T10:00:00Z") {
  beforeEach(() => {
    jest.useFakeTimers({ now: new Date(iso), doNotFake: [...TEST_CLOCK_REAL] });
  });
  afterEach(() => {
    jest.useRealTimers();
  });
}

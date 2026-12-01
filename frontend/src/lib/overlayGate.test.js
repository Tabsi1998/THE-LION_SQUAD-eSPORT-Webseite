import { act, renderHook } from "@testing-library/react";
import {
  CALENDAR_OVERLAY, PUSH_OVERLAY, TOUR_OVERLAY, claimOverlay, overlayBusy, overlayHeld, releaseOverlay, resetOverlays, useTourOpen,
} from "./overlayGate";

// Erst-Hinweise nacheinander (#2690): Rundgang, Abo-Hinweis und Push-Frage melden sich an, solange sie sichtbar sind - die
// anderen sehen das und warten.

afterEach(() => resetOverlays());

test("anmelden, abmelden, und wer gerade da ist", () => {
  expect(overlayBusy()).toBe(false);
  claimOverlay(CALENDAR_OVERLAY);
  expect(overlayBusy(TOUR_OVERLAY)).toBe(true);
  // Sich selbst zählt man nicht.
  expect(overlayBusy(CALENDAR_OVERLAY)).toBe(false);
  expect(overlayHeld(CALENDAR_OVERLAY)).toBe(true);
  claimOverlay(CALENDAR_OVERLAY);
  releaseOverlay(CALENDAR_OVERLAY);
  expect(overlayHeld(CALENDAR_OVERLAY)).toBe(false);
  expect(overlayBusy()).toBe(false);
  releaseOverlay(PUSH_OVERLAY);
  expect(overlayBusy()).toBe(false);
});

test("useTourOpen zeichnet neu, wenn der Rundgang kommt und geht", () => {
  const { result } = renderHook(() => useTourOpen());
  expect(result.current).toBe(false);
  act(() => claimOverlay(PUSH_OVERLAY));
  expect(result.current).toBe(false);
  act(() => claimOverlay(TOUR_OVERLAY));
  expect(result.current).toBe(true);
  act(() => releaseOverlay(TOUR_OVERLAY));
  expect(result.current).toBe(false);
});

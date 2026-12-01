import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { CALENDAR_HINT_CLOSED_EVENT, CALENDAR_HINT_EVENT, markCalendarHintSeen } from "@/lib/calendarHint";
import { lazyPage } from "@/lib/chunkReload";
import { CALENDAR_OVERLAY, claimOverlay, releaseOverlay, useTourOpen } from "@/lib/overlayGate";

// Lädt der Kasten nicht (veraltet nach einem Deploy, Netz weg), gilt der Hinweis als geschlossen - sonst wartete die
// Frage nach Browser-Benachrichtigungen (WebPushHost) auf ein Schließen, das nie kommt.
function Gone({ onClose }) {
  useEffect(() => { onClose(); }, [onClose]);
  return null;
}

// Der Kasten samt Weg zum Abo (lib/myCalendar) lädt erst, wenn der Hinweis erscheint (#2650) - der Start braucht ihn nie.
const CalendarHintCard = lazyPage(
  () => import("@/components/calendar/CalendarHintCard").then((module) => ({ default: module.CalendarHintCard })),
  { optional: true, fallback: Gone },
);

// Der Abo-Hinweis nach einer Anmeldung (#1788): ein ruhiger Kasten unten (am Handy über der Leiste), der sich leicht
// anhebt - mit „Bewegung reduzieren“ ohne Bewegung (index.css, .tls-cal-hint). Er bleibt, bis man ihn schließt oder dem
// Weg zum Abo folgt; beim Erscheinen merkt ihn der Server, damit er nur einmal kommt. Oben rechts bleiben die Meldungen.
export function CalendarHintHost() {
  const [open, setOpen] = useState(false);
  // Sichtbar erst, wenn der nachgeladene Kasten steht (#2650): erst dann merkt ihn der Server und nimmt Escape ihn weg.
  const [shown, setShown] = useState(false);
  const close = useCallback(() => {
    setOpen(false);
    setShown(false);
  }, []);
  const onShown = useCallback(() => {
    setShown(true);
    void markCalendarHintSeen();
  }, []);

  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener(CALENDAR_HINT_EVENT, show);
    return () => window.removeEventListener(CALENDAR_HINT_EVENT, show);
  }, []);

  // Zu (#1163): die Frage nach Browser-Benachrichtigungen wartet, bis dieser Hinweis weg ist.
  const wasOpen = useRef(false);
  useEffect(() => {
    if (open) wasOpen.current = true;
    else if (wasOpen.current) window.dispatchEvent(new CustomEvent(CALENDAR_HINT_CLOSED_EVENT));
  }, [open]);

  useEffect(() => {
    if (!open || !shown) return undefined;
    const onKey = (ev) => { if (ev.key === "Escape") close(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, shown, close]);

  // Nie zugleich mit dem Rundgang (#2690): Läuft er, wartet der Hinweis; steht der Hinweis, wartet der Rundgang.
  const tourOpen = useTourOpen();
  const visible = open && shown && !tourOpen;
  useEffect(() => {
    if (!visible) return undefined;
    claimOverlay(CALENDAR_OVERLAY);
    return () => releaseOverlay(CALENDAR_OVERLAY);
  }, [visible]);

  if (!open || tourOpen) return null;
  return (
    <Suspense fallback={null}>
      <CalendarHintCard onClose={close} onShown={onShown} />
    </Suspense>
  );
}

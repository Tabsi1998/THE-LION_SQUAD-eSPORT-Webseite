import { useEffect } from "react";
import { Link } from "react-router-dom";
import { CalendarPlus, X } from "lucide-react";
import { MY_CALENDAR_PATH, SUBSCRIBE_ANCHOR } from "@/lib/myCalendar";

/** Der Kasten des Abo-Hinweises (#1788) - lädt erst, wenn er erscheint (#2650); Zustand und Tasten hält CalendarHintHost.
 *  `onShown`: der Kasten steht jetzt wirklich da (der Host merkt ihn dann am Server). */
export function CalendarHintCard({ onClose, onShown }) {
  useEffect(() => {
    onShown?.();
  }, [onShown]);
  return (
    <section
      aria-labelledby="calendar-hint-title"
      data-testid="calendar-hint"
      className="tls-cal-hint fixed z-70 left-4 right-4 bottom-20 lg:bottom-6 lg:left-auto lg:right-6 lg:w-[380px] border border-brand/40 bg-[#121212]/95 backdrop-blur-sm rounded-sm p-4 shadow-[0_12px_32px_-12px_rgba(0,0,0,0.8)]"
    >
      <button type="button" onClick={onClose} aria-label="Hinweis schließen" data-testid="calendar-hint-close" className="absolute top-2 right-2 w-9 h-9 inline-flex items-center justify-center text-white/45 hover:text-white rounded-sm">
        <X className="w-4 h-4" />
      </button>
      <div className="flex items-start gap-3 pr-8">
        <CalendarPlus className="mt-0.5 w-5 h-5 shrink-0 text-brand" aria-hidden="true" />
        <div className="min-w-0">
          <h2 id="calendar-hint-title" className="tls-type-small font-bold">Deine Termine automatisch im Kalender?</h2>
          <p className="mt-1 tls-type-small text-white/60">Einmal abonnieren – danach erscheint jede Anmeldung von selbst in Google, Apple oder Outlook.</p>
          <div className="mt-3 flex flex-wrap gap-2 tls-type-small">
            <Link to={`${MY_CALENDAR_PATH}#${SUBSCRIBE_ANCHOR}`} onClick={onClose} data-testid="calendar-hint-go" className="tls-btn tls-btn--primary px-3 py-2 rounded-sm font-bold uppercase tracking-wider">
              Einmal abonnieren
            </Link>
            <button type="button" onClick={onClose} data-testid="calendar-hint-later" className="tls-btn tls-btn--quiet px-3 py-2 rounded-sm font-bold uppercase tracking-wider">
              Nicht jetzt
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}

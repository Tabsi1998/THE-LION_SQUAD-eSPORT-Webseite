// Dienstplan am Event (#2635): kurz der Stand und der Weg zur eigenen Seite - das Raster braucht die ganze Breite und steht dort.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CalendarClock } from "lucide-react";
import { api } from "@/lib/api";
import { rosterState } from "@/lib/dutyRoster";

export function EventDutySection({ eventId }) {
  const [view, setView] = useState(null);
  useEffect(() => {
    let cancelled = false;
    api.get(`/admin/events/${encodeURIComponent(eventId)}/duty`, { skipInvalidation: true })
      .then(({ data }) => { if (!cancelled) setView(data); })
      .catch(() => { if (!cancelled) setView(false); });
    return () => { cancelled = true; };
  }, [eventId]);
  const people = view ? new Set((view.shifts || []).filter((shift) => shift.kind === "duty").map((shift) => shift.user_id)).size : 0;
  const areas = view ? (view.roster?.areas || []).length : 0;
  return (
    <div className="space-y-3" data-testid="event-duty">
      <p className="tls-type-small text-white/65">
        {view === null ? "Lade den Stand …" : view === false ? "Der Stand ließ sich gerade nicht laden." : areas === 0
          ? "Noch kein Plan: Bereiche anlegen, Helfer mit Uhrzeit und Pausen einteilen, veröffentlichen."
          : `${rosterState(view).label} · ${areas === 1 ? "1 Bereich" : `${areas} Bereiche`} · ${people === 1 ? "1 Person" : `${people} Personen`}`}
      </p>
      {view?.roster?.schedule_changed_at ? (
        <p className="flex items-start gap-1.5 tls-type-small text-warn" data-testid="event-duty-moved">
          <CalendarClock className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" /> Verschoben – Dienstplan prüfen.
        </p>
      ) : null}
      <Link to={`/admin/events/${encodeURIComponent(eventId)}/dienstplan`} data-testid="event-duty-open"
        className="tls-btn tls-btn--secondary inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-sm px-4 tls-type-label">
        Dienstplan öffnen <ArrowRight className="h-4 w-4" aria-hidden="true" />
      </Link>
    </div>
  );
}

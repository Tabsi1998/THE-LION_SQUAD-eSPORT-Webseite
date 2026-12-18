import { Link } from "react-router-dom";
import { ArrowRight, Calendar, CornerLeftUp, Lock, MapPin, Rows3 } from "lucide-react";
import { StaggerIn } from "@/components/tls/motion";
import { When } from "@/components/tls/When";
import { subEventLabel, subEventPath, subEventPlace } from "@/lib/eventParent";

// Unter-Events (#2663): Auf der Seite des Haupt-Events steht „Dazu gehört“ - nur mit dem, was der Server dieser Person
// zeigt (`sub_events`). Ruhig gehalten wie „Was läuft beim Event“: Titel, Zeit, Ort und ein Wort zur Sichtbarkeit in Gold
// (Verein, design-system.md), die ganze Zeile führt zum Unter-Event. Die Zeilen steigen beim ersten Sichtbarwerden leise
// gestaffelt auf (StaggerIn) - bei „Bewegung reduzieren“ stehen sie sofort.

/** Der Kasten „Dazu gehört“ - ohne Unter-Events nichts, die Seite sieht dann aus wie vorher. */
export function EventSubEvents({ items, accessToken = "" }) {
  const rows = Array.isArray(items) ? items.filter((item) => item?.id) : [];
  if (!rows.length) return null;
  return (
    <section data-section="sub-events" data-testid="event-sub-events" aria-labelledby="event-sub-events-title">
      <h2 id="event-sub-events-title" className="tls-type-section mb-4 inline-flex items-center gap-2">
        <Rows3 className="w-5 h-5 text-honor" aria-hidden="true" />Dazu gehört
      </h2>
      <StaggerIn as="ul" className="space-y-2">
        {rows.map((item) => <SubEventRow key={item.id} item={item} accessToken={accessToken} />)}
      </StaggerIn>
    </section>
  );
}

function SubEventRow({ item, accessToken }) {
  const label = subEventLabel(item.visibility);
  const place = subEventPlace(item);
  return (
    <li data-testid={`event-sub-event-${item.slug || item.id}`}>
      <Link to={subEventPath(item, accessToken)} className="tls-card flex items-center gap-3 rounded-sm border border-white/10 bg-[#121212] px-4 py-3 min-w-0">
        <span className="min-w-0 flex-1 space-y-1">
          {label ? (
            <span className="inline-flex items-center gap-1.5 tls-type-label text-honor" data-testid="event-sub-event-visibility">
              <Lock className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />{label}
            </span>
          ) : null}
          <span className="tls-card__title block tls-type-card leading-tight wrap-break-word">{item.name}</span>
          <span className="flex flex-wrap gap-x-4 gap-y-1 tls-type-small text-white/65 min-w-0">
            {item.start_date ? (
              <span className="inline-flex min-w-0 items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-[#9F7AEA] shrink-0" aria-hidden="true" />
                <span className="min-w-0 wrap-break-word"><When value={item.start_date} /></span>
              </span>
            ) : null}
            {place ? (
              <span className="inline-flex min-w-0 items-center gap-1.5" data-testid="event-sub-event-place">
                <MapPin className="w-3.5 h-3.5 text-[#9F7AEA] shrink-0" aria-hidden="true" />
                <span className="min-w-0 wrap-break-word">{place}</span>
              </span>
            ) : null}
          </span>
        </span>
        <ArrowRight className="tls-card__arrow w-4 h-4 text-white/35 shrink-0" aria-hidden="true" />
      </Link>
    </li>
  );
}

/** Der Rückverweis am Unter-Event: „Teil von …“ - nur, wenn der Server das Haupt-Event dieser Person zeigt. */
export function EventPartOf({ parent, className = "" }) {
  if (!parent?.name) return null;
  return (
    <p className={`inline-flex min-w-0 max-w-full items-center gap-1.5 tls-type-small text-white/65 ${className}`.trim()} data-testid="event-part-of">
      <CornerLeftUp className="w-4 h-4 text-[#9F7AEA] shrink-0" aria-hidden="true" />
      <span className="min-w-0 wrap-break-word">
        Teil von{" "}
        <Link to={`/events/${encodeURIComponent(parent.slug || parent.id)}`} className="font-bold text-brand hover:text-white" data-testid="event-part-of-link">{parent.name}</Link>
      </span>
    </p>
  );
}

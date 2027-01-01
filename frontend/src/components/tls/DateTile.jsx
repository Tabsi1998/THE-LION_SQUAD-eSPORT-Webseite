import { KIND_COLORS_DARK } from "@/lib/categoryColors";
import { dateTileParts } from "@/lib/datetime";
import CASES from "@/lib/dateTile.cases.json";
import "./dateTile.css";

const SIZES = Object.keys(CASES.sizes);

/** Die Art eines Termins als Farbe des Kopfs - eine Liga zählt als Turnier, Unbekanntes als Event. */
export function dateTileKind(kind) {
  return CASES.kinds[kind] || "event";
}

/**
 * Die Datums-Kachel (#1318, Variante A): links in jeder Termin-Zeile. Oben der Wochentag (oder „heute“) weiß auf der
 * dunklen Farbe der Art (Event Violett, Turnier Cyan, Fast Lap Türkis, Verein Gold), groß der Tag, darunter der Monat.
 * Mehrtägiges zeigt „30.–2.“ und beide Monate. Größen `sm` 44 px, `md` 52 px, `lg` 64 px (lib/dateTile.cases.json).
 * Mit `grow` wächst die Kachel ab 1024 px auf die große Fassung (Kalender „Als Nächstes“ am PC).
 * Vorlesehilfen hören das ganze Datum („Freitag, 30. November“); die Teile der Kachel stehen `aria-hidden`.
 * `multi` erzwingt den Zeitraum bis `end` auch unter 24 Stunden (zusammengefasste Event-Tage). Ohne gültiges Datum kommt nichts.
 */
export function DateTile({ start, end, multi = false, kind = "event", size = "md", grow = false, now, className = "", testId }) {
  const parts = dateTileParts(start, end, { now, multi });
  if (!parts) return null;
  const art = dateTileKind(kind);
  const sized = SIZES.includes(size) ? size : "md";
  return (
    <time
      dateTime={parts.start}
      className={`tls-date-tile tls-date-tile--${sized}${grow ? " tls-date-tile--grow" : ""} ${className}`.trim()}
      style={{ "--tls-date-tile-head": KIND_COLORS_DARK[art] }}
      data-kind={art}
      data-multi={parts.multi ? "1" : undefined}
      data-today={parts.today ? "1" : undefined}
      data-testid={testId}
    >
      <span className="sr-only">{parts.label}</span>
      <span className="tls-date-tile__head tls-type-label" aria-hidden="true">{parts.head}</span>
      <span className="tls-date-tile__day tls-type-num" aria-hidden="true">{parts.day}</span>
      <span className="tls-date-tile__month" aria-hidden="true">{parts.month}</span>
    </time>
  );
}

export default DateTile;

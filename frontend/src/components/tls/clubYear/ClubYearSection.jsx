import { CountUp } from "@/components/tls/motion/CountUp";
import { formatYearCount } from "@/lib/clubYear";

// Ein Abschnitt des Vereinsjahrs (#1959) - derselbe Baustein für die öffentliche Seite und die Beamer-Ansicht, damit beide
// genau zeigen, was im PDF steht. Die Zahlen zählen beim ersten Sichtbarwerden hoch (CountUp, „Bewegung reduzieren“ beachtet).
// `sizes` setzt andere Größen (die Beamer-Ansicht), `variant` trennt die Kennungen; `playKey` spielt das Hochzählen neu ab.

// Die Größen der Seite aus den Stufen (tls-type-*); die Beamer-Ansicht reicht ihre eigenen Saal-Größen über `sizes` herein.
export const PAGE_SIZES = { title: "tls-type-section", value: "tls-type-title", label: "tls-type-label", note: "tls-type-small", row: "tls-type-body", grid: "grid-cols-2 sm:grid-cols-4" };

export function ClubYearSection({ section, sizes = PAGE_SIZES, variant = "page", playKey = "", headingLevel = 2 }) {
  const s = sizes;
  const Heading = `h${headingLevel}`;
  const rows = section.rows || [];
  const names = section.names || [];
  return (
    <section className="min-w-0" data-testid={`vereinsjahr-section-${section.key}`} aria-labelledby={`vj-${section.key}-${variant}`}>
      <Heading id={`vj-${section.key}-${variant}`} className={`${s.title} text-white tls-wrap`}>{section.title}</Heading>
      {section.lead && <p className={`${s.note} text-white/70 mt-2`}>{section.lead}</p>}
      <ul className={`grid ${s.grid} gap-3 mt-4`}>
        {section.tiles.map((tile, index) => (
          <li key={tile.label} className="min-w-0 border border-white/10 border-t-2 border-t-brand rounded-sm bg-[#121212] p-4" data-testid={`vereinsjahr-tile-${section.key}-${index}`}>
            <div className={`${s.value} font-bold text-white tabular-nums leading-none`}>
              <CountUp value={tile.value} format={formatYearCount} playKey={playKey} delay={index * 120} flash={false} />
            </div>
            <div className={`${s.label} text-white/70 mt-2 tls-wrap`}>{tile.label}</div>
            {tile.note && <div className={`${s.note} text-white/45 mt-1 tls-wrap`}>{tile.note}</div>}
          </li>
        ))}
      </ul>
      {rows.length > 0 && (
        <div className="mt-5">
          {section.rows_title && <h3 className={`${s.label} text-brand mb-2`}>{section.rows_title}</h3>}
          <ol className="border border-white/10 rounded-sm divide-y divide-white/5">
            {rows.map((row, index) => (
              <li key={`${row.label}-${index}`} className={`flex items-baseline gap-3 px-3 py-2 ${s.row}`}>
                <span className="min-w-0 flex-1 text-white/85 tls-wrap">{row.label}</span>
                {row.note && <span className="shrink-0 text-white/45 tabular-nums">{row.note}</span>}
                <span className="shrink-0 font-bold text-white tabular-nums">{row.text}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
      {names.length > 0 && <p className={`${s.row} text-white/70 mt-4 tls-wrap`} data-testid={`vereinsjahr-names-${section.key}`}>Danke an {names.join(", ")}.</p>}
    </section>
  );
}

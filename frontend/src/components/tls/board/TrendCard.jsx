import { useId } from "react";
import { trendPath, trendPoints } from "@/lib/boardDashboard";

// Vorstands-Dashboard (#1694): eine Kurve über die Jahre, eine Reihe, eine Achse ab null. Sie zeichnet sich einmal nach - ein
// Vorhang über der Kurve geht nur über `transform` auf (`.tls-trend-reveal`); mit „Bewegung reduzieren“ steht sie sofort.
// Jeder Punkt nennt beim Zeigen Jahr und Wert; die Tabelle unter den Kurven hat dieselben Zahlen.

const WIDTH = 240;
const HEIGHT = 72;

export function TrendCard({ title, rows, field, format = (value) => Number(value).toLocaleString("de-AT"), testId }) {
  const clip = useId().replace(/:/g, "");
  const points = trendPoints(rows.map((row) => row[field]), { width: WIDTH, height: HEIGHT });
  const last = rows[rows.length - 1];
  const summary = rows.map((row) => `${row.year}: ${format(row[field])}`).join(", ");
  return (
    <figure className="min-w-0 border border-white/10 rounded-sm bg-[#121212] p-3" data-testid={testId}>
      <figcaption className="flex items-baseline justify-between gap-2">
        <span className="tls-type-label text-white/55">{title}</span>
        {last && <span className="tls-type-small text-white tabular-nums">{format(last[field])}</span>}
      </figcaption>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="mt-2 block w-full h-auto overflow-visible" role="img" aria-label={`${title}: ${summary}`}>
        <defs>
          <clipPath id={clip}>
            <rect className="tls-trend-reveal" x="0" y="-8" width={WIDTH} height={HEIGHT + 16} />
          </clipPath>
        </defs>
        <line x1="0" x2={WIDTH} y1={HEIGHT - 6} y2={HEIGHT - 6} stroke="rgb(255 255 255 / 0.12)" strokeWidth="1" />
        <g clipPath={`url(#${clip})`}>
          <path d={trendPath(points)} fill="none" stroke="rgb(var(--tls-brand-rgb))" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          {points.map((point, index) => (
            <g key={rows[index].year}>
              <circle cx={point.x} cy={point.y} r="4" fill="rgb(var(--tls-brand-rgb))" stroke="#121212" strokeWidth="2" />
              {/* Größere, unsichtbare Fläche zum Zeigen - der Punkt selbst ist klein. */}
              <circle cx={point.x} cy={point.y} r="12" fill="transparent" data-testid={testId ? `${testId}-point-${rows[index].year}` : undefined}>
                <title>{`${rows[index].year}: ${format(rows[index][field])}`}</title>
              </circle>
            </g>
          ))}
        </g>
      </svg>
      <div className="mt-1 flex justify-between tls-type-small text-quiet tabular-nums" aria-hidden="true">
        <span>{rows[0]?.year}</span>
        <span>{last?.year}</span>
      </div>
    </figure>
  );
}

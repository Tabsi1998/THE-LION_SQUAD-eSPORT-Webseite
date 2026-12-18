import { Fragment } from "react";
import { StatusChip } from "@/components/tls/StatusChip";
import { isCrossplay, platformNames } from "@/lib/platforms";

// Crossplay (#2679): mehr als eine Plattform bekommt das Schild „Crossplay“ - ein Zustands-Schild in der ruhigen Spielart
// (lib/statusKinds.js, `crossplay`), nie Cyan. Die Plattformen selbst stehen als kurze Zeile daneben („PC · PS5 · Xbox Series“).

/** Das Schild „Crossplay“ - nichts bei keiner oder einer Plattform. */
export function CrossplayChip({ platforms, onMedia = false, className = "", testId }) {
  if (!isCrossplay(platforms)) return null;
  return <StatusChip status="crossplay" onMedia={onMedia} className={className} testId={testId} />;
}

/** Die Plattformen als Text, „PC · PS5 · Xbox Series“: umgebrochen wird nur am Mittelpunkt, nie in „Xbox Series“. */
export function PlatformNames({ platforms, className = "", testId }) {
  const names = platformNames(platforms);
  if (!names.length) return null;
  return (
    <span className={`min-w-0 wrap-break-word ${className}`} data-testid={testId}>
      {names.map((name, index) => (
        <Fragment key={name}>
          {index ? " · " : null}
          <span className="whitespace-nowrap">{name}</span>
        </Fragment>
      ))}
    </span>
  );
}

/** Plattform-Zeile mit Schild: der Text bricht am Mittelpunkt um, das Schild bleibt ganz (am Handy darunter). */
export function PlatformSummary({ platforms, className = "", textClassName = "", testId }) {
  if (!platformNames(platforms).length) return null;
  return (
    <span className={`inline-flex min-w-0 max-w-full flex-wrap items-center gap-x-2 gap-y-1 ${className}`} data-testid={testId}>
      <PlatformNames platforms={platforms} className={textClassName} testId={testId ? `${testId}-text` : undefined} />
      <CrossplayChip platforms={platforms} testId={testId ? `${testId}-crossplay` : undefined} />
    </span>
  );
}

import { useReplay, replayState } from "./useReplay";

// Baustein „Gespeichert“ (#1680): nach dem Speichern blendet ein grüner Kreis ein und der Haken zeichnet sich. `saved`
// zeigt den Haken; jede Änderung von `trigger` (etwa die Uhrzeit des letzten Speicherns) spielt ihn neu ab. Ohne
// `trigger` spielt das Umschalten von `saved` auf an; ein Anstoß, während `saved` aus ist, spielt nichts. Screenreader
// hören `label` (Vorgabe „Gespeichert“) über eine Live-Region - bei jedem Speichern neu, weil der Text je Runde neu
// eingesetzt wird. „Bewegung reduzieren“: der Haken steht sofort da.

export function SavedCheck({ saved = true, trigger, label = "Gespeichert", size = 18, className = "", ...rest }) {
  const round = useReplay(trigger === undefined ? saved : trigger, saved);
  if (!saved) return <span className="sr-only" role="status" aria-live="polite" />;
  return (
    <span className={`tls-saved-check ${className}`.trim()} data-play={replayState(round)} role="status" aria-live="polite" {...rest}>
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="1.5" opacity="0.45" />
        <path className="tls-saved-check-mark" d="M7.5 12.5l3 3 6-6.5" pathLength="1" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span key={round} className="sr-only">{label}</span>
    </span>
  );
}

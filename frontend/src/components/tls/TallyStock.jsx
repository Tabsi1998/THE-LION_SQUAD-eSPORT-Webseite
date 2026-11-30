// Bestand der Getränke-Strichliste (#2655) an der Kachel: ab 5 Stück „Nur noch X“, bei 0 der schräge Stempel
// „Ausverkauft“ quer über der Kachel. Was der Stempel sagt, steht für Screenreader im Namen der Kachel - er selbst ist Bild.

/** Der schräge Stempel „Ausverkauft“. `size`: „lg“ am Terminal, „sm“ am Handy. */
export function SoldOutStamp({ size = "lg", testId }) {
  return (
    <span className={`tally-stamp tally-stamp--${size}`} aria-hidden="true" data-testid={testId}>
      <span className="tally-stamp__label">Ausverkauft</span>
    </span>
  );
}

/** „Nur noch 3“ - ruhig in Warnfarbe, nie in Live-Rot. */
export function StockLeft({ hint, testId, className = "" }) {
  if (!hint?.label || hint.soldOut) return null;
  return <span className={`tally-left ${className}`.trim()} data-testid={testId}>{hint.label}</span>;
}

import { ChevronDown, ChevronsDownUp, ChevronsUpDown } from "lucide-react";

// Einklappbare Bereiche in der Verwaltung (#2306) - Sperrliste der Season und Ausrüstungs-Bibliothek. Die Kopfzeile ist ein Knopf mit
// `aria-expanded`; der Pfeil dreht sich, der Inhalt steigt beim Aufklappen leise ein (`tls-reveal`: Deckkraft und 4 px, 150 ms).
// Mit „Bewegung reduzieren“ stehen beide sofort (index.css). Zustand: hooks/useFold.

const FOCUS = "focus-visible:outline-solid focus-visible:outline-1 focus-visible:outline-brand";
const ALL_BUTTON = `tls-btn tls-btn--quiet inline-flex items-center gap-1.5 rounded-sm px-2.5 py-2 tls-type-label ${FOCUS}`;

export function FoldButton({ open, onToggle, controls, testId, className = "", children }) {
  return (
    <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={controls} data-testid={testId}
      className={`group flex min-w-0 items-center gap-2 rounded-sm text-left ${FOCUS} ${className}`}>
      <ChevronDown className={`h-4 w-4 shrink-0 text-white/50 transition-[transform,color] duration-fast group-hover:text-white ${open ? "" : "-rotate-90"}`}
        aria-hidden="true" />
      {/* Name und Anzahl brechen gemeinsam um - der Pfeil bleibt vorn, auch bei langen Namen am Handy. */}
      <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-0.5">{children}</span>
    </button>
  );
}

// Der Behälter mit der `id` steht immer da (Ziel von `aria-controls`), zugeklappt mit `hidden`; der Inhalt nur, wenn offen.
export function FoldBody({ id, open, className = "", children }) {
  return <div id={id} hidden={!open} className={`tls-reveal ${className}`.trim()}>{open ? children : null}</div>;
}

/** „Alle aufklappen“ und „Alle zuklappen“ oben neben der Suche. Ist die Zeile zu schmal, brechen die Knöpfe um statt über den Rand (#3192). */
export function FoldAll({ onAll, testId }) {
  return (
    <div className="flex min-w-0 max-w-full flex-wrap items-center gap-1.5" role="group" aria-label="Bereiche auf- und zuklappen">
      <button type="button" onClick={() => onAll(true)} className={ALL_BUTTON} data-testid={`${testId}-open-all`}>
        <ChevronsUpDown className="h-3.5 w-3.5" aria-hidden="true" /> Alle aufklappen
      </button>
      <button type="button" onClick={() => onAll(false)} className={ALL_BUTTON} data-testid={`${testId}-close-all`}>
        <ChevronsDownUp className="h-3.5 w-3.5" aria-hidden="true" /> Alle zuklappen
      </button>
    </div>
  );
}

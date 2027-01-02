import { useId } from "react";
import { FieldError, FieldHint, LabelText, describedBy } from "@/components/tls/fieldParts";

// Felder für die Admin-Formulare (#434): Beschriftung, Eingabe, Auswahl und Haken sehen überall gleich aus. Vorher hatte
// jede Seite ihre eigene Kopie davon. Seit #1326 wie die Felder der Gäste (fieldParts.jsx, .input in index.css): 44 px
// hoch, Beschriftung in 14 px, kein Stern mehr an Pflichtfeldern - freiwillige Felder tragen „freiwillig“ (`optional`),
// Fehler stehen in Orange mit Symbol unter dem Feld (`error`).

export const INPUT_CLASS = "input";
const LABEL_CLASS = "tls-field-label tls-type-small";

// Beschriftung um beliebige Inhalte (Editor, Bild-Upload, Listen). Bewusst kein <label>, damit
// ein Klick auf die Überschrift nicht das erste Eingabefeld eines Editors fokussiert.
export function FieldLabel({ label, optional, hint, className = "", children }) {
  return (
    <div className={`block min-w-0 ${className}`}>
      <div className={LABEL_CLASS}><LabelText label={label} optional={optional} /></div>
      {children}
      <FieldHint>{hint}</FieldHint>
    </div>
  );
}

/** Kennungen für Hinweis und Fehler, damit das Feld beide über aria-describedby vorliest. */
function useHelpIds(hint, error) {
  const base = useId();
  const hintId = hint ? `${base}-hint` : undefined;
  const errorId = error ? `${base}-error` : undefined;
  return { hintId, errorId, describedBy: describedBy(hintId, errorId) };
}

function Help({ ids, hint, error }) {
  return (
    <>
      <FieldHint id={ids.hintId}>{hint}</FieldHint>
      <FieldError id={ids.errorId}>{error}</FieldError>
    </>
  );
}

// `suggestions`: Vorschläge als Datenliste (Browser-Autovervollständigung), z.B. bekannte
// Veranstalter bei den Referenzen.
export function TextField({ label, value, onChange, type = "text", required, optional, error, placeholder, testId, min, max, step, maxLength, hint, disabled, suggestions, className = "" }) {
  const listId = suggestions?.length ? `${String(testId || label).toLowerCase().replace(/[^a-z0-9]+/g, "-")}-list` : undefined;
  const ids = useHelpIds(hint, error);
  return (
    <label className={`block min-w-0 ${className}`}>
      <div className={LABEL_CLASS}><LabelText label={label} optional={optional} /></div>
      <input
        type={type}
        min={min}
        max={max}
        step={step}
        maxLength={maxLength}
        list={listId}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        placeholder={placeholder}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={ids.describedBy}
        data-testid={testId}
        className={INPUT_CLASS}
      />
      {listId && (
        <datalist id={listId}>
          {suggestions.map((suggestion) => <option key={suggestion} value={suggestion} />)}
        </datalist>
      )}
      <Help ids={ids} hint={hint} error={error} />
    </label>
  );
}

export function TextAreaField({ label, value, onChange, rows = 3, required, optional, error, placeholder, testId, hint, disabled, className = "" }) {
  const ids = useHelpIds(hint, error);
  return (
    <label className={`block min-w-0 ${className}`}>
      <div className={LABEL_CLASS}><LabelText label={label} optional={optional} /></div>
      <textarea
        rows={rows}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        placeholder={placeholder}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={ids.describedBy}
        data-testid={testId}
        className={`${INPUT_CLASS} text-sm`}
      />
      <Help ids={ids} hint={hint} error={error} />
    </label>
  );
}

// `options` als [wert, text]-Paare oder als {k, l}-Objekte (so liefern die Meta-Endpunkte sie).
export function SelectField({ label, value, onChange, options = [], required, optional, error, testId, hint, disabled, className = "" }) {
  const rows = options.map((option) => (Array.isArray(option) ? option : [option.k, option.l ?? option.k]));
  const ids = useHelpIds(hint, error);
  return (
    <label className={`block min-w-0 ${className}`}>
      <div className={LABEL_CLASS}><LabelText label={label} optional={optional} /></div>
      <select
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={ids.describedBy}
        data-testid={testId}
        className={INPUT_CLASS}
      >
        {rows.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
      <Help ids={ids} hint={hint} error={error} />
    </label>
  );
}

// Haken im Vereinsstil (.tls-check, #1326): immer Cyan. Ein `accent` älterer Aufrufe (früher die Farbe des
// Browser-Hakens) bleibt ohne Wirkung.
export function CheckField({ label, checked, onChange, testId, hint, disabled, className = "" }) {
  return (
    <label className={`tls-check-row tls-type-small text-white/75 ${disabled ? "opacity-60" : ""} ${className}`}>
      <input type="checkbox" checked={!!checked} onChange={(e) => onChange(e.target.checked)} disabled={disabled} data-testid={testId} className="tls-check" />
      <span>
        {label}
        {hint && <span className="block tls-type-small text-white/45">{hint}</span>}
      </span>
    </label>
  );
}

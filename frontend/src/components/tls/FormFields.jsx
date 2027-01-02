import { useId } from "react";
import { FieldError, FieldHint, OptionalMark, describedBy } from "@/components/tls/fieldParts";

// Felder für die Admin-Formulare (#434): Beschriftung, Eingabe, Auswahl und Haken sehen überall gleich aus. Vorher hatte
// jede Seite ihre eigene Kopie davon. Seit #1326 wie die Felder der Gäste (fieldParts.jsx, .input in index.css): 44 px
// hoch, Beschriftung in 14 px, freiwillige Felder tragen „freiwillig“ (`optional`), Fehler stehen in Orange mit Symbol
// unter dem Feld (`error`). Übergang: Solange die freiwilligen Felder der Verwaltung nicht alle `optional` tragen, bleibt
// der leise Stern an `required`-Feldern - sonst sähen Pflicht- und freiwillige Felder dort gleich aus. Er fällt weg,
// sobald jede Verwaltungsseite ihre freiwilligen Felder ausgezeichnet hat (#1326, zweiter Teil).

export const INPUT_CLASS = "input";
const LABEL_CLASS = "tls-field-label tls-type-small";

export function RequiredMark() {
  return <span className="text-quiet ml-1" title="Pflichtfeld" aria-hidden="true">*</span>;
}

function Label({ htmlFor, label, required, optional }) {
  const Tag = htmlFor ? "label" : "div";
  return (
    <Tag htmlFor={htmlFor} className={LABEL_CLASS}>
      <span className="min-w-0">{label}{required && !optional && <RequiredMark />}</span>
      {/* Das Leerzeichen trennt die Wörter im vorgelesenen Namen („Untertitel freiwillig“). */}
      {optional && <>{" "}<OptionalMark /></>}
    </Tag>
  );
}

// Beschriftung um beliebige Inhalte (Editor, Bild-Upload, Listen). Bewusst kein <label>, damit
// ein Klick auf die Überschrift nicht das erste Eingabefeld eines Editors fokussiert.
export function FieldLabel({ label, required, optional, hint, className = "", children }) {
  return (
    <div className={`block min-w-0 ${className}`}>
      <Label label={label} required={required} optional={optional} />
      {children}
      <FieldHint>{hint}</FieldHint>
    </div>
  );
}

/** Kennungen für Hinweis und Fehler, damit das Feld beide über aria-describedby vorliest. */
// Hinweis und Fehler stehen neben dem <label>, nicht darin - sonst gehörten sie zum vorgelesenen Namen des Felds und
// kämen über aria-describedby ein zweites Mal.
function useHelpIds(hint, error) {
  const base = useId();
  const hintId = hint ? `${base}-hint` : undefined;
  const errorId = error ? `${base}-error` : undefined;
  return { fieldId: `${base}-field`, hintId, errorId, describedBy: describedBy(hintId, errorId) };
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
    <div className={`block min-w-0 ${className}`}>
      <Label htmlFor={ids.fieldId} label={label} required={required} optional={optional} />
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
        id={ids.fieldId}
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
    </div>
  );
}

export function TextAreaField({ label, value, onChange, rows = 3, required, optional, error, placeholder, testId, hint, disabled, className = "" }) {
  const ids = useHelpIds(hint, error);
  return (
    <div className={`block min-w-0 ${className}`}>
      <Label htmlFor={ids.fieldId} label={label} required={required} optional={optional} />
      <textarea
        rows={rows}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        placeholder={placeholder}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        id={ids.fieldId}
        aria-describedby={ids.describedBy}
        data-testid={testId}
        className={`${INPUT_CLASS} text-sm`}
      />
      <Help ids={ids} hint={hint} error={error} />
    </div>
  );
}

// `options` als [wert, text]-Paare oder als {k, l}-Objekte (so liefern die Meta-Endpunkte sie).
export function SelectField({ label, value, onChange, options = [], required, optional, error, testId, hint, disabled, className = "" }) {
  const rows = options.map((option) => (Array.isArray(option) ? option : [option.k, option.l ?? option.k]));
  const ids = useHelpIds(hint, error);
  return (
    <div className={`block min-w-0 ${className}`}>
      <Label htmlFor={ids.fieldId} label={label} required={required} optional={optional} />
      <select
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        id={ids.fieldId}
        aria-describedby={ids.describedBy}
        data-testid={testId}
        className={INPUT_CLASS}
      >
        {rows.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
      <Help ids={ids} hint={hint} error={error} />
    </div>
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

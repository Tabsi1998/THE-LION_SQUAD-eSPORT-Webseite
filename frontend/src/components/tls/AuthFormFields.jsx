import { Eye, EyeOff } from "lucide-react";
import {
  FIELD_LABEL_CLASS,
  FieldError,
  FieldHint,
  LabelText,
  OptionalMark,
  ValidMark,
  describedBy,
  keepFieldInView,
  useValidMark,
} from "@/components/tls/fieldParts";

// Felder für Registrieren, Login, Passwort und Kontakt (#1326): „freiwillig“ statt „Pflichtfeld“ (`optional`),
// Fehler in Orange mit Symbol, grünes Häkchen nach dem Verlassen (`valid`). Aussehen in index.css (.input, .tls-field-…).

function fieldIds(id, description, error) {
  return {
    descriptionId: `${id}-description`,
    errorId: `${id}-error`,
    describedBy: describedBy(description ? `${id}-description` : null, error ? `${id}-error` : null),
  };
}

function withFocus(onFocus) {
  return (event) => {
    keepFieldInView(event);
    onFocus?.(event);
  };
}

export function AuthTextField({
  id,
  label,
  value,
  onChange,
  type = "text",
  required = false,
  optional = false,
  valid,
  minLength,
  maxLength,
  autoComplete,
  inputMode,
  placeholder,
  description,
  error,
  testId,
  onFocus,
}) {
  const ids = fieldIds(id, description, error);
  const mark = useValidMark(valid, error);

  return (
    <div className="block min-w-0">
      <label htmlFor={id} className={FIELD_LABEL_CLASS}>
        <LabelText label={label} optional={optional} />
      </label>
      <div className="relative">
        <input
          id={id}
          type={type}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onFocus={withFocus(onFocus)}
          onBlur={mark.onBlur}
          required={required}
          minLength={minLength}
          maxLength={maxLength}
          autoComplete={autoComplete}
          inputMode={inputMode}
          placeholder={placeholder}
          aria-invalid={!!error}
          aria-describedby={ids.describedBy}
          data-testid={testId}
          className={`input ${mark.show ? "pr-10" : ""}`}
        />
        <ValidMark show={mark.show} testId={testId} />
      </div>
      <FieldHelp ids={ids} description={description} error={error} />
    </div>
  );
}

export function AuthTextAreaField({
  id,
  label,
  value,
  onChange,
  rows = 6,
  required = false,
  optional = false,
  minLength,
  maxLength,
  description,
  error,
  testId,
}) {
  const ids = fieldIds(id, description, error);

  return (
    <div className="block min-w-0">
      <label htmlFor={id} className={FIELD_LABEL_CLASS}>
        <LabelText label={label} optional={optional} />
      </label>
      <textarea
        id={id}
        rows={rows}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onFocus={keepFieldInView}
        required={required}
        minLength={minLength}
        maxLength={maxLength}
        aria-invalid={!!error}
        aria-describedby={ids.describedBy}
        data-testid={testId}
        className="input"
      />
      <FieldHelp ids={ids} description={description} error={error} />
    </div>
  );
}

export function AuthPasswordField({
  id,
  label,
  value,
  onChange,
  show,
  onToggle,
  required = false,
  optional = false,
  valid,
  minLength,
  autoComplete,
  description,
  error,
  testId,
}) {
  const ids = fieldIds(id, description, error);
  const mark = useValidMark(valid, error);

  return (
    <div className="block min-w-0">
      <label htmlFor={id} className={FIELD_LABEL_CLASS}>
        <LabelText label={label} optional={optional} />
      </label>
      <div className="relative">
        <input
          id={id}
          type={show ? "text" : "password"}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onFocus={keepFieldInView}
          onBlur={mark.onBlur}
          required={required}
          minLength={minLength}
          autoComplete={autoComplete}
          aria-invalid={!!error}
          aria-describedby={ids.describedBy}
          data-testid={testId}
          className={`input ${mark.show ? "pr-20" : "pr-12"}`}
        />
        <ValidMark show={mark.show} testId={testId} offset />
        <button
          type="button"
          onClick={onToggle}
          aria-label={show ? "Passwort verbergen" : "Passwort anzeigen"}
          aria-controls={id}
          className="absolute right-0 top-0 h-11 w-11 inline-flex items-center justify-center text-white/45 hover:text-brand transition"
        >
          {show ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
        </button>
      </div>
      <FieldHelp ids={ids} description={description} error={error} />
    </div>
  );
}

export function AuthSelectField({
  id,
  label,
  value,
  onChange,
  required = false,
  optional = false,
  description,
  error,
  testId,
  children,
}) {
  const ids = fieldIds(id, description, error);

  return (
    <div className="block min-w-0">
      <label htmlFor={id} className={FIELD_LABEL_CLASS}>
        <LabelText label={label} optional={optional} />
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        required={required}
        aria-invalid={!!error}
        aria-describedby={ids.describedBy}
        data-testid={testId}
        className="input"
      >
        {children}
      </select>
      <FieldHelp ids={ids} description={description} error={error} />
    </div>
  );
}

/** Häkchen im Vereinsstil (.tls-check). Pflicht-Häkchen tragen kein Zeichen mehr - freiwillige „freiwillig“. */
export function AuthCheckboxField({ id, checked, onChange, required = false, optional = false, error, testId, children }) {
  const ids = fieldIds(id, null, error);

  return (
    <div>
      <label className="tls-check-row tls-type-small text-white/75">
        <input
          id={id}
          type="checkbox"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          required={required}
          aria-invalid={!!error}
          aria-describedby={ids.describedBy}
          data-testid={testId}
          className="tls-check"
        />
        <span className="min-w-0">
          {children}
          {optional && <>{" "}<OptionalMark className="ml-1" /></>}
        </span>
      </label>
      <FieldHelp ids={ids} error={error} />
    </div>
  );
}

export function AuthFormAlert({ id, tone = "error", children }) {
  const cls = tone === "success"
    ? "text-white/75 bg-ok/10 border-ok/30"
    : tone === "info"
      ? "text-white/75 bg-brand/10 border-brand/30"
    : "text-warn bg-warn/10 border-warn/35";

  return (
    <div id={id} role={tone === "error" ? "alert" : "status"} className={`tls-type-small border p-3 rounded-sm ${cls}`}>
      {children}
    </div>
  );
}

/** „Alle Felder sind nötig.“ über einem Formular, in dem nichts freiwillig ist (#1326, wie #1241). */
export function AllFieldsNeeded({ testId }) {
  return <p className="tls-type-small text-white/60" data-testid={testId}>Alle Felder sind nötig.</p>;
}

function FieldHelp({ ids, description, error }) {
  return (
    <>
      <FieldHint id={ids.descriptionId}>{description}</FieldHint>
      <FieldError id={ids.errorId}>{error}</FieldError>
    </>
  );
}

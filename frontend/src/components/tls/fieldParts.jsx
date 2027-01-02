import { useState } from "react";
import { Check, CircleAlert } from "lucide-react";

// Gemeinsame Teile der Formular-Felder (#1326): Beschriftung in 14 px, normal geschrieben; „freiwillig“ an den wenigen
// freiwilligen Feldern statt „Pflichtfeld“ an fast allen; Fehler in Orange (warn) mit Symbol und einem Satz unter dem
// Feld; ein grünes Häkchen (ok) im Feld, wenn es nach dem Verlassen richtig ausgefüllt ist. Genutzt von
// AuthFormFields.jsx (Gäste und Mitglieder), FormFields.jsx (Verwaltung) und GermanDateField.jsx.

export const FIELD_LABEL_CLASS = "tls-field-label tls-type-small";

/** „freiwillig“ neben der Beschriftung - klein und grau. Steht im Namen des Felds, wird also mit vorgelesen. */
export function OptionalMark({ className = "" }) {
  return <span className={`tls-field-optional ${className}`}>freiwillig</span>;
}

/** Inhalt einer Beschriftung: Text links, „freiwillig“ rechts. */
export function LabelText({ label, optional }) {
  return (
    <>
      <span className="min-w-0">{label}</span>
      {/* Das Leerzeichen trennt die Wörter im vorgelesenen Namen („Discord freiwillig“); im Flex-Rahmen ist es unsichtbar. */}
      {optional && <>{" "}<OptionalMark /></>}
    </>
  );
}

/** Der Satz unter dem Feld, wenn etwas nicht passt - Orange mit Symbol, als Hinweis vorgelesen. */
export function FieldError({ id, children }) {
  if (!children) return null;
  return (
    <div id={id} role="alert" className="tls-field-error tls-type-small">
      <CircleAlert className="tls-field-error__icon" aria-hidden="true" />
      <span className="min-w-0">{children}</span>
    </div>
  );
}

/** Hinweis unter dem Feld. */
export function FieldHint({ id, children }) {
  if (!children) return null;
  return <div id={id} className="tls-field-hint tls-type-small">{children}</div>;
}

/** Grünes Häkchen rechts im Feld. `offset`: Platz für einen Knopf im Feld (Passwort anzeigen). */
export function ValidMark({ show, testId, offset = false }) {
  if (!show) return null;
  return (
    <Check
      className={`tls-field-ok ${offset ? "tls-field-ok--offset" : ""}`}
      aria-hidden="true"
      data-testid={testId ? `${testId}-ok` : undefined}
    />
  );
}

/**
 * Das Häkchen erscheint erst, wenn man das Feld einmal verlassen hat - nicht schon beim ersten Zeichen. `valid` kommt von
 * der Seite (sie kennt die Regel), ein Fehler schlägt es immer.
 */
export function useValidMark(valid, error) {
  const [left, setLeft] = useState(false);
  return {
    show: Boolean(valid) && left && !error,
    onBlur: () => setLeft(true),
  };
}

/**
 * Am Handy schiebt sich die Tastatur über die untere Hälfte. Liegt das Feld danach unter ihr, holt es der Browser nicht
 * immer selbst nach oben - dann hier, sobald die Tastatur steht (visualViewport ist dann kleiner). Nur bei Touch.
 */
export function keepFieldInView(event) {
  const field = event?.currentTarget;
  if (!field || typeof window === "undefined" || !window.visualViewport) return;
  if (!window.matchMedia?.("(pointer: coarse)").matches) return;
  window.setTimeout(() => {
    const viewport = window.visualViewport;
    const box = field.getBoundingClientRect();
    // Die Box misst im Layout-Viewport; der sichtbare Teil beginnt dort bei offsetTop (Seite am Handy schon verschoben).
    const top = viewport.offsetTop || 0;
    if (box.bottom > top + viewport.height || box.top < top) field.scrollIntoView({ block: "center" });
  }, 300);
}

/** aria-describedby aus den Teilen, die es gibt - Fehler zuletzt. */
export function describedBy(...ids) {
  return ids.filter(Boolean).join(" ") || undefined;
}

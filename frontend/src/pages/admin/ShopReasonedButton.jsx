// Knopf mit Grund für die Shop-Verwaltung - eigene Datei, damit die Unterseiten ihn holen können, ohne
// AdminShopPage.jsx zu importieren (sonst Import-Kreis, #1701).
import { useRef, useState } from "react";

const REASON_HINT = "Bitte kurz einen Grund angeben – er kommt ins Protokoll.";

// Grund und Knopf gehören zusammen. Der Grund ist optional (Entscheidung Obmann 27.10.2026) - Pflicht (`required`) nur
// bei kritischen Schritten: Steuer freigeben, „Öffentlich“, Notschalter einschalten, Schlüssel entfernen. Der Knopf
// bleibt klickbar und sagt, was fehlt - statt still nichts zu tun; fehlt oben etwas, nennt `blockedHint` es.
export function ReasonedButton({ id, label, busy, disabled, blockedHint, onSubmit, required = false, variant = "primary", placeholder }) {
  const [reason, setReason] = useState("");
  const [hint, setHint] = useState("");
  const input = useRef(null);
  const complete = (!required || reason.trim().length >= 3) && !disabled;
  const text = placeholder || (required ? "Grund (Pflicht, kommt ins Protokoll)" : "Grund (optional, kommt ins Protokoll)");
  return (
    <form className="flex flex-col gap-1.5" data-testid={`${id}-form`} noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        if (busy) return;
        if (disabled) {
          setHint(blockedHint || "Oben fehlt noch etwas.");
          return;
        }
        if (required && reason.trim().length < 3) {
          setHint(REASON_HINT);
          input.current?.focus();
          return;
        }
        setHint("");
        if (await onSubmit(reason.trim())) setReason("");
      }}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <label className="sr-only" htmlFor={`${id}-reason`}>{required ? "Grund (Pflicht)" : "Grund (optional)"}</label>
        <input id={`${id}-reason`} ref={input} value={reason} maxLength={500} required={required} aria-required={required ? "true" : undefined}
          aria-invalid={hint === REASON_HINT ? "true" : undefined} aria-describedby={hint ? `${id}-hint` : undefined}
          onChange={(event) => { setReason(event.target.value); if (hint) setHint(""); }}
          placeholder={text} disabled={busy}
          className={`min-h-10 flex-1 bg-black/40 border rounded-sm px-3 text-sm placeholder:text-white/45 focus:border-brand outline-none disabled:opacity-50 ${hint === REASON_HINT ? "border-warn" : "border-white/15"}`}
          data-testid={`${id}-reason`} />
        <button type="submit" disabled={!!busy} aria-disabled={!complete}
          className={`tls-type-label tls-btn tls-btn--${variant} min-h-10 px-4 rounded-sm transition-opacity ${complete ? "" : "opacity-60"}`}
          data-testid={`${id}-submit`}>
          {busy ? "Speichert …" : label}
        </button>
      </div>
      {hint ? <p id={`${id}-hint`} role="alert" className="tls-type-small text-warn" data-testid={`${id}-hint`}>{hint}</p> : null}
    </form>
  );
}

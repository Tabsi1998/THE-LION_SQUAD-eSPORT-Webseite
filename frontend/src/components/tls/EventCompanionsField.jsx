import { Plus, ShieldCheck, X } from "lucide-react";
import { COMPANION_NAME_MAX, COMPANION_PRIVACY_NOTICE, emptyCompanion } from "@/lib/eventCompanions";

// Begleitpersonen mit Namen (#2615): je Person eine Zeile mit Name (Pflicht) und E-Mail (freiwillig). Die Zahl der
// Plätze ergibt sich aus den Zeilen - ein eigenes Zahlenfeld gibt es nicht mehr. Unter den Zeilen steht der Hinweis, dass
// hier Daten Dritter weitergegeben werden (Entwurf, Freigabe durch Fabian nötig - lib/eventCompanions.js).

export function EventCompanionsField({ rows, onChange, max = 0, disabled = false, testId = "event-companions", inputClass = "" }) {
  const list = Array.isArray(rows) ? rows : [];
  const field = inputClass || "w-full min-h-11 bg-surface-0 border border-white/10 px-3 py-2 rounded-sm tls-type-small";
  const update = (index, patch) => onChange(list.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  return (
    <fieldset className="space-y-2 min-w-0" data-testid={testId}>
      <legend className="tls-type-label text-white/50 mb-1.5">Begleitpersonen</legend>
      {list.map((row, index) => (
        <div key={row.key} className="border border-white/10 rounded-sm p-3 space-y-2 min-w-0" data-testid={`${testId}-row-${index}`}>
          <div className="flex items-center justify-between gap-2">
            <span className="tls-type-small font-bold text-white/85">Begleitperson {index + 1}</span>
            <button type="button" onClick={() => onChange(list.filter((_, i) => i !== index))} disabled={disabled}
              className="tls-btn tls-btn--quiet min-h-11 min-w-11 inline-flex items-center justify-center rounded-sm disabled:opacity-40"
              aria-label={`Begleitperson ${index + 1} entfernen`} data-testid={`${testId}-remove-${index}`}>
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="block min-w-0">
              <span className="block tls-type-small text-white/60 mb-1">Name</span>
              <input value={row.name} onChange={(ev) => update(index, { name: ev.target.value })} disabled={disabled} maxLength={COMPANION_NAME_MAX}
                autoComplete="off" aria-required="true" className={field} data-testid={`${testId}-name-${index}`} />
            </label>
            <label className="block min-w-0">
              <span className="block tls-type-small text-white/60 mb-1">E-Mail <span className="text-quiet">optional</span></span>
              <input type="text" value={row.email} onChange={(ev) => update(index, { email: ev.target.value })} disabled={disabled} maxLength={320}
                autoComplete="off" inputMode="email" className={field} data-testid={`${testId}-email-${index}`} />
            </label>
          </div>
        </div>
      ))}
      <button type="button" onClick={() => onChange([...list, emptyCompanion()])} disabled={disabled || list.length >= max}
        className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid={`${testId}-add`}>
        <Plus className="w-4 h-4" aria-hidden="true" /> Begleitperson hinzufügen
      </button>
      <div className="tls-type-small text-quiet">Maximal {max} pro Anmeldung. Mit der E-Mail-Adresse kannst du deiner Begleitung später ihren persönlichen Link schicken.</div>
      {list.length ? (
        <p className="flex items-start gap-2 tls-type-small text-white/60" data-testid={`${testId}-privacy`}>
          <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5 text-brand" aria-hidden="true" />
          <span className="min-w-0">{COMPANION_PRIVACY_NOTICE}</span>
        </p>
      ) : null}
    </fieldset>
  );
}

export default EventCompanionsField;

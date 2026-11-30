// Dienstplan (#2635): Hinweisliste, Vorgaben je Event und das Blatt „Veröffentlichen“. Hinweise sperren nie - gesperrt ist nur die
// Überschneidung bei einer Person, und die lässt der Server gar nicht erst zu.
import { useState } from "react";
import { AlertTriangle, ArrowRight, Info, Send } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid } from "@/components/tls/AdminForm";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { GRID_CHOICES, HINT_LABELS, RULE_FIELDS, durationText } from "@/lib/dutyRoster";

export function HintList({ hints, onOpen, testId = "duty-hints", compact = false }) {
  if (!hints.length) {
    return <p className="tls-type-small text-white/60" data-testid={`${testId}-none`}>Keine Hinweise – der Plan hält alle Vorgaben ein.</p>;
  }
  return (
    <ul className={`divide-y divide-white/5 rounded-sm border border-white/10 bg-[#121212] ${compact ? "max-h-72 overflow-y-auto" : ""}`} data-testid={testId}>
      {hints.map((hint, index) => {
        const Icon = hint.level === "warn" ? AlertTriangle : Info;
        return (
          <li key={`${hint.code}-${index}`} className="flex items-start gap-3 px-4 py-3" data-code={hint.code} data-level={hint.level}>
            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${hint.level === "warn" ? "text-warn" : "text-quiet"}`} aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <div className="tls-type-label text-white/60">{HINT_LABELS[hint.code] || "Hinweis"}</div>
              <p className="tls-type-small text-white/85 tls-wrap">{hint.text}</p>
            </div>
            {onOpen && hint.shift_ids?.length ? (
              <button type="button" onClick={() => onOpen(hint)} className="tls-btn tls-btn--quiet inline-flex min-h-11 shrink-0 items-center gap-1 rounded-sm px-3 tls-type-label">
                Ansehen <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

export function DutyRules({ view, busy, onSave }) {
  const rules = view.roster.rules || {};
  const [form, setForm] = useState(() => Object.fromEntries([...RULE_FIELDS.map((field) => [field.key, String(rules[field.key] ?? "")]),
    ["grid_minutes", String(rules.grid_minutes ?? 15)]]));
  const dirty = Object.entries(form).some(([key, value]) => String(rules[key] ?? "") !== value);
  const submit = (event) => {
    event.preventDefault();
    onSave(Object.fromEntries(Object.entries(form).map(([key, value]) => [key, Number(value)])));
  };
  return (
    <form onSubmit={submit} className="max-w-2xl space-y-5" data-testid="duty-rules" noValidate>
      <p className="tls-type-small text-white/65">
        Alles hier sind Hinweise, keine Sperren. Gesperrt ist nur, wenn eine Person zur selben Zeit zwei Dienste hätte.
      </p>
      <FormGrid>
        {RULE_FIELDS.map((field) => (
          <TextField key={field.key} label={field.label} type="number" min={0} max={1440} value={form[field.key]}
            onChange={(value) => setForm((current) => ({ ...current, [field.key]: value }))} testId={`duty-rule-${field.key}`}
            hint={`${field.hint} Jetzt: ${durationText(Number(form[field.key]) || 0)}.`} />
        ))}
        <SelectField label="Raster" value={form.grid_minutes} onChange={(value) => setForm((current) => ({ ...current, grid_minutes: value }))}
          options={GRID_CHOICES.map((value) => [String(value), `${value} Minuten`])} testId="duty-rule-grid" hint="Schritte im Raster und in den Zeitfeldern." />
      </FormGrid>
      <button type="submit" disabled={busy || !dirty} data-testid="duty-rules-save" className="tls-btn tls-btn--primary inline-flex min-h-11 items-center rounded-sm px-5 tls-type-label">
        Vorgaben speichern
      </button>
    </form>
  );
}

const KIND_WORDS = { new: "bekommt den Dienstplan", changed: "bekommt ihre Änderungen", removed: "erfährt, dass der Dienst entfällt" };

export function DutyPublishSheet({ view, saving, onClose, onPublish }) {
  const first = view.pending.first_publish;
  const warn = view.hints.filter((hint) => hint.level === "warn");
  const people = view.pending.people || [];
  const submit = (event) => { event.preventDefault(); onPublish(); };
  return (
    <AdminSheet title={first ? "Dienstplan veröffentlichen" : "Änderungen veröffentlichen"} size="lg" onClose={onClose} onSubmit={submit} saving={saving}
      submitLabel={first ? "Veröffentlichen" : "Änderungen veröffentlichen"} savingLabel="Veröffentliche …" submitTestId="duty-publish-confirm" testId="duty-publish-sheet">
      <p className="text-white/85" data-testid="duty-publish-summary">
        {people.length === 1 ? "1 Person bekommt" : `${people.length} Personen bekommen`} genau eine Nachricht – in der Glocke, per Push und Mail
        nach ihren Einstellungen. Telefonnummern stehen in keiner Nachricht.
      </p>
      <section aria-labelledby="duty-publish-hints" className="space-y-2">
        <h3 id="duty-publish-hints" className="tls-type-label text-white/70">
          {view.hints.length ? `Hinweise (${view.hints.length}) – veröffentlichen geht trotzdem` : "Hinweise"}
        </h3>
        {warn.length ? <p className="tls-type-small text-warn">{warn.length === 1 ? "1 Hinweis braucht" : `${warn.length} Hinweise brauchen`} vielleicht noch einen Blick.</p> : null}
        <HintList hints={view.hints} testId="duty-publish-hints-list" compact />
      </section>
      {people.length > 0 && (
        <section aria-labelledby="duty-publish-people" className="space-y-2">
          <h3 id="duty-publish-people" className="tls-type-label text-white/70">Wer was bekommt</h3>
          <ul className="divide-y divide-white/5 rounded-sm border border-white/10" data-testid="duty-publish-people">
            {people.map((row) => (
              <li key={row.user_id} className="px-4 py-3">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-semibold text-white tls-wrap">{row.name}</span>
                  <span className="tls-type-small text-white/55">{KIND_WORDS[row.kind] || ""}</span>
                </div>
                <ul className="mt-1 space-y-0.5">
                  {row.lines.map((line) => <li key={line} className="tls-type-small tabular-nums text-white/70 tls-wrap">{line}</li>)}
                </ul>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="inline-flex items-center gap-2 tls-type-small text-white/50"><Send className="h-4 w-4" aria-hidden="true" /> Danach werden Änderungen gesammelt, bis du sie veröffentlichst.</p>
    </AdminSheet>
  );
}

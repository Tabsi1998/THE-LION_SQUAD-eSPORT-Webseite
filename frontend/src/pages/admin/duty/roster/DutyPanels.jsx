// Dienstplan (#2635): Hinweisliste, Vorgaben je Event und das Blatt „Veröffentlichen“. Hinweise sperren nie - gesperrt ist nur die
// Überschneidung bei einer Person, und die lässt der Server gar nicht erst zu.
import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Coffee, Info, Send, Tv } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid } from "@/components/tls/AdminForm";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { GRID_CHOICES, HINT_LABELS, RULE_FIELDS, dayLabel, durationText } from "@/lib/dutyRoster";

/**
 * Pausen-Vorschläge (#2635, Stufe 2): für Dienste über der Vorgabe ohne genug Pause - versetzt, damit jeder Bereich seine
 * Mindestbesetzung hält. Nur ein Vorschlag: „Übernehmen“ (einzeln oder alle) trägt die Pause ein, „Anpassen“ öffnet sie im Formular
 * zum Verschieben. Hält kein Zeitpunkt die Mindestbesetzung, steht die Warnung dabei.
 */
export function BreakSuggestions({ rows = [], busy = false, onApply, onAdjust }) {
  if (!rows.length) return null;
  return (
    <section aria-labelledby="duty-breaks-heading" className="rounded-sm border border-white/10 bg-[#121212]" data-testid="duty-break-suggestions">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/10 px-4 py-3">
        <div className="min-w-0">
          <h2 id="duty-breaks-heading" className="font-bold text-white">Pausen-Vorschläge ({rows.length})</h2>
          <p className="tls-type-small text-white/60">Versetzt, damit jeder Bereich besetzt bleibt. Eingetragen wird erst, wenn du übernimmst.</p>
        </div>
        {rows.length > 1 ? (
          <button type="button" onClick={() => onApply(rows.map((row) => row.id))} disabled={busy} data-testid="duty-breaks-apply-all"
            className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
            <Coffee className="h-4 w-4" aria-hidden="true" /> Alle übernehmen
          </button>
        ) : null}
      </div>
      <ul className="divide-y divide-white/5">
        {rows.map((row) => (
          <li key={row.id} className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-start" data-testid="duty-break-suggestion" data-staffing-ok={row.staffing_ok ? "true" : "false"}>
            <div className="flex min-w-0 flex-1 items-start gap-3">
              <Coffee className={`mt-0.5 h-4 w-4 shrink-0 ${row.staffing_ok ? "text-quiet" : "text-warn"}`} aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="tabular-nums text-white tls-wrap">
                  <span className="font-semibold">{row.name}</span> · Pause {dayLabel(row.event_day)} · {row.start}–{row.end} · {row.area_name}
                </p>
                <p className="tls-type-small text-white/60 tls-wrap">{row.reason}</p>
                {row.warning ? <p className="tls-type-small text-warn tls-wrap">{row.warning}</p> : null}
              </div>
            </div>
            {/* Am Handy unter dem Text, ab Tablet daneben - der Text behält so seine Breite. */}
            <div className="flex flex-wrap gap-2 pl-7 sm:shrink-0 sm:pl-0">
              <button type="button" onClick={() => onAdjust(row)} disabled={busy} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-3 tls-type-label">
                Anpassen
              </button>
              {/* Je Vorschlag eindeutig - eine Person kann an einem Tag mehrere bekommen (Review #2635). */}
              <button type="button" onClick={() => onApply([row.id])} disabled={busy} data-testid={`duty-break-apply-${row.id}`}
                className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center rounded-sm px-3 tls-type-label">
                Übernehmen
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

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

/**
 * TV „Wer ist gerade wo“ (Stufe 4, Teil 5): ein Schalter, erst nach dem Veröffentlichen. Die Tafel braucht dazu den Anzeige-Schlüssel des
 * Events aus TV & Beamer (Ansicht „Dienstplan“). Sie zeigt nur den veröffentlichten Stand, nie Telefon oder Aufgaben.
 */
export function DutyTvSwitch({ view, busy, onToggle }) {
  const on = Boolean(view.roster.tv_enabled);
  const published = view.roster.published_version != null;
  const eventId = view.event?.id || "";
  return (
    <section className="max-w-2xl border border-white/10 bg-[#121212] rounded-sm p-5 space-y-3" data-testid="duty-tv" aria-labelledby="duty-tv-label">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 id="duty-tv-label" className="tls-type-card inline-flex items-center gap-2"><Tv className="h-4 w-4 text-brand" aria-hidden="true" /> TV „Wer ist gerade wo“</h2>
          <p className="tls-type-small text-white/60 mt-1">
            Ein Bildschirm in der Halle zeigt je Bereich, wer gerade Dienst hat, wer Pause macht und wer als Nächstes kommt – mit Namen,
            Ort und Ansprechperson, ohne Telefon und Aufgaben. Nur der veröffentlichte Stand.
          </p>
        </div>
        <button type="button" role="switch" aria-checked={on} aria-labelledby="duty-tv-label" disabled={busy || (!on && !published)}
          onClick={() => onToggle(!on)} data-testid="duty-tv-switch"
          className={`relative w-12 h-6 rounded-full shrink-0 disabled:opacity-40 ${on ? "bg-brand" : "bg-white/15"}`}>
          <span className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white ${on ? "translate-x-6" : ""}`} />
        </button>
      </div>
      {!published ? (
        <p className="tls-type-small text-quiet" data-testid="duty-tv-unpublished">Einschalten geht, sobald der Dienstplan veröffentlicht ist.</p>
      ) : (
        <p className="tls-type-small text-white/60" data-testid="duty-tv-link-hint">
          Den Link mit Anzeige-Schlüssel erstellt die Turnierleitung unter{" "}
          <Link to={`/admin/tv?view=duty&target=${encodeURIComponent(eventId)}`} className="text-brand hover:underline" data-testid="duty-tv-link">TV &amp; Beamer</Link>{" "}
          (Ansicht „Dienstplan“). {on ? "Die Tafel zeigt jetzt den Plan." : "Solange der Schalter aus ist, zeigt die Tafel nur einen Hinweis."}
        </p>
      )}
    </section>
  );
}

export function DutyRules({ view, busy, onSave }) {
  const rules = view.roster.rules || {};
  const [form, setForm] = useState(() => Object.fromEntries([...RULE_FIELDS.map((field) => [field.key, String(rules[field.key] ?? "")]),
    ["grid_minutes", String(rules.grid_minutes ?? 15)], ["setup_days", String(rules.setup_days ?? 0)], ["teardown_days", String(rules.teardown_days ?? 0)]]));
  const [problem, setProblem] = useState("");
  const dirty = Object.entries(form).some(([key, value]) => String(rules[key] ?? "") !== value);
  const set = (key, value) => { setForm((current) => ({ ...current, [key]: value })); setProblem(""); };
  const submit = (event) => {
    event.preventDefault();
    // Dieselben Grenzen wie am Server - die Meldung nennt das Feld.
    const wrong = RULE_FIELDS.find((field) => {
      const value = Number(form[field.key]);
      return form[field.key] === "" || !Number.isInteger(value) || value < field.min || value > field.max;
    });
    if (wrong) {
      setProblem(`„${wrong.label}“: erlaubt sind ${wrong.min} bis ${wrong.max} Minuten.`);
      return;
    }
    onSave(Object.fromEntries(Object.entries(form).map(([key, value]) => [key, Number(value)])));
  };
  const dayChoices = [0, 1, 2, 3].map((value) => [String(value), value === 0 ? "keine" : value === 1 ? "1 Tag" : `${value} Tage`]);
  return (
    <form onSubmit={submit} className="max-w-2xl space-y-5" data-testid="duty-rules" noValidate>
      <p className="tls-type-small text-white/65">
        Alles hier sind Hinweise, keine Sperren. Gesperrt ist nur, wenn eine Person zur selben Zeit zwei Dienste hätte.
      </p>
      <FormGrid>
        {RULE_FIELDS.map((field) => (
          <TextField key={field.key} label={field.label} type="number" min={field.min} max={field.max} value={form[field.key]}
            onChange={(value) => set(field.key, value)} testId={`duty-rule-${field.key}`}
            hint={`${field.hint} Erlaubt ${field.min}–${field.max}, jetzt ${durationText(Number(form[field.key]) || 0)}`} />
        ))}
        <SelectField label="Raster" value={form.grid_minutes} onChange={(value) => set("grid_minutes", value)}
          options={GRID_CHOICES.map((value) => [String(value), `${value} Minuten`])} testId="duty-rule-grid" hint="Schritte im Raster und in den Zeitfeldern." />
      </FormGrid>
      {/* Aufbau und Abbau (#2635): eigene Tage vor und nach dem Event - dort gibt es kein „außerhalb der Event-Zeiten“. */}
      <FormGrid>
        <SelectField label="Aufbau-Tage vor dem Event" value={form.setup_days} onChange={(value) => set("setup_days", value)} options={dayChoices}
          testId="duty-rule-setup" hint="Erscheinen im Plan als eigene Tage „Aufbau“." />
        <SelectField label="Abbau-Tage nach dem Event" value={form.teardown_days} onChange={(value) => set("teardown_days", value)} options={dayChoices}
          testId="duty-rule-teardown" hint="Erscheinen im Plan als eigene Tage „Abbau“." />
      </FormGrid>
      {problem ? <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-rules-problem">{problem}</p> : null}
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

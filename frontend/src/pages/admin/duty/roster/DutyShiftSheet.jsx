// Dienstplan (#2635): einen Dienst oder eine Pause einteilen bzw. ändern. Person über die Personensuche (alle Konten), Bereich,
// Tag des Events und „von–bis“ in Wiener Uhr; darunter steht gleich, was gespeichert wird („Sa 14. März · 22:00–02:00 (So) · 4 h“).
// Gesperrt ist nur die Überschneidung bei derselben Person - der Server sagt das mit einem Satz; alles andere sind Hinweise.
import { useMemo, useState } from "react";
import { AlertTriangle, Coffee, Trash2 } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid } from "@/components/tls/AdminForm";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { PersonPicker } from "@/components/tls/PersonPicker";
import { HINT_LABELS, dayLabel, dayOptions, dayWindowText, durationText, isExtraDay, rangeText, resolveShift } from "@/lib/dutyRoster";
import { cellClock, cellFor } from "@/lib/dutyShifts";
import { formatClock } from "@/lib/datetime";

const KINDS = [["duty", "Dienst"], ["break", "Pause"]];

// `note`: der Block gehört zu „Bestätigen, selbst ändern“ eines Wunsches - oben steht, worum es geht und wann die Person erfährt.
export function DutyShiftSheet({ view, shift = null, preset = {}, saving = false, note = "", onClose, onSave, onDelete, onAddBreak }) {
  const days = view.event.days || [];
  const areas = view.roster.areas || [];
  const grid = view.roster.rules?.grid_minutes || 15;
  // `preset` füllt vor - auch bei einem vorhandenen Block (Stufe 2: „Bestätigen, selbst ändern“ übernimmt den Wunsch ins Formular).
  const [form, setForm] = useState(() => {
    const personId = preset.user_id || shift?.user_id;
    const personName = personId === shift?.user_id ? shift?.name : view.people.find((p) => p.id === personId)?.name;
    return {
      person: personId ? { id: personId, name: personName || "" } : null,
      kind: preset.kind || shift?.kind || "duty",
      area_id: preset.area_id || shift?.area_id || areas[0]?.id || "",
      event_day: preset.event_day || shift?.event_day || days[0]?.date || "",
      start: preset.start || shift?.start || days[0]?.start || "",
      end: preset.end || shift?.end || "",
      // Schicht (#2718): Kennung oder "" für eine freie Uhrzeit. Ein Wunsch mit eigener Zeit („selbst ändern“) ist immer frei.
      shift_id: preset.start || preset.end ? "" : (preset.shift_id ?? shift?.shift_id ?? ""),
    };
  });
  const [problem, setProblem] = useState("");
  const set = (key, value) => { setForm((current) => ({ ...current, [key]: value })); setProblem(""); };
  const day = days.find((row) => row.date === form.event_day);
  // Die Schichten, die in diesem Bereich an diesem Tag gelten - mit ihren Zeiten dort.
  const shiftOptions = form.kind === "duty" ? (view.roster.shift_defs || []).map((def) => ({ def, cell: cellFor(view, form.area_id, form.event_day, def.id) }))
    .filter((row) => row.cell) : [];
  const chosenCell = form.shift_id ? cellFor(view, form.area_id, form.event_day, form.shift_id) : null;
  const shiftGone = Boolean(form.shift_id) && !chosenCell;
  const start = chosenCell ? chosenCell.start : form.start;
  const end = chosenCell ? chosenCell.end : form.end;
  const resolved = useMemo(() => (day && start && end ? resolveShift(day, start, end) : null), [day, start, end]);
  const hints = shift ? (view.hints || []).filter((hint) => (hint.shift_ids || []).includes(shift.id)) : [];
  // Zurück auf „Freie Uhrzeit“: die Zeiten der Schicht stehen dann vorbefüllt in Von und Bis.
  const pickShift = (value) => {
    if (!value && chosenCell) {
      setForm((current) => ({ ...current, shift_id: "", start: chosenCell.start, end: chosenCell.end }));
      setProblem("");
      return;
    }
    set("shift_id", value);
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!form.person?.id) return setProblem("Bitte eine Person wählen.");
    if (!form.area_id) return setProblem("Bitte einen Bereich wählen.");
    if (shiftGone) return setProblem("Diese Schicht gilt hier an diesem Tag nicht – bitte eine andere Schicht oder eine freie Uhrzeit wählen.");
    if (!resolved || resolved.error) return setProblem(resolved?.error || "Bitte Beginn und Ende angeben.");
    const payload = chosenCell && form.kind === "duty"
      ? { user_id: form.person.id, area_id: form.area_id, kind: form.kind, event_day: form.event_day, shift_id: form.shift_id }
      // Uhrzeit von Hand: der Server macht daraus eine freie Zeit (auch aus einem Block, der vorher eine Schicht hatte).
      : { user_id: form.person.id, area_id: form.area_id, kind: form.kind, event_day: form.event_day, start: form.start, end: form.end };
    const error = await onSave(payload);
    if (error) setProblem(error);
    return null;
  };

  const title = shift ? (shift.kind === "break" ? "Pause ändern" : "Dienst ändern") : form.kind === "break" ? "Pause einteilen" : "Dienst einteilen";
  return (
    <AdminSheet title={title} onClose={onClose} onSubmit={submit} saving={saving} submitLabel={shift ? "Speichern" : "Einteilen"}
      submitTestId="duty-shift-save" testId="duty-shift-sheet" noValidate
      footer={shift ? (
        <button type="button" onClick={() => onDelete(shift)} disabled={saving} data-testid="duty-shift-delete"
          className="tls-btn tls-btn--danger inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
          <Trash2 className="h-4 w-4" aria-hidden="true" /> Entfernen
        </button>
      ) : null}>
      {note ? (
        <p className="rounded-sm border border-[#29B6E8]/40 bg-[#29B6E8]/10 px-3 py-2 tls-type-small text-white tls-wrap" role="status" data-testid="duty-shift-request-note">
          {note}
        </p>
      ) : null}
      <PersonPicker purpose="duty_roster" value={form.person} onChange={(person) => set("person", person)} label="Person"
        hint="Alle Konten – Mitglieder und Community." testId="duty-shift-person" />
      <fieldset className="min-w-0">
        <legend className="tls-type-label text-white/60 mb-1.5">Art</legend>
        <div className="inline-flex rounded-sm border border-white/10 p-0.5" role="radiogroup" aria-label="Art">
          {KINDS.map(([key, label]) => (
            <button key={key} type="button" role="radio" aria-checked={form.kind === key} onClick={() => set("kind", key)} data-testid={`duty-shift-kind-${key}`}
              className={`inline-flex min-h-10 items-center gap-1.5 rounded-sm px-4 tls-type-label transition-colors duration-fast ease-tls ${form.kind === key ? "bg-white/10 text-white" : "text-white/55 hover:text-white"}`}>
              {key === "break" ? <Coffee className="h-4 w-4" aria-hidden="true" /> : null}{label}
            </button>
          ))}
        </div>
        {form.kind === "break" && (
          <p className="mt-1.5 tls-type-small text-white/50">Eine Pause im Dienst unterbricht ihn – die Person zählt dann nicht zur Besetzung.</p>
        )}
      </fieldset>
      <FormGrid>
        <SelectField label="Bereich" value={form.area_id} onChange={(value) => set("area_id", value)} options={areas.map((area) => [area.id, area.name])} testId="duty-shift-area" />
        {/* Liegt der Dienst auf einem Tag, den das Event nach einer Verschiebung nicht mehr hat, steht dieser Tag als eigene Wahl da -
            so lässt sich der neue Tag wirklich auswählen (Review #2718); die Schicht geht mit. */}
        <SelectField label="Tag" value={form.event_day} onChange={(value) => set("event_day", value)} testId="duty-shift-day"
          options={[...(form.event_day && !days.some((row) => row.date === form.event_day) ? [[form.event_day, `${dayLabel(form.event_day)} · nicht mehr im Plan`]] : []),
            ...dayOptions(days)]} />
      </FormGrid>
      {shiftOptions.length || form.shift_id ? (
        <SelectField label="Schicht" value={form.shift_id} testId="duty-shift-def"
          onChange={pickShift}
          options={[["", "Freie Uhrzeit"], ...shiftOptions.map(({ def, cell }) => [def.id, `${def.name} · ${cellClock(cell)}`]),
            ...(shiftGone ? [[form.shift_id, "Schicht gilt hier nicht"]] : [])]}
          hint={chosenCell ? "Beginn und Ende kommen aus der Schicht – ändert sie sich, zieht der Dienst mit." : "Oder eine Schicht wählen – dann zieht der Dienst mit, wenn sich die Schicht ändert."} />
      ) : null}
      {chosenCell ? null : (
        <FormGrid>
          <TextField label="Von" type="time" step={grid * 60} value={form.start} onChange={(value) => set("start", value)} testId="duty-shift-start" />
          <TextField label="Bis" type="time" step={grid * 60} value={form.end} onChange={(value) => set("end", value)} testId="duty-shift-end"
            hint="Früher als „Von“ heißt: nach Mitternacht." />
        </FormGrid>
      )}
      {day ? (
        <p className="tls-type-small text-white/55" data-testid="duty-shift-day-window">
          {isExtraDay(day)
            ? `${dayWindowText(day)} – hier gibt es kein „außerhalb“.`
            : `Event an diesem Tag: ${day.start || "–"}${day.end ? `–${day.end}` : ""}${day.door_at ? ` · Einlass ${formatClock(day.door_at)}` : ""}`}
        </p>
      ) : null}
      {resolved && !resolved.error ? (
        <p className="rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 tabular-nums text-white" data-testid="duty-shift-preview" aria-live="polite">
          {dayLabel(resolved.startDate)} · {rangeText(resolved.start_at, resolved.end_at)} · {durationText(resolved.minutes)}
        </p>
      ) : null}
      {problem || resolved?.error ? (
        <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-shift-problem">
          {problem || resolved.error}
        </p>
      ) : null}
      {hints.length > 0 && (
        <div className="space-y-2" data-testid="duty-shift-hints">
          <div className="tls-type-label text-white/60">Hinweise zu diesem Block</div>
          <ul className="space-y-1.5">
            {hints.map((hint) => (
              <li key={`${hint.code}-${hint.text}`} className="flex gap-2 tls-type-small text-white/80">
                <AlertTriangle className={`mt-0.5 h-4 w-4 shrink-0 ${hint.level === "warn" ? "text-warn" : "text-quiet"}`} aria-hidden="true" />
                <span><span className="font-semibold">{HINT_LABELS[hint.code] || "Hinweis"}:</span> {hint.text}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {shift && shift.kind === "duty" && onAddBreak ? (
        <button type="button" onClick={() => onAddBreak(shift)} data-testid="duty-shift-add-break"
          className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
          <Coffee className="h-4 w-4" aria-hidden="true" /> Pause in diesem Dienst einteilen
        </button>
      ) : null}
    </AdminSheet>
  );
}

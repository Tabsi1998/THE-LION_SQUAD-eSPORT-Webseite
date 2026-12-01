// Dienstplan (#2635): die Bereiche eines Events - Einlass, Kassa, Bar, Aufbau … mit Beschreibung, Aufgaben (eine je Zeile),
// Standort und Ort, Ansprechperson (Konto) mit freiwilligem Telefon, Farbe und Besetzung je Zeitraum (mindestens / gewünscht).
// Das Telefon sehen nur die Eingeteilten dieses Bereichs und die Leitung - nie in Mail, Push oder öffentlich.
import { useState } from "react";
import { ArrowDown, ArrowUp, BookmarkPlus, MapPin, Pencil, Phone, Plus, Trash2, UserRound } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { SelectField, TextAreaField, TextField } from "@/components/tls/FormFields";
import { PersonPicker } from "@/components/tls/PersonPicker";
import { AREA_COLORS, areaColor, dayLabel, dayOptions, highestStaffing, templateFromArea, templateStaffing } from "@/lib/dutyRoster";
import { areaShiftCells, shiftStaffingRows, splitStaffing } from "@/lib/dutyShifts";

/** „Besetzung je Schicht“ (#2718, Review): je Tag die Schichten dieses Bereichs mit Mindest- und Wunschzahl. Gespeichert wird je
 * Schicht ein Zeitraum der Besetzung mit genau ihren Zeiten - die einzige Quelle bleibt die Besetzung des Bereichs. */
function ShiftStaffing({ cells, values, onChange }) {
  const days = [...new Set(cells.map((cell) => cell.event_day))];
  return (
    <div className="space-y-4" data-testid="duty-shift-staffing">
      {days.map((date) => (
        <section key={date} aria-label={dayLabel(date)} className="space-y-2">
          <h4 className="tls-type-label text-white/60">{dayLabel(date)}</h4>
          <ul className="space-y-2">
            {cells.filter((cell) => cell.event_day === date).map((cell) => (
              <li key={cell.key} className="grid gap-3 rounded-sm border border-white/10 p-3 sm:grid-cols-[minmax(0,1.6fr)_repeat(2,minmax(0,1fr))] sm:items-end">
                <p className="min-w-0 text-white"><span className="font-semibold tls-wrap">{cell.name}</span>
                  <span className="ml-2 tls-type-small tabular-nums text-white/60">{cell.start}–{cell.end}</span></p>
                <TextField label="Mindestens" type="number" min={0} max={99} value={values[cell.key]?.min ?? ""}
                  onChange={(value) => onChange(cell.key, { min: value })} testId={`duty-shift-staffing-min-${cell.event_day}-${cell.shift_id}`} />
                <TextField label="Wunsch" type="number" min={0} max={99} value={values[cell.key]?.want ?? ""}
                  onChange={(value) => onChange(cell.key, { want: value })} testId={`duty-shift-staffing-want-${cell.event_day}-${cell.shift_id}`} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

export function DutyAreas({ view, busy, onEdit, onCreate, onMove }) {
  const areas = view.roster.areas || [];
  const locations = Object.fromEntries((view.event.locations || []).map((place) => [place.key, place.name]));
  return (
    <div className="space-y-4" data-testid="duty-areas">
      {areas.length === 0 ? (
        <div className="rounded-sm border border-dashed border-white/15 px-5 py-8 text-center">
          <p className="font-semibold text-white">Noch kein Bereich</p>
          <p className="mt-1 tls-type-small text-white/60">Zum Beispiel Einlass, Kassa, Bar, Turnierleitung, Aufbau und Abbau.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {areas.map((area, index) => (
            <li key={area.id} className="rounded-sm border border-white/10 bg-[#121212] p-4" data-testid={`duty-area-${area.id}`}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="flex items-center gap-2 font-bold text-white">
                    <span className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: areaColor(area, index) }} aria-hidden="true" />
                    <span className="tls-wrap">{area.name}</span>
                  </h3>
                  {area.description ? <p className="mt-1 tls-type-small text-white/65 whitespace-pre-line tls-wrap">{area.description}</p> : null}
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button type="button" onClick={() => onMove(area, "up")} disabled={busy || index === 0} aria-label={`${area.name} nach oben`}
                    className="tls-btn tls-btn--quiet inline-flex h-11 w-11 items-center justify-center rounded-sm disabled:opacity-40">
                    <ArrowUp className="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button type="button" onClick={() => onMove(area, "down")} disabled={busy || index === areas.length - 1} aria-label={`${area.name} nach unten`}
                    className="tls-btn tls-btn--quiet inline-flex h-11 w-11 items-center justify-center rounded-sm disabled:opacity-40">
                    <ArrowDown className="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button type="button" onClick={() => onEdit(area)} data-testid={`duty-area-edit-${area.id}`}
                    className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-1.5 rounded-sm px-3 tls-type-label">
                    <Pencil className="h-4 w-4" aria-hidden="true" /> Bearbeiten
                  </button>
                </div>
              </div>
              <dl className="mt-3 grid gap-x-6 gap-y-1.5 tls-type-small text-white/70 sm:grid-cols-2">
                {(area.location_key || area.place) ? (
                  <div className="flex gap-2"><dt className="sr-only">Ort</dt><MapPin className="mt-0.5 h-4 w-4 shrink-0 text-white/40" aria-hidden="true" />
                    <dd className="tls-wrap">{[locations[area.location_key], area.place].filter(Boolean).join(" · ")}</dd></div>
                ) : null}
                {area.contact_name ? (
                  <div className="flex gap-2"><dt className="sr-only">Ansprechperson</dt><UserRound className="mt-0.5 h-4 w-4 shrink-0 text-white/40" aria-hidden="true" />
                    <dd className="tls-wrap">{area.contact_name}{area.contact_phone ? <span className="ml-2 inline-flex items-center gap-1 text-white/55"><Phone className="h-3.5 w-3.5" aria-hidden="true" />{area.contact_phone}</span> : null}</dd></div>
                ) : null}
              </dl>
              {area.tasks?.length ? (
                <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Aufgaben">
                  {area.tasks.map((task) => <li key={task} className="rounded-sm border border-white/10 px-2 py-0.5 tls-type-small text-white/75 tls-wrap">{task}</li>)}
                </ul>
              ) : null}
              {area.staffing?.length ? (
                <ul className="mt-3 space-y-1 tls-type-small text-white/60" aria-label="Besetzung">
                  {area.staffing.map((row) => (
                    <li key={row.id} className="tabular-nums">
                      {dayLabel(row.event_day)} · {row.start}–{row.end} · mindestens {row.min}{row.want > row.min ? `, Wunsch ${row.want}` : ""}
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-3 tls-type-small text-white/45">Ohne Vorgabe zur Besetzung.</p>}
            </li>
          ))}
        </ul>
      )}
      <button type="button" onClick={onCreate} disabled={busy} data-testid="duty-area-add"
        className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
        <Plus className="h-4 w-4" aria-hidden="true" /> Bereich anlegen
      </button>
    </div>
  );
}

const emptyStaffing = (days) => ({ key: Math.random().toString(36).slice(2), event_day: days[0]?.date || "", start: days[0]?.start || "", end: days[0]?.end || "", min: 1, want: 1 });

// Vorlagen (#2635, Stufe 2): beim Anlegen „Aus Vorlage“ (Name, Beschreibung, Aufgaben, Farbe, Standard-Besetzung je Event-Tag), beim
// Bearbeiten „Als Vorlage speichern“ - unter einem vorhandenen Namen aktualisiert das die Vorlage. Ansprechperson, Telefon und Ort
// gehören zum Event und kommen nie in eine Vorlage.
export function DutyAreaSheet({ view, area = null, saving = false, templates = [], onClose, onSave, onDelete, onSaveTemplate, onDeleteTemplate }) {
  const days = view.event.days || [];
  const defs = view.roster.shift_defs || [];
  const [templateId, setTemplateId] = useState("");
  const chosen = templates.find((row) => row.id === templateId) || null;
  const index = area ? (view.roster.areas || []).findIndex((row) => row.id === area.id) : (view.roster.areas || []).length;
  const [form, setForm] = useState(() => {
    // Schichten (#2718): je Schicht „wie die Schicht“, eigene Zeiten oder „gilt hier nicht“.
    const overrides = Object.fromEntries(defs.map((def) => {
      const own = (area?.shift_overrides || []).find((row) => row.shift_id === def.id);
      return [def.id, own?.off ? { mode: "off", start: def.start, end: def.end }
        : own ? { mode: "own", start: own.start, end: own.end } : { mode: "same", start: def.start, end: def.end }];
    }));
    // „Besetzung je Schicht“ (Review #2718): Zeiträume, die genau einer Zelle entsprechen, stehen je Schicht - die übrigen darunter.
    const split = splitStaffing(area?.staffing || [], areaShiftCells(defs, days, overrides));
    return {
      name: area?.name || "",
      description: area?.description || "",
      tasks: (area?.tasks || []).join("\n"),
      location_key: area?.location_key || "",
      place: area?.place || "",
      contact: area?.contact_user_id ? { id: area.contact_user_id, name: area.contact_name || "" } : null,
      contact_phone: area?.contact_phone || "",
      color: area?.color || AREA_COLORS[index % AREA_COLORS.length],
      staffing: split.free.map((row) => ({ ...row, key: row.id })),
      shiftStaffing: split.perShift,
      overrides,
    };
  });
  const cells = areaShiftCells(defs, days, form.overrides);
  const [problem, setProblem] = useState("");
  const set = (key, value) => { setForm((current) => ({ ...current, [key]: value })); setProblem(""); };
  const setShiftStaffing = (key, patch) => set("shiftStaffing", { ...form.shiftStaffing, [key]: { ...(form.shiftStaffing[key] || {}), ...patch } });
  const setRow = (key, patch) => set("staffing", form.staffing.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  const pickTemplate = (id) => {
    setTemplateId(id);
    const template = templates.find((row) => row.id === id);
    if (!template) return;
    setForm((current) => ({
      ...current, name: template.name || "", description: template.description || "", tasks: (template.tasks || []).join("\n"),
      color: template.color || current.color,
      staffing: templateStaffing(template, days).map((row) => ({ ...row, key: Math.random().toString(36).slice(2) })),
    }));
    setProblem("");
  };
  const saveAsTemplate = async () => {
    if (!form.name.trim()) return setProblem("Bitte einen Namen für den Bereich eingeben.");
    const error = await onSaveTemplate(templateFromArea({ name: form.name, description: form.description, color: form.color,
      tasks: form.tasks.split("\n").map((line) => line.trim()).filter(Boolean), staffing: [...form.staffing, ...shiftStaffingRows(cells, form.shiftStaffing)] }));
    if (error) setProblem(error);
    return null;
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!form.name.trim()) return setProblem("Bitte einen Namen für den Bereich eingeben.");
    const payload = {
      name: form.name.trim(), description: form.description, tasks: form.tasks.split("\n").map((line) => line.trim()).filter(Boolean),
      location_key: form.location_key || null, place: form.place, contact_user_id: form.contact?.id || null,
      contact_phone: form.contact_phone.trim() || null, color: form.color,
      staffing: [...form.staffing.map((row) => ({ id: row.id || null, event_day: row.event_day, start: row.start, end: row.end,
        min: Number(row.min) || 0, want: Math.max(Number(row.want) || 0, Number(row.min) || 0) })), ...shiftStaffingRows(cells, form.shiftStaffing)],
    };
    if (defs.length) {
      const own = defs.filter((def) => form.overrides[def.id]?.mode === "own" && (!form.overrides[def.id].start || !form.overrides[def.id].end));
      if (own.length) return setProblem(`„${own[0].name}“: Bitte Beginn und Ende der eigenen Zeit angeben.`);
      payload.shift_overrides = defs.filter((def) => form.overrides[def.id]?.mode !== "same").map((def) => (form.overrides[def.id].mode === "off"
        ? { shift_id: def.id, off: true } : { shift_id: def.id, start: form.overrides[def.id].start, end: form.overrides[def.id].end }));
    }
    const error = await onSave(payload);
    if (error) setProblem(error);
  };

  return (
    <AdminSheet title={area ? `Bereich ${area.name}` : "Bereich anlegen"} size="lg" onClose={onClose} onSubmit={submit} saving={saving}
      submitLabel={area ? "Speichern" : "Anlegen"} submitTestId="duty-area-save" testId="duty-area-sheet" noValidate
      footer={area ? (
        <>
          <button type="button" onClick={() => onDelete(area)} disabled={saving} data-testid="duty-area-delete"
            className="tls-btn tls-btn--danger inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
            <Trash2 className="h-4 w-4" aria-hidden="true" /> Löschen
          </button>
          {onSaveTemplate ? (
            <button type="button" onClick={saveAsTemplate} disabled={saving} data-testid="duty-area-save-template"
              className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
              <BookmarkPlus className="h-4 w-4" aria-hidden="true" /> Als Vorlage speichern
            </button>
          ) : null}
        </>
      ) : null}>
      {!area && templates.length ? (
        <div className="space-y-2 rounded-sm border border-white/10 bg-[#0A0A0A] p-3" data-testid="duty-area-templates">
          <SelectField label="Aus Vorlage" value={templateId} onChange={pickTemplate} testId="duty-area-template"
            options={[["", "Ohne Vorlage"], ...templates.map((row) => [row.id, row.name])]}
            hint="Füllt Name, Beschreibung, Aufgaben, Farbe und die Besetzung je Event-Tag vor – alles bleibt änderbar." />
          {chosen && onDeleteTemplate ? (
            <button type="button" onClick={async () => { if (await onDeleteTemplate(chosen)) setTemplateId(""); }} disabled={saving} data-testid="duty-area-template-delete"
              className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
              <Trash2 className="h-4 w-4" aria-hidden="true" /> Vorlage „{chosen.name}“ löschen
            </button>
          ) : null}
        </div>
      ) : null}
      <FormSection title="Bereich" plain>
        <TextField label="Name" value={form.name} onChange={(value) => set("name", value)} maxLength={80} required testId="duty-area-name" placeholder="Einlass" />
        <TextAreaField label="Beschreibung" value={form.description} onChange={(value) => set("description", value)} rows={3} testId="duty-area-description" />
        <TextAreaField label="Aufgaben (eine je Zeile)" value={form.tasks} onChange={(value) => set("tasks", value)} rows={4} testId="duty-area-tasks"
          placeholder={"Bänder ausgeben\nTaschen ansehen"} />
        <fieldset className="min-w-0">
          <legend className="tls-type-label text-white/60 mb-1.5">Farbe im Plan</legend>
          <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Farbe im Plan">
            {AREA_COLORS.map((color) => (
              <button key={color} type="button" role="radio" aria-checked={form.color === color} aria-label={`Farbe ${color}`} onClick={() => set("color", color)}
                className={`h-9 w-9 rounded-full border-2 transition-transform duration-fast ease-tls ${form.color === color ? "scale-110 border-white" : "border-transparent hover:scale-105"}`}
                style={{ backgroundColor: color }} />
            ))}
          </div>
        </fieldset>
      </FormSection>
      <FormSection title="Ort und Ansprechperson" plain>
        <FormGrid>
          {(view.event.locations || []).length ? (
            <SelectField label="Standort" value={form.location_key} onChange={(value) => set("location_key", value)} testId="duty-area-location"
              options={[["", "—"], ...view.event.locations.map((place) => [place.key, place.name])]} />
          ) : null}
          <TextField label="Ort (Station, Raum)" value={form.place} onChange={(value) => set("place", value)} maxLength={120} testId="duty-area-place" placeholder="Haupteingang" />
        </FormGrid>
        <PersonPicker purpose="duty_roster" value={form.contact} onChange={(person) => set("contact", person)} label="Ansprechperson" testId="duty-area-contact" />
        <TextField label="Telefon (freiwillig)" type="tel" value={form.contact_phone} onChange={(value) => set("contact_phone", value)} maxLength={40} testId="duty-area-phone"
          hint="Sehen nur die Eingeteilten dieses Bereichs und die Leitung – nie in Mail, Push oder öffentlich." />
      </FormSection>
      {defs.length ? (
        <FormSection title="Schichten in diesem Bereich" plain hint="Zum Beispiel ist die Bar länger offen. Ändern sich die Zeiten, ziehen eingeteilte Dienste mit.">
          <ul className="space-y-3" data-testid="duty-area-overrides">
            {defs.map((def) => {
              const row = form.overrides[def.id];
              const setOverride = (patch) => set("overrides", { ...form.overrides, [def.id]: { ...row, ...patch } });
              return (
                <li key={def.id} className="rounded-sm border border-white/10 p-3" data-testid={`duty-area-override-${def.id}`}>
                  <div className="grid gap-3 sm:grid-cols-[minmax(0,1.4fr)_repeat(2,minmax(0,1fr))] sm:items-end">
                    <SelectField label={`${def.name} (${def.start}–${def.end})`} value={row.mode} onChange={(value) => setOverride({ mode: value })}
                      testId={`duty-area-override-mode-${def.id}`}
                      options={[["same", "Wie die Schicht"], ["own", "Eigene Zeiten"], ["off", "Gilt hier nicht"]]} />
                    {row.mode === "own" ? (
                      <>
                        <TextField label="Von" type="time" value={row.start} onChange={(value) => setOverride({ start: value })} testId={`duty-area-override-start-${def.id}`} />
                        <TextField label="Bis" type="time" value={row.end} onChange={(value) => setOverride({ end: value })} testId={`duty-area-override-end-${def.id}`} />
                      </>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        </FormSection>
      ) : null}
      {cells.length ? (
        <FormSection title="Besetzung je Schicht" plain hint="So viele Personen braucht der Bereich in der Schicht mindestens – und so viele wären gut. Leer heißt ohne Vorgabe.">
          <ShiftStaffing cells={cells} values={form.shiftStaffing} onChange={setShiftStaffing} />
        </FormSection>
      ) : null}
      <FormSection title={cells.length ? "Weitere Zeiträume" : "Besetzung"} plain
        hint={cells.length ? "Für Zeiten außerhalb der Schichten, zum Beispiel ein Ansturm beim Einlass." : "Je Zeitraum: so viele Personen braucht der Bereich mindestens – und so viele wären gut."}>
        {form.staffing.length === 0 && !cells.length ? <p className="tls-type-small text-white/50">Ohne Vorgabe zeigt der Plan nur, wer da ist.</p> : null}
        <ul className="space-y-3">
          {form.staffing.map((row, position) => (
            <li key={row.key} className="rounded-sm border border-white/10 p-3" data-testid={`duty-staffing-${position}`}>
              <div className="grid gap-3 sm:grid-cols-[minmax(0,1.6fr)_repeat(4,minmax(0,1fr))_auto] sm:items-end">
                <SelectField label="Tag" value={row.event_day} onChange={(value) => setRow(row.key, { event_day: value })} options={dayOptions(days)} />
                <TextField label="Von" type="time" value={row.start} onChange={(value) => setRow(row.key, { start: value })} />
                <TextField label="Bis" type="time" value={row.end} onChange={(value) => setRow(row.key, { end: value })} />
                <TextField label="Mindestens" type="number" min={0} max={99} value={row.min} onChange={(value) => setRow(row.key, { min: value })} testId={`duty-staffing-min-${position}`} />
                <TextField label="Wunsch" type="number" min={0} max={99} value={row.want} onChange={(value) => setRow(row.key, { want: value })} testId={`duty-staffing-want-${position}`} />
                <button type="button" onClick={() => set("staffing", form.staffing.filter((item) => item.key !== row.key))} aria-label="Zeitraum entfernen"
                  className="tls-btn tls-btn--quiet inline-flex h-11 w-11 items-center justify-center rounded-sm">
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </li>
          ))}
        </ul>
        <button type="button" onClick={() => set("staffing", [...form.staffing, emptyStaffing(days)])} disabled={!days.length} data-testid="duty-staffing-add"
          className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
          <Plus className="h-4 w-4" aria-hidden="true" /> Zeitraum hinzufügen
        </button>
        {area && onSaveTemplate && form.staffing.length ? (
          <p className="tls-type-small text-white/55" data-testid="duty-area-template-staffing">
            „Als Vorlage speichern“ nimmt die höchste Besetzung: mindestens {highestStaffing(form.staffing).min}, Wunsch {highestStaffing(form.staffing).want}.
          </p>
        ) : null}
      </FormSection>
      {problem ? <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-area-problem">{problem}</p> : null}
    </AdminSheet>
  );
}

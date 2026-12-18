// Dienstplan (#2718): der Reiter „Schichten“ - die Schichten des Events (Früh, Spät, Nacht …, je mit Tagen) und die Schicht-Wünsche
// der Helfer. Schichten gelten in allen Bereichen; eigene Zeiten oder „gilt hier nicht“ stehen am Bereich. Schicht-Sätze („Früh/Spät“)
// lassen sich übernehmen und speichern. Ändern sich die Zeiten einer Schicht, ziehen die eingeteilten Dienste mit - gemeldet wird mit
// „Änderungen veröffentlichen“.
import { useEffect, useState } from "react";
import { AlertTriangle, BookmarkPlus, CalendarCheck, Inbox, Pencil, Plus, Send, Trash2 } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { PersonPicker } from "@/components/tls/PersonPicker";
import { StatusChip } from "@/components/tls/StatusChip";
import { api, formatRequestError } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { viennaDay } from "@/lib/vienna";
import { dayLabel, isExtraDay } from "@/lib/dutyRoster";
import { dayOfKey, defsFromSet, emptyShiftDef, keyLabel, presentKeys, wishRoundText } from "@/lib/dutyShifts";
import { deviceNow } from "@/lib/clock";

/** Höchstens so viele Personen je Abfrage - wie am Server (services/duty_shift_wishes.py, INVITE_MAX). */
export const ASK_MAX = 300;

/** Die vorgeschlagene Frist: drei Tage vor dem ersten Event-Tag - nicht vor heute und nicht nach dem letzten Tag des Plans. */
export function defaultDeadline(firstDay, lastDay, today) {
  if (!firstDay) return today;
  const early = new Date(Date.parse(`${firstDay}T12:00:00Z`) - 3 * 86400000).toISOString().slice(0, 10);
  const pick = early < today ? today : early;
  return lastDay && pick > lastDay ? lastDay : pick;
}

/** „bis Fr 13. März“ - die Frist ist das Ende des gewählten Tages. */
export function deadlineText(value) {
  const at = Date.parse(value);
  return Number.isFinite(at) ? formatWhen(at - 60000, { time: false, relative: false }) : "";
}

/** Die Tage einer Schicht als Text - gespeichert relativ zum Event (#2718), gezeigt mit dem Datum von heute. Einen Tag, den es nicht
 * mehr gibt, nennt der Text als solchen. */
export function daysText(def, days) {
  if (!def.days) return "Alle Tage";
  return def.days.map((key) => {
    const day = dayOfKey(days, key);
    return day ? `${dayLabel(day.date)}${day.title ? ` (${day.title})` : ""}` : `${keyLabel(key)} (gibt es nicht mehr)`;
  }).join(", ");
}

export function DutyShiftsPanel({ view, busy, onEditDefs, onAskWishes, onCloseWishes }) {
  const defs = view.roster.shift_defs || [];
  const days = view.event.days || [];
  const wishes = view.shift_wishes || { rows: [], invited: 0, answered: 0, round: null };
  return (
    <div className="space-y-8" data-testid="duty-shifts-panel">
      <section aria-labelledby="duty-defs-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="min-w-0">
            <h2 id="duty-defs-heading" className="tls-type-section">Schichten</h2>
            <p className="tls-type-small text-white/60">Gelten in allen Bereichen. Eigene Zeiten oder „gilt hier nicht“ stellst du am Bereich ein.</p>
          </div>
          <button type="button" onClick={onEditDefs} disabled={busy || !days.length} data-testid="duty-defs-edit"
            className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
            {defs.length ? <Pencil className="h-4 w-4" aria-hidden="true" /> : <Plus className="h-4 w-4" aria-hidden="true" />}
            {defs.length ? "Schichten bearbeiten" : "Schichten anlegen"}
          </button>
        </div>
        {defs.length ? (
          <ul className="divide-y divide-white/5 rounded-sm border border-white/10 bg-[#121212]" data-testid="duty-defs">
            {defs.map((def) => {
              const own = (view.roster.areas || []).filter((area) => (area.shift_overrides || []).some((row) => row.shift_id === def.id));
              return (
                <li key={def.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 px-4 py-3" data-testid={`duty-def-${def.id}`}>
                  <span className="min-w-[6rem] font-semibold text-white tls-wrap">{def.name}</span>
                  <span className="tabular-nums text-white/85">{def.start}–{def.end}</span>
                  <span className="tls-type-small text-white/55 tls-wrap">{daysText(def, days)}</span>
                  {own.length ? <span className="tls-type-small text-white/55 tls-wrap">Eigene Zeiten in {own.map((area) => area.name).join(", ")}</span> : null}
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="rounded-sm border border-dashed border-white/15 px-5 py-6 text-center">
            <p className="font-semibold text-white">Noch keine Schichten</p>
            <p className="mt-1 tls-type-small text-white/60">Zum Beispiel Früh 08:00–13:00 und Spät 13:00–18:00. Wer nur eine hat, hat den halben Tag frei.</p>
          </div>
        )}
      </section>

      <section aria-labelledby="duty-wishes-heading" className="space-y-3" data-testid="duty-wishes-panel">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="min-w-0">
            <h2 id="duty-wishes-heading" className="tls-type-section">Schicht-Wünsche</h2>
            <p className="tls-type-small text-white/60">Helfer sagen je Tag, welche Schicht passt. Das Raster zeigt es beim Einteilen – entscheiden tust du.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {wishes.round?.open ? (
              <button type="button" onClick={onCloseWishes} disabled={busy} data-testid="duty-wishes-close"
                className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Abfrage beenden</button>
            ) : null}
            <button type="button" onClick={onAskWishes} disabled={busy || !defs.length} data-testid="duty-wishes-ask"
              className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
              <Send className="h-4 w-4" aria-hidden="true" /> {wishes.round ? "Noch einmal abfragen" : "Schicht-Wünsche abfragen"}
            </button>
          </div>
        </div>
        {!defs.length ? <p className="tls-type-small text-white/50">Erst Schichten anlegen – dann können Helfer wählen.</p> : null}
        {wishes.round ? (
          <p className="flex flex-wrap items-center gap-2 tls-type-small text-white/75" data-testid="duty-wishes-state">
            <StatusChip kind={wishes.round.open ? "waiting" : "done"} label={wishes.round.open ? "Läuft" : "Beendet"} />
            {wishRoundText(wishes, deadlineText)}
          </p>
        ) : null}
        <WishTable view={view} />
      </section>
    </div>
  );
}

function WishTable({ view }) {
  const wishes = view.shift_wishes || { rows: [] };
  if (!wishes.rows.length) return null;
  const days = view.event.days || [];
  const titles = Object.fromEntries(days.map((day) => [day.date, day.title]));
  return (
    <div className="space-y-4" data-testid="duty-wish-table">
      {(wishes.days || []).map((date) => {
        const rows = wishes.rows.filter((row) => row.event_day === date);
        return (
          <section key={date} aria-label={dayLabel(date)} className="rounded-sm border border-white/10 bg-[#121212]">
            <h3 className="border-b border-white/10 px-4 py-2 tls-type-label text-white/70">{dayLabel(date)}{titles[date] ? ` · ${titles[date]}` : ""}</h3>
            <ul className="divide-y divide-white/5">
              {rows.map((row) => (
                <li key={row.user_id} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-4 py-2.5" data-testid={`duty-wish-row-${row.user_id}-${date}`}>
                  <span className="min-w-[8rem] font-semibold text-white tls-wrap">{row.name}</span>
                  <span className={`tls-type-small ${row.choice === "cannot" ? "text-warn" : row.choice ? "text-white/85" : "text-white/45"}`}>
                    {row.choice_label || "Noch keine Antwort"}
                  </span>
                  {row.note ? <span className="basis-full tls-type-small text-white/60 tls-wrap">„{row.note}“</span> : null}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

/** Die Schichten bearbeiten - Name, von–bis (Ende vor Beginn heißt nach Mitternacht) und an welchen Tagen. */
export function DutyShiftDefsSheet({ view, saving = false, onClose, onSave }) {
  const days = view.event.days || [];
  // Tage relativ zum Event (#2718): im Formular nur die, die es im Plan gibt. Fehlt einer (`lost`), stehen die Tage trotzdem zur
  // Wahl; solange die Leitung sie nicht anfasst (`touched`), geht die Schicht unverändert zurück - eine kaputte Schicht hält das
  // Speichern der anderen nie auf (Review #2718, N2).
  const [rows, setRows] = useState(() => (view.roster.shift_defs || []).map((def) => {
    const present = presentKeys(def, days);
    return { ...def, key: def.id, days: present, stored: def.days, touched: false,
      lost: def.days ? def.days.filter((value) => !dayOfKey(days, value)) : [] };
  }));
  const [sets, setSets] = useState([]);
  const [setName, setSetName] = useState("");
  const [problem, setProblem] = useState("");
  const [saved, setSaved] = useState("");
  useEffect(() => {
    api.get("/admin/duty-shift-sets").then(({ data }) => setSets(data?.sets || []), () => setSets([]));
  }, []);
  const set = (key, patch) => { setRows((current) => current.map((row) => (row.key === key ? { ...row, ...patch } : row))); setProblem(""); };
  const toggleDay = (row, dayKey) => {
    const current = row.days || days.map((day) => day.key);
    const next = current.includes(dayKey) ? current.filter((value) => value !== dayKey) : [...current, dayKey];
    set(row.key, { days: next.length === days.length ? null : next, touched: true });
  };
  // Was gespeichert wird: Mit nur einem Tag im Plan heißt jede Wahl „alle Tage“; unberührt bleibt die Schicht, wie sie war.
  const daysToSend = (row) => {
    if (days.length <= 1) return null;
    return row.touched ? row.days : (row.stored ?? null);
  };
  const fromSet = (id) => {
    const chosen = sets.find((row) => row.id === id);
    if (!chosen) return;
    setRows(defsFromSet(chosen));
    setProblem("");
  };
  const saveSet = async () => {
    const name = setName.trim();
    if (!name) return setProblem("Bitte einen Namen für den Schicht-Satz eingeben.");
    try {
      const { data } = await api.post("/admin/duty-shift-sets", { name, shifts: rows.map(({ name: label, start, end }) => ({ name: label, start, end })) });
      setSets(data.sets || []);
      setSaved(data.updated ? `Schicht-Satz „${name}“ aktualisiert.` : `Als Schicht-Satz „${name}“ gespeichert.`);
      setSetName("");
    } catch (err) {
      setProblem(formatRequestError(err, "Der Schicht-Satz konnte nicht gespeichert werden."));
    }
    return null;
  };
  const submit = async (event) => {
    event.preventDefault();
    const empty = rows.find((row) => !row.name.trim() || !row.start || !row.end);
    if (empty) return setProblem("Jede Schicht braucht Name, Beginn und Ende.");
    const noDay = rows.find((row) => Array.isArray(daysToSend(row)) && !daysToSend(row).length);
    if (noDay) return setProblem(`„${noDay.name.trim()}“: Bitte mindestens einen Tag wählen.`);
    const error = await onSave(rows.map((row) => ({ id: row.id || null, name: row.name.trim(), start: row.start, end: row.end, days: daysToSend(row) })));
    if (error) setProblem(error);
    return null;
  };
  return (
    <AdminSheet title="Schichten" size="lg" onClose={onClose} onSubmit={submit} saving={saving} noValidate testId="duty-defs-sheet" submitTestId="duty-defs-save">
      {sets.length ? (
        <SelectField label="Aus Schicht-Satz" value="" onChange={fromSet} testId="duty-defs-set"
          options={[["", "Schicht-Satz wählen"], ...sets.map((row) => [row.id, `${row.name} (${row.shifts.map((item) => item.name).join(", ")})`])]}
          hint="Ersetzt die Liste unten – gespeichert wird erst mit „Speichern“." />
      ) : null}
      <FormSection title="Schichten des Events" plain hint="Früher als „Von“ heißt: nach Mitternacht. Ändern sich Zeiten, ziehen eingeteilte Dienste mit.">
        {!rows.length ? <p className="tls-type-small text-white/50">Noch keine Schicht – unten „Schicht hinzufügen“.</p> : null}
        <ul className="space-y-3">
          {rows.map((row, position) => (
            <li key={row.key} className="space-y-3 rounded-sm border border-white/10 p-3" data-testid={`duty-def-row-${position}`}>
              <div className="grid gap-3 sm:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end">
                <TextField label="Name" value={row.name} onChange={(value) => set(row.key, { name: value })} maxLength={40} placeholder="Früh" testId={`duty-def-name-${position}`} />
                <TextField label="Von" type="time" value={row.start} onChange={(value) => set(row.key, { start: value })} testId={`duty-def-start-${position}`} />
                <TextField label="Bis" type="time" value={row.end} onChange={(value) => set(row.key, { end: value })} testId={`duty-def-end-${position}`} />
                <button type="button" onClick={() => setRows((current) => current.filter((item) => item.key !== row.key))} aria-label={`Schicht ${row.name || position + 1} entfernen`}
                  className="tls-btn tls-btn--quiet inline-flex h-11 w-11 items-center justify-center rounded-sm" data-testid={`duty-def-remove-${position}`}>
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
              {row.lost?.length && !row.touched ? (
                <p className="flex items-start gap-1.5 tls-type-small text-white" role="status" data-testid={`duty-def-lost-${position}`}>
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" aria-hidden="true" />
                  {row.lost.map(keyLabel).join(", ")} gibt es nicht mehr – {days.length > 1 ? "Tage neu wählen oder so lassen." : "mit „Speichern“ gilt die Schicht am Tag des Plans."}
                </p>
              ) : null}
              {days.length > 1 || row.lost?.length ? (
                <fieldset className="min-w-0">
                  <legend className="mb-1.5 tls-type-label text-white/60">Tage {row.days && days.length > 1 ? "" : "· alle"}</legend>
                  <div className="flex flex-wrap gap-2">
                    {days.map((day) => {
                      const on = !row.days || row.days.includes(day.key);
                      return (
                        <button key={day.date} type="button" aria-pressed={on} onClick={() => toggleDay(row, day.key)} data-testid={`duty-def-day-${position}-${day.date}`}
                          className={`inline-flex min-h-11 items-center rounded-sm border px-3 tls-type-small transition-[background-color,border-color] duration-fast ease-tls ${on ? "border-brand/60 bg-brand/10 text-white" : "border-white/10 text-white/55 hover:text-white"}`}>
                          {dayLabel(day.date)}{isExtraDay(day) ? ` · ${day.title}` : ""}
                        </button>
                      );
                    })}
                  </div>
                </fieldset>
              ) : null}
            </li>
          ))}
        </ul>
        <button type="button" onClick={() => setRows((current) => [...current, emptyShiftDef()])} disabled={rows.length >= 12} data-testid="duty-def-add"
          className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
          <Plus className="h-4 w-4" aria-hidden="true" /> Schicht hinzufügen
        </button>
      </FormSection>
      {rows.length ? (
        <FormSection title="Als Schicht-Satz speichern" plain hint="Für das nächste Event – ohne Tage. Ein vorhandener Name wird aktualisiert.">
          <FormGrid>
            <TextField label="Name des Satzes" value={setName} onChange={setSetName} maxLength={80} placeholder="Früh/Spät" testId="duty-defs-set-name" />
            <div className="flex items-end">
              <button type="button" onClick={saveSet} disabled={saving} data-testid="duty-defs-set-save"
                className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-3 tls-type-label">
                <BookmarkPlus className="h-4 w-4" aria-hidden="true" /> Als Satz speichern
              </button>
            </div>
          </FormGrid>
          {saved ? <p className="tls-type-small text-ok" role="status">{saved}</p> : null}
        </FormSection>
      ) : null}
      {problem ? <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-defs-problem">{problem}</p> : null}
    </AdminSheet>
  );
}

/** „Schicht-Wünsche abfragen“: Tage, Frist, wer eingeladen wird (bisher Eingeteilte, Personensuche, früherer Plan) und ob auch eine
 * Mail rausgeht. Glocke und Push gehen immer (Thema „Dienstplan“, nach den Einstellungen der Person). */
export function DutyWishAskSheet({ view, saving = false, onClose, onSave }) {
  const days = view.event.days || [];
  const assigned = new Set((view.shifts || []).filter((shift) => shift.kind === "duty").map((shift) => shift.user_id)).size;
  const eventDays = days.filter((day) => !isExtraDay(day));
  const lastDay = days[days.length - 1]?.date || "";
  // Der Wiener Tag (Review #2718) - kurz nach Mitternacht in Wien ist in UTC noch gestern.
  const today = viennaDay(deviceNow());
  const [form, setForm] = useState(() => ({
    days: (eventDays.length ? eventDays : days).map((day) => day.date),
    deadline: defaultDeadline(eventDays[0]?.date || days[0]?.date || "", lastDay, today),
    include_assigned: assigned > 0, people: [], from_event_id: "", mail: false,
  }));
  const [sources, setSources] = useState([]);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    api.get(`/admin/events/${encodeURIComponent(view.event.id)}/duty/wish-sources`).then(({ data }) => setSources(data?.sources || []), () => setSources([]));
  }, [view.event.id]);
  const set = (key, value) => { setForm((current) => ({ ...current, [key]: value })); setProblem(""); };
  const toggleDay = (date) => set("days", form.days.includes(date) ? form.days.filter((value) => value !== date) : [...form.days, date]);
  const source = sources.find((row) => row.event_id === form.from_event_id);
  const total = (form.include_assigned ? assigned : 0) + form.people.length + (source?.people || 0);
  const submit = async (event) => {
    event.preventDefault();
    if (!form.days.length) return setProblem("Bitte mindestens einen Tag wählen.");
    if (!form.deadline) return setProblem("Bitte eine Frist wählen.");
    if (!total) return setProblem("Bitte mindestens eine Person einladen.");
    const error = await onSave({ days: form.days, deadline: form.deadline, include_assigned: form.include_assigned, mail: form.mail,
      user_ids: form.people.map((person) => person.id), from_event_id: form.from_event_id || null });
    if (error) setProblem(error);
    return null;
  };
  return (
    <AdminSheet title="Schicht-Wünsche abfragen" size="lg" onClose={onClose} onSubmit={submit} saving={saving} noValidate testId="duty-ask-sheet"
      submitTestId="duty-ask-send" submitLabel="Abfrage senden" savingLabel="Sende …">
      <FormSection title="Für welche Tage" plain>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Tage">
          {days.map((day) => {
            const on = form.days.includes(day.date);
            return (
              <button key={day.date} type="button" aria-pressed={on} onClick={() => toggleDay(day.date)} data-testid={`duty-ask-day-${day.date}`}
                className={`inline-flex min-h-11 items-center rounded-sm border px-3 tls-type-small transition-[background-color,border-color] duration-fast ease-tls ${on ? "border-brand/60 bg-brand/10 text-white" : "border-white/10 text-white/55 hover:text-white"}`}>
                {dayLabel(day.date)}{day.title ? ` · ${day.title}` : ""}
              </button>
            );
          })}
        </div>
        <TextField label="Antworten bis (einschließlich)" type="date" value={form.deadline} onChange={(value) => set("deadline", value)} min={today} max={lastDay}
          testId="duty-ask-deadline" hint="Gilt je Person. Wer schon gefragt wurde, behält seine Frist – eine spätere verlängert sie (mit kurzer Nachricht)." />
      </FormSection>
      <FormSection title="Wer gefragt wird" plain hint="Alles lässt sich kombinieren. Wer schon gefragt wurde, behält seine Antworten. Nach „Abfrage beenden“ öffnet sie sich nur für die, die du hier neu fragst.">
        <label className="flex min-h-11 items-center gap-3 text-white">
          <input type="checkbox" checked={form.include_assigned} onChange={(event) => set("include_assigned", event.target.checked)} disabled={!assigned}
            className="h-5 w-5 accent-brand" data-testid="duty-ask-assigned" />
          <span>Alle bisher Eingeteilten ({assigned})</span>
        </label>
        {sources.length ? (
          <SelectField label="Alle aus einem früheren Dienstplan" value={form.from_event_id} onChange={(value) => set("from_event_id", value)} testId="duty-ask-source"
            options={[["", "Keinen"], ...sources.map((row) => [row.event_id, `${row.name} (${row.people === 1 ? "1 Person" : `${row.people} Personen`})`])]} />
        ) : null}
        <PersonPicker purpose="duty_roster" value={null} onChange={(person) => person && !form.people.some((row) => row.id === person.id) && set("people", [...form.people, person])}
          label="Einzelne Personen" hint="Mehrere nacheinander wählen." testId="duty-ask-person" />
        {form.people.length ? (
          <ul className="flex flex-wrap gap-2" aria-label="Gewählte Personen">
            {form.people.map((person) => (
              <li key={person.id} className="inline-flex min-h-11 items-center gap-1 rounded-sm border border-white/10 pl-3">
                <span className="tls-type-small text-white tls-wrap">{person.name}</span>
                <button type="button" onClick={() => set("people", form.people.filter((row) => row.id !== person.id))} aria-label={`${person.name} entfernen`}
                  className="tls-btn tls-btn--quiet inline-flex h-11 w-11 items-center justify-center rounded-sm"><Trash2 className="h-4 w-4" aria-hidden="true" /></button>
              </li>
            ))}
          </ul>
        ) : null}
      </FormSection>
      <FormSection title="Benachrichtigung" plain>
        <p className="flex items-start gap-2 tls-type-small text-white/70"><Inbox className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          Glocke und Push gehen an alle Gefragten – nach ihren Einstellungen zum Thema „Dienstplan“.</p>
        <label className="flex min-h-11 items-center gap-3 text-white">
          <input type="checkbox" checked={form.mail} onChange={(event) => set("mail", event.target.checked)} className="h-5 w-5 accent-brand" data-testid="duty-ask-mail" />
          <span>Auch per Mail</span>
        </label>
      </FormSection>
      <p className="flex items-center gap-2 tls-type-small text-white/70" data-testid="duty-ask-total">
        <CalendarCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
        Bis zu {total === 1 ? "1 Person" : `${total} Personen`} (doppelte zählen einmal) · {form.days.length === 1 ? "1 Tag" : `${form.days.length} Tage`}
      </p>
      {/* Der Server nimmt höchstens 300 Personen je Abfrage - die Seite sagt es vorher (Review #2718). Doppelte zählen dort einmal,
          darum nur eine Warnung und keine Sperre. */}
      {total > ASK_MAX ? (
        <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="status" data-testid="duty-ask-limit">
          Höchstens {ASK_MAX} Personen je Abfrage. Gibt es keine Doppelten, lehnt der Server ab – dann in zwei Abfragen aufteilen.
        </p>
      ) : null}
      {problem ? <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-ask-problem">{problem}</p> : null}
    </AdminSheet>
  );
}

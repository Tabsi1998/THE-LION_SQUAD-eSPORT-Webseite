// Dienstplan (#2635, Stufe 4, Teil 1): der Reiter „Geleistet“ - nach dem Beginn eines Dienstes hält die Leitung fest, was wirklich war.
// Oben die Summe je Person (Stunden, nicht erschienen), darunter je Tag die begonnenen Dienste mit „Geleistet“, „Nicht erschienen“,
// „Zeit ändern“ und „Zurücksetzen“. Das ist kein Umplanen: keine neue Fassung, keine Nachricht. Ein erfasster Dienst lässt sich erst
// nach dem Zurücksetzen verschieben oder entfernen. Die Stunden gelöschter Konten stehen gesammelt unter „Gelöschtes Konto“.
import { useState } from "react";
import { Check, CheckCheck, Clock, RotateCcw, UserX } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { INPUT_CLASS } from "@/components/tls/FormFields";
import { StatusChip } from "@/components/tls/StatusChip";
import { dayLabel, durationText, rangeText } from "@/lib/dutyRoster";
import { DONE_CHIP, MINUTES_MAX, doneGroups, doneKey, parseMinutes } from "@/lib/dutyDone";

export function DutyDonePanel({ view, busy, onMark, onMarkAll, onEditMinutes }) {
  const { groups, later, openIds } = doneGroups(view);
  const summary = view.done || { open: 0, minutes: 0, done: 0, no_show: 0, people: [] };
  if (view.roster.published_version == null) {
    return (
      <div className="rounded-sm border border-dashed border-white/15 px-5 py-8 text-center" data-testid="duty-done-unpublished">
        <p className="font-semibold text-white">Noch nichts zu erfassen</p>
        <p className="mt-1 tls-type-small text-white/60">Geleistete Dienste hältst du fest, sobald der Plan veröffentlicht ist und ein Dienst begonnen hat.</p>
      </div>
    );
  }
  return (
    <div className="space-y-8" data-testid="duty-done">
      <section aria-labelledby="duty-done-sum" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="duty-done-sum" className="tls-type-label text-white/70">Stunden je Person</h2>
          {openIds.length ? (
            <button type="button" onClick={() => onMarkAll(openIds)} disabled={busy} data-testid="duty-done-all"
              className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
              <CheckCheck className="h-4 w-4" aria-hidden="true" /> Alle offenen als geleistet ({openIds.length})
            </button>
          ) : null}
        </div>
        <p className="tls-type-small tabular-nums text-white/70" data-testid="duty-done-summary">
          {summary.done === 1 ? "1 Dienst" : `${summary.done} Dienste`} geleistet · {durationText(summary.minutes)}
          {summary.no_show ? ` · ${summary.no_show} nicht erschienen` : ""}
          {summary.open ? ` · ${summary.open} offen` : ""}
        </p>
        {summary.people.length ? (
          <ul className="divide-y divide-white/5 rounded-sm border border-white/10 bg-[#121212]" data-testid="duty-done-people">
            {summary.people.map((row) => (
              <li key={row.user_id || "geloescht"} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-2.5">
                <span className="min-w-0 font-semibold text-white tls-wrap">{row.name}</span>
                <span className="tls-type-small tabular-nums text-white/70">
                  {row.done ? `${row.done === 1 ? "1 Dienst" : `${row.done} Dienste`} · ${durationText(row.minutes)}` : ""}
                  {row.done && row.no_show ? " · " : ""}
                  {row.no_show ? `${row.no_show} nicht erschienen` : ""}
                </span>
              </li>
            ))}
          </ul>
        ) : <p className="tls-type-small text-white/55">Noch nichts erfasst.</p>}
      </section>

      {groups.map((group) => (
        <section key={group.date} aria-labelledby={`duty-done-day-${group.date}`} className="space-y-3" data-testid={`duty-done-day-${group.date}`}>
          <h2 id={`duty-done-day-${group.date}`} className="tls-type-label text-white/70">{dayLabel(group.date)}</h2>
          <ul className="space-y-3">
            {group.rows.map((shift) => (
              <DoneRow key={shift.id} shift={shift} busy={busy} onMark={onMark} onEditMinutes={onEditMinutes} />
            ))}
          </ul>
        </section>
      ))}
      {!groups.length ? (
        <p className="rounded-sm border border-dashed border-white/15 px-5 py-6 text-center tls-type-small text-white/60" data-testid="duty-done-none">
          Noch hat kein Dienst begonnen.
        </p>
      ) : null}
      {later ? (
        <p className="tls-type-small text-white/55" data-testid="duty-done-later">
          {later === 1 ? "1 Dienst hat" : `${later} Dienste haben`} noch nicht begonnen – sie erscheinen hier ab ihrem Beginn.
        </p>
      ) : null}
    </div>
  );
}

function DoneRow({ shift, busy, onMark, onEditMinutes }) {
  const key = doneKey(shift);
  const chip = DONE_CHIP[key];
  return (
    <li className="rounded-sm border border-white/10 bg-[#121212] p-4" data-testid={`duty-done-row-${shift.id}`} data-state={key}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <p className="font-semibold text-white tls-wrap">{shift.name}</p>
          <p className="tls-type-small tabular-nums text-white/65 tls-wrap">
            {rangeText(shift.start_at, shift.end_at)} · {shift.area_name} · geplant {durationText(shift.planned_minutes)}
          </p>
        </div>
        <StatusChip kind={chip.kind} label={key === "done" ? `${chip.label} · ${durationText(shift.done_minutes)}` : chip.label}
          testId={`duty-done-state-${shift.id}`} />
      </div>
      {shift.gone ? (
        <p className="mt-3 tls-type-small text-white/55" data-testid={`duty-done-gone-${shift.id}`}>
          Konto gelöscht – nur noch lesbar. Die Stunden zählen unter „Gelöschtes Konto“.
        </p>
      ) : (
      <div className="mt-3 flex flex-wrap gap-2">
        {key !== "done" ? (
          <button type="button" onClick={() => onMark([{ shift_id: shift.id, state: "done" }])} disabled={busy} data-testid={`duty-done-mark-${shift.id}`}
            className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
            <Check className="h-4 w-4" aria-hidden="true" /> Geleistet
          </button>
        ) : (
          <button type="button" onClick={() => onEditMinutes(shift)} disabled={busy} data-testid={`duty-done-minutes-${shift.id}`}
            className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
            <Clock className="h-4 w-4" aria-hidden="true" /> Zeit ändern
          </button>
        )}
        {key !== "no_show" ? (
          <button type="button" onClick={() => onMark([{ shift_id: shift.id, state: "no_show" }])} disabled={busy} data-testid={`duty-done-noshow-${shift.id}`}
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
            <UserX className="h-4 w-4" aria-hidden="true" /> Nicht erschienen
          </button>
        ) : null}
        {key !== "open" ? (
          <button type="button" onClick={() => onMark([{ shift_id: shift.id, state: null }])} disabled={busy} data-testid={`duty-done-reset-${shift.id}`}
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
            <RotateCcw className="h-4 w-4" aria-hidden="true" /> Zurücksetzen
          </button>
        ) : null}
      </div>
      )}
    </li>
  );
}

/** „Zeit ändern“: die geleisteten Minuten - später gekommen, länger geblieben. Vorgabe war die Dauer ohne Pausen. */
export function DutyDoneMinutesSheet({ shift, saving = false, onClose, onSave }) {
  const [value, setValue] = useState(String(shift.done_minutes ?? shift.planned_minutes ?? ""));
  const [problem, setProblem] = useState("");
  const minutes = parseMinutes(value);
  const submit = async (event) => {
    event.preventDefault();
    if (minutes == null) return setProblem(`Bitte ganze Minuten von 1 bis ${MINUTES_MAX} eintragen.`);
    const error = await onSave(minutes);
    if (error) setProblem(error);
    return null;
  };
  return (
    <AdminSheet title="Geleistete Zeit" onClose={onClose} onSubmit={submit} saving={saving} submitTestId="duty-done-minutes-submit"
      testId="duty-done-minutes-sheet" noValidate>
      <div className="space-y-1">
        <p className="font-semibold text-white tls-wrap">{shift.name}</p>
        <p className="tls-type-small tabular-nums text-white/65 tls-wrap">{rangeText(shift.start_at, shift.end_at)} · {shift.area_name}</p>
        <p className="tls-type-small tabular-nums text-white/55">Geplant ohne Pausen: {durationText(shift.planned_minutes)}</p>
      </div>
      <label className="block min-w-0">
        <span className="tls-type-label mb-1.5 block text-white/60">Minuten</span>
        <input type="number" inputMode="numeric" min={1} max={MINUTES_MAX} step={1} value={value} data-testid="duty-done-minutes-input"
          onChange={(event) => { setValue(event.target.value); setProblem(""); }} className={`${INPUT_CLASS} tabular-nums`} />
        <span className="mt-1 block tls-type-small tabular-nums text-white/45">{minutes != null ? `= ${durationText(minutes)}` : " "}</span>
      </label>
      {problem ? <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-done-minutes-problem">{problem}</p> : null}
    </AdminSheet>
  );
}

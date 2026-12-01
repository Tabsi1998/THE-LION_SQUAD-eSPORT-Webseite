// Dienstplan (#2718): eine Zelle des Schicht-Rasters - mehrere Personen in einem Schritt einteilen. Oben, wer schon da ist; darunter
// die Schicht-Wünsche dieses Tages zum Antippen (passt zuerst, „kann nicht“ zuletzt - ein Hinweis, nie eine Sperre) und die
// Personensuche für alle anderen. Wer zur selben Zeit schon Dienst hat, steht mit Grund in der Auswahl und hält „Einteilen“ an - der
// Server würde es ohnehin sperren (alles oder nichts).
import { useMemo, useState } from "react";
import { AlertTriangle, Check, X } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { PersonPicker } from "@/components/tls/PersonPicker";
import { dayLabel, rangeText } from "@/lib/dutyRoster";
import { busyAt, cellClock, cellStaffing, wishFit, wishWord, wishesOfDay } from "@/lib/dutyShifts";

const FIT_ORDER = { match: 0, open: 1, other: 2, cannot: 3 };

export function DutyShiftCellSheet({ view, day, area, shift, cell, saving = false, onClose, onSave }) {
  const [chosen, setChosen] = useState([]);
  const [problem, setProblem] = useState("");
  const wishes = useMemo(() => wishesOfDay(view, day.date), [view, day.date]);
  const here = new Set(cell.user_ids || []);
  const names = Object.fromEntries((view.people || []).map((person) => [person.id, person.name]));
  const assigned = (cell.block_ids || []).map((id) => (view.shifts || []).find((shift) => shift.id === id)).filter(Boolean);
  const suggestions = [...wishes.values()].filter((row) => !here.has(row.user_id))
    .map((row) => ({ ...row, fit: wishFit(row, shift.id) }))
    .sort((a, b) => FIT_ORDER[a.fit] - FIT_ORDER[b.fit] || String(a.name).localeCompare(String(b.name), "de"));
  const picked = new Set(chosen.map((person) => person.id));
  const toggle = (person) => {
    setProblem("");
    setChosen((current) => (current.some((row) => row.id === person.id) ? current.filter((row) => row.id !== person.id) : [...current, person]));
  };
  const add = (person) => {
    if (!person) return;
    setProblem("");
    if (here.has(person.id)) return setProblem(`${person.name} ist in dieser Schicht schon eingeteilt.`);
    setChosen((current) => (current.some((row) => row.id === person.id) ? current : [...current, person]));
    return null;
  };
  const notes = chosen.map((person) => {
    const clash = busyAt(view, person.id, cell);
    const wish = wishes.get(person.id);
    return { person, clash, wish, fit: wishFit(wish, shift.id) };
  });
  const blocked = notes.filter((row) => row.clash);
  const staffing = cellStaffing(cell);

  const submit = async (event) => {
    event.preventDefault();
    if (!chosen.length) return setProblem("Bitte mindestens eine Person wählen.");
    if (blocked.length) return setProblem("Bitte zuerst die Personen mit Überschneidung aus der Auswahl nehmen.");
    const error = await onSave(chosen.map((person) => ({ user_id: person.id, area_id: area.id, event_day: day.date, shift_id: shift.id })));
    if (error) setProblem(error);
    return null;
  };
  const count = chosen.length;
  return (
    <AdminSheet title={`${shift.name} · ${area.name}`} eyebrow={`${dayLabel(day.date)} · ${cellClock(cell)}`} size="lg" onClose={onClose} onSubmit={submit}
      saving={saving} submitDisabled={!count || blocked.length > 0} noValidate testId="duty-cell-sheet" submitTestId="duty-cell-save"
      submitLabel={count === 1 ? "1 Person einteilen" : count ? `${count} Personen einteilen` : "Einteilen"} savingLabel="Teile ein …">
      <p className="tls-type-small text-white/70" data-testid="duty-cell-summary">
        <span className="font-semibold text-white tabular-nums">{staffing.number}</span> {staffing.word}
        {assigned.length ? ` · eingeteilt: ${assigned.map((row) => row.name).join(", ")}` : " · noch niemand eingeteilt"}
      </p>

      {suggestions.length ? (
        <section aria-labelledby="duty-cell-wishes" className="space-y-2" data-testid="duty-cell-wishes">
          <h3 id="duty-cell-wishes" className="tls-type-label text-white/70">Aus den Schicht-Wünschen</h3>
          <p className="tls-type-small text-white/55">Antippen wählt aus. Die Wünsche helfen beim Einteilen – entscheiden tust du.</p>
          <ul className="grid gap-2 sm:grid-cols-2">
            {suggestions.map((row) => {
              const on = picked.has(row.user_id);
              return (
                <li key={row.user_id}>
                  <button type="button" onClick={() => toggle({ id: row.user_id, name: row.name })} aria-pressed={on}
                    data-testid={`duty-cell-wish-${row.user_id}`} data-fit={row.fit}
                    className={`flex min-h-11 w-full items-start gap-2 rounded-sm border px-3 py-2 text-left transition-[background-color,border-color] duration-fast ease-tls ${on ? "border-[#29B6E8] bg-[#29B6E8]/10" : "border-white/10 hover:bg-white/[0.04]"}`}>
                    <span className={`mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-sm border ${on ? "border-[#29B6E8] bg-[#29B6E8] text-black" : "border-white/40"}`} aria-hidden="true">
                      {on ? <Check className="h-3 w-3" /> : null}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block tls-type-small font-semibold text-white tls-wrap">{row.name}</span>
                      <span className={`block tls-type-small ${row.fit === "cannot" ? "text-warn" : row.fit === "match" ? "text-ok" : "text-white/55"}`}>{wishWord(row)}</span>
                      {row.note ? <span className="block tls-type-small text-white/60 tls-wrap">„{row.note}“</span> : null}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      <PersonPicker purpose="duty_roster" value={null} onChange={add} label={suggestions.length ? "Weitere Personen" : "Personen"}
        hint="Alle Konten – Mitglieder und Community. Mehrere nacheinander wählen." testId="duty-cell-person" />

      <section aria-labelledby="duty-cell-chosen" className="space-y-2" data-testid="duty-cell-chosen">
        <h3 id="duty-cell-chosen" className="tls-type-label text-white/70">Ausgewählt ({count})</h3>
        {count ? (
          <ul className="space-y-2">
            {notes.map(({ person, clash, wish, fit }) => (
              <li key={person.id} className={`flex items-start gap-3 rounded-sm border px-3 py-2 ${clash ? "border-warn/60 bg-warn/10" : "border-white/10"}`}
                data-testid={`duty-cell-chosen-${person.id}`}>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold text-white tls-wrap">{person.name || names[person.id] || "Person"}</span>
                  {clash ? (
                    <span className="flex items-start gap-1.5 tls-type-small text-white">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" aria-hidden="true" />
                      Hat zu dieser Zeit schon Dienst ({rangeText(clash.start_at, clash.end_at)}) – zwei Dienste gleichzeitig gehen nicht.
                    </span>
                  ) : wish && fit !== "match" ? (
                    <span className={`block tls-type-small ${fit === "cannot" ? "text-warn" : "text-white/55"}`}>{fit === "cannot" ? "Hat „kann nicht“ angegeben – geht trotzdem." : wishWord(wish)}</span>
                  ) : null}
                </span>
                <button type="button" onClick={() => toggle(person)} aria-label={`${person.name} aus der Auswahl nehmen`}
                  className="tls-btn tls-btn--quiet inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-sm">
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        ) : <p className="tls-type-small text-white/50">Noch niemand ausgewählt.</p>}
      </section>
      {problem ? <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-cell-problem">{problem}</p> : null}
    </AdminSheet>
  );
}

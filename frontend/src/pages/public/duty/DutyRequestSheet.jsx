// „Änderung wünschen“ in „Mein Dienst“ (#2635, Stufe 2): Eingeteilte wählen, was sie sich wünschen - andere Zeit, anderer Bereich,
// Tausch mit einer Person, kann nicht, Sonstiges - und schreiben bei Bedarf einen Grund dazu (höchstens 500 Zeichen). Der Server prüft
// alles noch einmal und sagt Fehler in einem Satz; das Blatt zeigt ihn unten. Am Handy von unten, am PC rechts (SideSheet).
import { useId, useMemo, useState } from "react";
import { SideSheet } from "@/components/tls/SideSheet";
import { INPUT_CLASS, SelectField, TextField } from "@/components/tls/FormFields";
import { REASON_MAX, dayLabel, dayOptions, durationText, rangeText, requestKindsFor, resolveShift } from "@/lib/dutyRoster";

export function DutyRequestSheet({ block, area, areas = [], days = [], swaps = [], areaNames = {}, saving = false, onClose, onSubmit }) {
  const kinds = requestKindsFor(block);
  const reasonId = useId();
  const [form, setForm] = useState(() => ({
    kind: kinds[0].key, event_day: block.event_day, start: block.start || "", end: block.end || "",
    area_id: "", swap_shift_id: "", reason: "",
  }));
  const [problem, setProblem] = useState("");
  const set = (key, value) => { setForm((current) => ({ ...current, [key]: value })); setProblem(""); };
  const kind = kinds.find((row) => row.key === form.kind) || kinds[0];
  const day = days.find((row) => row.date === form.event_day);
  const resolved = useMemo(() => (form.kind === "time" && day && form.start && form.end ? resolveShift(day, form.start, form.end) : null),
    [form.kind, day, form.start, form.end]);
  const otherAreas = areas.filter((row) => row.wishable !== false && row.id !== block.area_id);
  const reasonLeft = REASON_MAX - form.reason.length;

  const submit = async (event) => {
    event.preventDefault();
    const reason = form.reason.trim();
    if (kind.reason && !reason) return setProblem("Bitte schreib kurz dazu, worum es geht.");
    const payload = { shift_id: block.id, kind: form.kind, reason: reason || null };
    if (form.kind === "time") {
      if (!resolved || resolved.error) return setProblem(resolved?.error || "Bitte Beginn und Ende angeben.");
      Object.assign(payload, { event_day: form.event_day, start: form.start, end: form.end });
    }
    if (form.kind === "area") {
      if (!form.area_id) return setProblem("Bitte einen Bereich wählen.");
      payload.area_id = form.area_id;
    }
    if (form.kind === "swap") {
      if (!form.swap_shift_id) return setProblem("Bitte einen Dienst zum Tauschen wählen.");
      payload.swap_shift_id = form.swap_shift_id;
    }
    const error = await onSubmit(payload);
    if (error) setProblem(error);
  };

  return (
    <SideSheet title="Änderung wünschen" onClose={onClose} testId="duty-request-sheet"
      footer={(
        <>
          <button type="button" onClick={onClose} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Abbrechen</button>
          <button type="submit" form="duty-request-form" disabled={saving} data-testid="duty-request-submit"
            className="tls-btn tls-btn--primary ml-auto inline-flex min-h-11 items-center rounded-sm px-5 tls-type-label">
            {saving ? "Sende …" : "Wunsch abgeben"}
          </button>
        </>
      )}>
      <form id="duty-request-form" onSubmit={submit} noValidate className="space-y-5">
        <p className="rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 tabular-nums text-white tls-wrap" data-testid="duty-request-block">
          {dayLabel(block.event_day)} · {rangeText(block.start_at, block.end_at)} · {block.kind === "break" ? "Pause" : area?.name || "Bereich"}
        </p>
        <fieldset className="min-w-0">
          <legend className="tls-type-label mb-2 text-white/60">Was wünschst du dir?</legend>
          <div className="space-y-1.5" role="radiogroup" aria-label="Was wünschst du dir?">
            {kinds.map((row) => (
              <label key={row.key} data-testid={`duty-request-kind-${row.key}`}
                className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-sm border px-3 py-2.5 transition-colors duration-fast ease-tls ${form.kind === row.key ? "border-[#29B6E8]/60 bg-[#29B6E8]/10" : "border-white/10 hover:border-white/25"}`}>
                <input type="radio" name="duty-request-kind" value={row.key} checked={form.kind === row.key} onChange={() => set("kind", row.key)}
                  className="mt-1 h-4 w-4 shrink-0 accent-[var(--tls-cyan)]" />
                <span className="min-w-0">
                  <span className="block font-semibold text-white">{row.label}</span>
                  <span className="block tls-type-small text-white/55 tls-wrap">{row.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        {form.kind === "time" ? (
          <div className="space-y-3" data-testid="duty-request-time">
            {days.length > 1 ? (
              <SelectField label="Tag" value={form.event_day} onChange={(value) => set("event_day", value)} options={dayOptions(days)} testId="duty-request-day" />
            ) : null}
            <div className="grid grid-cols-2 gap-3">
              <TextField label="Von" type="time" value={form.start} onChange={(value) => set("start", value)} testId="duty-request-start" />
              <TextField label="Bis" type="time" value={form.end} onChange={(value) => set("end", value)} testId="duty-request-end" />
            </div>
            {resolved && !resolved.error ? (
              <p className="tls-type-small tabular-nums text-white/70" aria-live="polite" data-testid="duty-request-preview">
                Dein Wunsch: {dayLabel(resolved.startDate)} · {rangeText(resolved.start_at, resolved.end_at)} · {durationText(resolved.minutes)}
              </p>
            ) : null}
          </div>
        ) : null}

        {form.kind === "area" ? (
          otherAreas.length ? (
            <SelectField label="Bereich" value={form.area_id} onChange={(value) => set("area_id", value)} testId="duty-request-area"
              options={[["", "Bitte wählen"], ...otherAreas.map((row) => [row.id, row.name])]} />
          ) : <p className="tls-type-small text-white/60">Es gibt keinen anderen Bereich.</p>
        ) : null}

        {form.kind === "swap" ? (
          swaps.length ? (
            <SelectField label="Tauschen gegen" value={form.swap_shift_id} onChange={(value) => set("swap_shift_id", value)} testId="duty-request-swap"
              hint="Du übernimmst diesen Dienst, die andere Person deinen."
              options={[["", "Bitte wählen"], ...swaps.map((row) => [row.id, `${row.name} · ${dayLabel(row.event_day)} · ${rangeText(row.start_at, row.end_at)} · ${areaNames[row.area_id] || "Bereich"}`])]} />
          ) : <p className="tls-type-small text-white/60">Gerade gibt es keinen Dienst einer anderen Person, gegen den du tauschen könntest.</p>
        ) : null}

        <div className="min-w-0">
          <label htmlFor={reasonId} className="tls-type-label mb-1.5 block text-white/60">{kind.reason ? "Grund" : "Grund (freiwillig)"}</label>
          <textarea id={reasonId} rows={4} maxLength={REASON_MAX} value={form.reason} onChange={(event) => set("reason", event.target.value)}
            data-testid="duty-request-reason" className={`${INPUT_CLASS} text-sm`}
            placeholder={form.kind === "time" ? "Zum Beispiel: Ich kann erst ab 12 Uhr." : ""} aria-describedby={`${reasonId}-hint`} />
          <p id={`${reasonId}-hint`} className={`mt-1 tls-type-small tabular-nums ${reasonLeft < 40 ? "text-warn" : "text-white/45"}`}>
            Sieht nur die Leitung. Noch {reasonLeft} von {REASON_MAX} Zeichen.
          </p>
        </div>

        {problem ? (
          <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-request-problem">{problem}</p>
        ) : null}
      </form>
    </SideSheet>
  );
}

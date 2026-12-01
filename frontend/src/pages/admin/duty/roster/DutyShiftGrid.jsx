// Dienstplan (#2718): das Schicht-Raster - Bereich × Schicht an einem Tag. Jede Zelle zeigt die Besetzung wie das Uhrzeit-Raster
// (Lücke, unter Wunsch, passt, zu viele - Wort und Zahl, Farbe nie allein), darunter die Eingeteilten mit ihrem Schicht-Wunsch
// („wünscht Früh“, „kann nicht“ - nie eine Sperre). „Einteilen“ öffnet die Personensuche mit Mehrfachauswahl; ein Name öffnet den
// Dienst. Ab Tablet als Tabelle, die waagrecht in ihrem Rahmen wischt (Spalte „Bereich“ bleibt stehen); am Handy eine Tagesliste
// nach Schichten. Neu Eingeteilte leuchten einmal auf, gestaffelt (ohne Bewegung bei „reduzieren“).
import { AlertTriangle, Check, Clock3, Plus, Sun } from "lucide-react";
import { Glow } from "@/components/tls/motion/Glow";
import { areaColor } from "@/lib/dutyRoster";
import { cellClock, cellSentence, cellStaffing, cellsOfDay, freeText, shiftsOfDay, wishFit, wishWord, wishesOfDay } from "@/lib/dutyShifts";
import { SEGMENT_CLASS } from "@/pages/admin/duty/roster/DutyGrid";

const COLUMN = "minmax(12.5rem, 1fr)";

export function DutyShiftGrid({ view, day, flashIds = [], showPending = true, onCell, onEdit, onTimeView }) {
  const areas = view.roster.areas || [];
  const shifts = shiftsOfDay(view, day.date);
  const cells = cellsOfDay(view, day.date);
  const wishes = wishesOfDay(view, day.date);
  const byId = new Map((view.shifts || []).map((shift) => [shift.id, shift]));
  const flash = new Set(flashIds);
  const loose = (view.shifts || []).filter((shift) => shift.event_day === day.date && shift.kind === "duty" && !shift.shift_id).length;

  if (!shifts.length) {
    return (
      <div className="rounded-sm border border-dashed border-white/15 px-5 py-8 text-center" data-testid="duty-shift-grid-empty">
        <p className="font-semibold text-white">{(view.roster.shift_defs || []).length ? "An diesem Tag gilt keine Schicht" : "Noch keine Schichten"}</p>
        <p className="mt-1 tls-type-small text-white/60">
          {(view.roster.shift_defs || []).length
            ? "Unter „Schichten“ lassen sich die Tage einer Schicht wählen – oder hier im Uhrzeit-Raster frei einteilen."
            : "Lege unter „Schichten“ zum Beispiel Früh und Spät an – dann teilst du hier mit einem Klick mehrere Personen ein."}
        </p>
      </div>
    );
  }

  const props = { view, day, cells, wishes, byId, flash, showPending, onCell, onEdit };
  return (
    <div className="space-y-4">
      <div className="hidden md:block">
        <div className="tls-swipe rounded-sm border border-white/10 bg-[#0F0F10]" role="region" aria-label={`Schicht-Raster für ${day.label}`} data-testid="duty-shift-grid">
          {/* Die Spalten teilen sich die Breite; erst wenn sie unter 12,5 rem fielen, wischt das Raster seitlich - lange Namen brechen um. */}
          <div role="table" aria-label={`Bereiche und Schichten am ${day.label}`} className="grid"
            style={{ gridTemplateColumns: `11.5rem repeat(${shifts.length}, ${COLUMN})`, minWidth: `calc(11.5rem + ${shifts.length} * 12.5rem)` }}>
            <div role="row" className="contents">
              <div role="columnheader" className="sticky left-0 z-10 border-b border-r border-white/10 bg-[#0F0F10] px-3 py-2 tls-type-label text-white/50">Bereich</div>
              {shifts.map((shift) => (
                <div key={shift.id} role="columnheader" className="border-b border-white/10 px-3 py-2" data-testid={`duty-shift-col-${shift.id}`}>
                  <span className="block font-semibold text-white tls-wrap">{shift.name}</span>
                  <span className="block tls-type-small tabular-nums text-white/55">{shift.start}–{shift.end}</span>
                </div>
              ))}
            </div>
            {areas.map((area, index) => (
              <div key={area.id} role="row" className="contents" data-testid={`duty-shift-row-${area.id}`}>
                <div role="rowheader" className="sticky left-0 z-10 flex items-start gap-2 border-b border-r border-white/10 bg-[#141416] px-3 py-3">
                  <span className="mt-1.5 h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: areaColor(area, index) }} aria-hidden="true" />
                  <span className="min-w-0 font-semibold text-white tls-wrap">{area.name}</span>
                </div>
                {shifts.map((shift) => (
                  <div key={shift.id} role="cell" className="border-b border-l border-white/5 bg-[#121214] p-2">
                    <Cell {...props} area={area} shift={shift} />
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="space-y-5 md:hidden" data-testid="duty-shift-list">
        {shifts.map((shift) => (
          <section key={shift.id} aria-labelledby={`duty-shift-head-${shift.id}`} className="rounded-sm border border-white/10 bg-[#121212]">
            <h3 id={`duty-shift-head-${shift.id}`} className="flex flex-wrap items-baseline gap-x-2 border-b border-white/10 px-4 py-3">
              <span className="font-bold text-white tls-wrap">{shift.name}</span>
              <span className="tls-type-small tabular-nums text-white/55">{shift.start}–{shift.end}</span>
            </h3>
            <ul className="divide-y divide-white/5">
              {areas.map((area, index) => (
                <li key={area.id} className="px-3 py-3">
                  <p className="mb-2 flex items-center gap-2 font-semibold text-white">
                    <span className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: areaColor(area, index) }} aria-hidden="true" />
                    <span className="tls-wrap">{area.name}</span>
                  </p>
                  <Cell {...props} area={area} shift={shift} compact />
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <DayFree view={view} day={day} />
      {loose ? (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 tls-type-small text-white/60" data-testid="duty-shift-loose">
          <Clock3 className="h-4 w-4 shrink-0 text-white/45" aria-hidden="true" />
          {loose === 1 ? "1 Dienst hat eine freie Uhrzeit" : `${loose} Dienste haben eine freie Uhrzeit`} – er steht im Uhrzeit-Raster.
          {onTimeView ? (
            <button type="button" onClick={onTimeView} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-3 tls-type-label">Zum Uhrzeit-Raster</button>
          ) : null}
        </p>
      ) : null}
    </div>
  );
}

function Cell({ view, day, area, shift, cells, wishes, byId, flash, showPending, onCell, onEdit, compact = false }) {
  const cell = cells.get(`${area.id}:${shift.id}`);
  // Tabelle (ab Tablet) und Tagesliste (Handy) stehen beide im Dokument - die Liste bekommt eigene Kennungen („-m-“).
  const tid = (name) => `duty-shift-${compact ? "m-" : ""}${name}`;
  if (!cell) {
    return <p className="px-1 py-2 tls-type-small text-white/40" data-testid={tid(`cell-${area.id}-${shift.id}`)} data-off="true">Gilt hier nicht</p>;
  }
  const staffing = cellStaffing(cell);
  const blocks = cell.block_ids.map((id) => byId.get(id)).filter(Boolean)
    .sort((a, b) => String(a.name).localeCompare(String(b.name), "de"));
  const sentence = cellSentence(cell, { shift: shift.name, area: area.name });
  return (
    <div className="flex h-full min-w-0 flex-col gap-2" data-testid={tid(`cell-${area.id}-${shift.id}`)} data-state={staffing.state}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className={`inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 tls-type-small font-semibold tabular-nums ${SEGMENT_CLASS[staffing.state] || SEGMENT_CLASS.free}`}
          title={sentence} aria-label={sentence} data-testid={tid(`staffing-${area.id}-${shift.id}`)}>
          {staffing.number}<span className="font-normal">{staffing.word}</span>
        </span>
        {cell.overridden ? <span className="tls-type-small tabular-nums text-white/60">eigene Zeit {cellClock(cell)}</span> : null}
      </div>
      {cell.gaps?.length ? (
        <p className="tls-type-small text-warn tls-wrap">Kurz unterbesetzt: {cell.gaps.map((gap) => cellClock(gap)).join(", ")}</p>
      ) : null}
      {blocks.length ? (
        <ul className={`space-y-1 ${compact ? "" : "min-h-0"}`}>
          {blocks.map((block, index) => {
            const wish = wishes.get(block.user_id);
            const fit = wishFit(wish, shift.id);
            const pending = showPending && block.state !== "published";
            const free = freeText(view, block.user_id, day.date);
            return (
              <li key={block.id}>
                <Glow as="button" type="button" active={flash.has(block.id)} delay={index * 60} onClick={() => onEdit(block)}
                  data-testid={tid(`name-${block.id}`)} data-wish={fit || undefined}
                  aria-label={`${block.name}${wish ? `, ${wishWord(wish)}` : ""}${pending ? ", noch nicht veröffentlicht" : ""} – Dienst öffnen`}
                  className={`flex min-h-11 w-full items-start gap-2 rounded-sm border px-2 py-1.5 text-left transition-colors duration-fast ease-tls hover:bg-white/[0.05] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#29B6E8] ${pending ? "border-dashed border-white/35" : "border-white/10"}`}>
                  <WishMark fit={fit} />
                  <span className="min-w-0 flex-1">
                    <span className="block tls-type-small font-semibold text-white tls-wrap">{block.name}</span>
                    {wish && fit !== "match" ? <span className={`block tls-type-small ${fit === "cannot" ? "text-warn" : "text-white/55"}`}>{wishWord(wish)}</span> : null}
                    {/* Halber Tag frei - kurz am Namen, die Liste unter dem Raster sagt es ausführlich. */}
                    {free ? (
                      <span className="flex items-center gap-1 tls-type-small text-white/50">
                        <Sun className="h-3.5 w-3.5 shrink-0 text-ok/80" aria-hidden="true" /><span className="sr-only">Halber Tag frei, </span>{free}
                      </span>
                    ) : null}
                  </span>
                  {block.hints?.length ? <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-warn" aria-hidden="true" /> : null}
                </Glow>
              </li>
            );
          })}
        </ul>
      ) : null}
      <button type="button" onClick={() => onCell({ area, shift, cell })} data-testid={tid(`add-${area.id}-${shift.id}`)}
        aria-label={`In ${shift.name} bei ${area.name} einteilen`}
        className="tls-btn tls-btn--quiet mt-auto inline-flex min-h-11 w-full items-center justify-center gap-1.5 rounded-sm px-2 tls-type-label">
        <Plus className="h-4 w-4" aria-hidden="true" /> Einteilen
      </button>
    </div>
  );
}

function WishMark({ fit }) {
  if (fit === "match") return <Check className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden="true" />;
  if (fit === "cannot") return <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />;
  return <span className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />;
}

/** Wer an diesem Tag nur einen Teil der Schichten hat - „halber Tag frei“. */
function DayFree({ view, day }) {
  const rows = (view.day_free || []).filter((row) => row.event_day === day.date);
  if (!rows.length) return null;
  return (
    <section aria-labelledby="duty-day-free-heading" className="rounded-sm border border-white/10 bg-[#121212] px-4 py-3" data-testid="duty-day-free">
      <h3 id="duty-day-free-heading" className="tls-type-label text-white/70">Halber Tag frei ({rows.length})</h3>
      <ul className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-2">
        {rows.map((row) => (
          <li key={row.user_id} className="tls-type-small text-white/75 tls-wrap"><span className="font-semibold text-white">{row.name}</span> · {row.text}</li>
        ))}
      </ul>
    </section>
  );
}

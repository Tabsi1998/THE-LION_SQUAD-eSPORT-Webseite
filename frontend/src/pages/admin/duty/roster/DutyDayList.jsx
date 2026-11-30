// Dienstplan (#2635): die Tagesliste am Handy statt des Rasters - je Bereich, was an der Besetzung fehlt oder zu viel ist, und je
// Person ihre Dienste mit Pausen darunter. Antippen öffnet den Block; „Einteilen“ steht an jedem Bereich, Tippfläche 44 px.
import { AlertTriangle, ChevronRight, Plus } from "lucide-react";
import { Glow } from "@/components/tls/motion/Glow";
import { COVERAGE, areaColor, coverageText, durationText, lanesFor, rangeText } from "@/lib/dutyRoster";

const CHIP = {
  short: "border-warn bg-warn text-black",
  partial: "border-warn/60 bg-warn/15 text-white",
  over: "border-[#29B6E8]/60 bg-[#29B6E8]/10 text-white",
};

export function DutyDayList({ day, areas, shifts, coverage, flashId = "", showPending = true, onCreate, onEdit }) {
  return (
    <div className="space-y-4" data-testid="duty-day-list">
      {areas.map((area, index) => {
        const lanes = lanesFor(area.id, day.date, shifts);
        const issues = (coverage?.[area.id]?.[day.date] || []).filter((segment) => CHIP[segment.state]);
        return (
          <section key={area.id} className="rounded-sm border border-white/10 bg-[#121212]" aria-labelledby={`duty-list-${area.id}`} data-testid={`duty-list-area-${area.id}`}>
            <div className="flex items-center justify-between gap-3 border-b border-white/10 px-4 py-3">
              <h3 id={`duty-list-${area.id}`} className="flex min-w-0 items-center gap-2 font-bold text-white">
                <span className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: areaColor(area, index) }} aria-hidden="true" />
                <span className="tls-wrap">{area.name}</span>
              </h3>
              <button type="button" onClick={() => onCreate({ area_id: area.id, event_day: day.date })} data-testid={`duty-list-add-${area.id}`}
                className="tls-btn tls-btn--secondary inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-sm px-3 tls-type-label">
                <Plus className="h-4 w-4" aria-hidden="true" /> Einteilen
              </button>
            </div>
            {issues.length > 0 && (
              <ul className="flex flex-wrap gap-2 px-4 pt-3" aria-label={`Besetzung ${area.name}`}>
                {issues.map((segment) => (
                  <li key={`${segment.start_at}-${segment.state}`} data-state={segment.state}
                    className={`inline-flex items-center gap-1.5 rounded-sm border px-2 py-1 tls-type-small tabular-nums ${CHIP[segment.state]}`}>
                    <span>{rangeText(segment.start_at, segment.end_at)}</span>
                    <span aria-hidden="true">·</span>
                    <span className="font-semibold">{coverageText(segment)}</span>
                    <span>{COVERAGE[segment.state].word}</span>
                  </li>
                ))}
              </ul>
            )}
            {lanes.length ? (
              <ul className="divide-y divide-white/5 py-1">
                {lanes.map((lane) => (
                  <li key={lane.userId} className="px-2">
                    {lane.duties.map((shift) => (
                      <Row key={shift.id} shift={shift} flash={flashId === shift.id} showPending={showPending} onEdit={onEdit} />
                    ))}
                    {lane.breaks.map((shift) => (
                      <Row key={shift.id} shift={shift} flash={flashId === shift.id} showPending={showPending} onEdit={onEdit} pause />
                    ))}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-4 py-3 tls-type-small text-white/55">An diesem Tag ist hier noch niemand eingeteilt.</p>
            )}
          </section>
        );
      })}
    </div>
  );
}

function Row({ shift, flash, showPending, onEdit, pause = false }) {
  return (
    <Glow as="button" type="button" active={flash} onClick={() => onEdit(shift)} data-testid={`duty-row-${shift.id}`} data-kind={shift.kind}
      className={`flex min-h-11 w-full items-center gap-3 rounded-sm px-2 py-2 text-left hover:bg-white/[0.04] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#29B6E8] ${pause ? "pl-6" : ""}`}>
      <span className={`w-28 shrink-0 tls-type-small tabular-nums ${pause ? "text-white/55" : "font-semibold text-white"}`}>
        {rangeText(shift.start_at, shift.end_at)}
      </span>
      <span className="min-w-0 flex-1">
        <span className={`block tls-wrap ${pause ? "tls-type-small text-white/60" : "text-white"}`}>{pause ? `Pause · ${shift.name}` : shift.name}</span>
        <span className="block tls-type-small text-white/45">
          {durationText(shift.minutes)}{showPending && shift.state !== "published" ? " · noch nicht veröffentlicht" : ""}
        </span>
      </span>
      {shift.hints?.length ? <AlertTriangle className="h-4 w-4 shrink-0 text-warn" aria-label="mit Hinweis" /> : null}
      <ChevronRight className="h-4 w-4 shrink-0 text-white/35" aria-hidden="true" />
    </Glow>
  );
}

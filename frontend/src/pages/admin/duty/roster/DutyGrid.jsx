// Dienstplan (#2635): das Raster Bereiche × Uhrzeit für einen Tag - ab Tablet. Je Bereich oben die Besetzung (Lücke, unter
// Wunsch, passt, zu viele - Wort und Zahl im Abschnitt, Farbe nie allein), darunter je Person eine Zeile mit ihren Diensten und
// Pausen. Ein Klick in die freie Zeile „Einteilen“ legt an dieser Uhrzeit an; ein Block öffnet ihn. Das Raster wischt waagrecht in
// seinem eigenen Rahmen (`tls-swipe`), die Spalte mit den Namen bleibt stehen. Am Handy steht statt des Rasters die Tagesliste.
import { Clock, Coffee, Plus } from "lucide-react";
import { Glow } from "@/components/tls/motion/Glow";
import { formatClock } from "@/lib/datetime";
import { COVERAGE, areaColor, axisFor, blockLabel, clickWindow, coverageSentence, coverageText, durationText, lanesFor, rangeText } from "@/lib/dutyRoster";

const PX_PER_MINUTE = 1.6;
const LABEL_WIDTH = 184;
const HOUR = 60 * 60 * 1000;

// Farben der Besetzung aus den Rollen: Lücke und unter Wunsch orange (Problem), passt grün, zu viele ruhig grau mit kräftigem Rand
// (Cyan heißt „du“ - Review #2635), ohne Vorgabe grau und leise. Wort und Zahl stehen immer dabei.
export const SEGMENT_CLASS = {
  short: "bg-warn text-black border-warn",
  partial: "bg-warn/20 text-white border-warn/60",
  ok: "bg-ok/15 text-white border-ok/50",
  over: "bg-quiet/30 text-white border-white/70",
  free: "bg-white/5 text-white/60 border-white/15",
};

function offset(axis, value) {
  return ((Date.parse(value) - axis.start) / 60000) * PX_PER_MINUTE;
}

function width(startAt, endAt) {
  return Math.max(((Date.parse(endAt) - Date.parse(startAt)) / 60000) * PX_PER_MINUTE, 6);
}

export function DutyGrid({ day, areas, shifts, coverage, gridMinutes = 15, flashId = "", showPending = true, onCreate, onEdit }) {
  const staffing = areas.flatMap((area) => (area.staffing || []).filter((row) => row.event_day === day.date));
  const segments = areas.flatMap((area) => coverage?.[area.id]?.[day.date] || []);
  const axis = axisFor(day, [...shifts.filter((shift) => shift.event_day === day.date), ...staffing, ...segments]);
  if (!axis) return null;
  const totalWidth = axis.minutes * PX_PER_MINUTE;
  const hours = [];
  for (let at = axis.start; at <= axis.end; at += HOUR) hours.push(at);
  const ticks = [];
  for (let minute = 0; minute <= axis.minutes; minute += gridMinutes) ticks.push(minute);

  // Klick in eine freie Zeile: auf das Raster gerundet, vier Stunden lang - im Formular anpassbar. Klickbar ist nur, wo die Uhrzeit
  // genau diese Stelle meint (Review #2635): nach Mitternacht eines Tages ohne Nacht nicht - „01:00“ wäre der frühe Morgen davor.
  const clickable = clickWindow(day, axis, gridMinutes);
  const clickArea = clickable
    ? { left: clickable.from * PX_PER_MINUTE, width: (clickable.to - clickable.from + gridMinutes) * PX_PER_MINUTE }
    : { display: "none" };
  const createAt = (area, event, userId = null) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const minute = clickable.from + Math.max(0, Math.floor((event.clientX - rect.left) / PX_PER_MINUTE / gridMinutes) * gridMinutes);
    if (minute > clickable.to) return;
    const start = axis.start + minute * 60000;
    onCreate({ area_id: area.id, event_day: day.date, start: formatClock(start), end: formatClock(start + 4 * HOUR), user_id: userId });
  };
  const gridLines = {
    backgroundImage: `repeating-linear-gradient(to right, rgb(255 255 255 / 0.07) 0 1px, transparent 1px ${gridMinutes * PX_PER_MINUTE}px)`,
  };

  return (
    // Eigener Rahmen in beide Richtungen (Review #2635): Bei vielen Bereichen scrollt das Raster senkrecht in sich, die Stundenzeile
    // bleibt oben und die Namen links stehen - `sticky` wirkt nur in dem Rahmen, der scrollt. Senkrecht ohne `overscroll-contain`:
    // Am Ende des Rasters (oder wenn es nichts zu scrollen hat) scrollt das Mausrad die Seite weiter; seitlich hält `tls-swipe`.
    <div className="tls-swipe max-h-[min(72vh,56rem)] overflow-y-auto rounded-sm border border-white/10 bg-[#0F0F10]"
      data-testid="duty-grid" role="region" aria-label={`Raster für ${day.label}`}>
      <div className="relative" style={{ width: LABEL_WIDTH + totalWidth }}>
        <div className="sticky top-0 z-20 flex border-b border-white/10 bg-[#0F0F10]">
          <div className="sticky left-0 z-30 shrink-0 border-r border-white/10 bg-[#0F0F10] px-3 py-2 tls-type-label text-white/50" style={{ width: LABEL_WIDTH }}>
            Bereich
          </div>
          <div className="relative h-9" style={{ width: totalWidth }} aria-hidden="true">
            {hours.map((at) => (
              <span key={at} className={`absolute top-2 tls-type-small tabular-nums text-white/55 ${at === axis.start ? "translate-x-1" : at === axis.end ? "-translate-x-[110%]" : "-translate-x-1/2"}`} style={{ left: ((at - axis.start) / 60000) * PX_PER_MINUTE }}>
                {formatClock(at)}
              </span>
            ))}
            {day.start_at ? <span className="absolute bottom-0 h-1.5 w-px bg-white/40" style={{ left: offset(axis, day.start_at) }} /> : null}
          </div>
        </div>
        {areas.map((area, index) => {
          const color = areaColor(area, index);
          const lanes = lanesFor(area.id, day.date, shifts);
          const rows = coverage?.[area.id]?.[day.date] || [];
          return (
            <section key={area.id} className="border-b border-white/10 last:border-b-0" aria-label={area.name} data-testid={`duty-grid-area-${area.id}`}>
              <div className="flex">
                <div className="sticky left-0 z-10 flex shrink-0 items-center gap-2 border-r border-white/10 bg-[#141416] px-3 py-2" style={{ width: LABEL_WIDTH }}>
                  <span className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: color }} aria-hidden="true" />
                  <span className="min-w-0 font-semibold text-white tls-wrap">{area.name}</span>
                </div>
                <div className="relative h-10 bg-[#141416]" style={{ width: totalWidth, ...gridLines }}>
                  {rows.map((segment) => {
                    const left = offset(axis, segment.start_at);
                    const size = width(segment.start_at, segment.end_at);
                    return (
                      <span key={`${segment.start_at}-${segment.state}`} title={coverageSentence(segment)} aria-label={coverageSentence(segment)}
                        data-testid={`duty-coverage-${segment.state}`} data-state={segment.state}
                        className={`absolute top-2 flex h-6 items-center justify-center overflow-hidden whitespace-nowrap rounded-sm border px-1 tls-type-small font-semibold tabular-nums ${SEGMENT_CLASS[segment.state] || SEGMENT_CLASS.free}`}
                        style={{ left, width: size }}>
                        {size >= 56 ? coverageText(segment) : ""}
                      </span>
                    );
                  })}
                </div>
              </div>
              {lanes.map((lane) => (
                <div key={lane.userId} className="flex">
                  <div className="sticky left-0 z-10 shrink-0 border-r border-white/10 bg-[#0F0F10] px-3 py-2 pl-8 tls-type-small text-white/80 tls-wrap" style={{ width: LABEL_WIDTH }}>
                    {lane.name}
                  </div>
                  <div className="relative h-12" style={{ width: totalWidth, ...gridLines }}>
                    {/* Klickfläche hinter den Blöcken: eine weitere Zeit für diese Person (mit der Tastatur über „Einteilen“). */}
                    <div className="absolute inset-y-0 cursor-copy" style={clickArea} aria-hidden="true" onClick={(event) => createAt(area, event, lane.userId)}
                      data-testid={`duty-grid-lane-${area.id}-${lane.userId}`} />
                    {lane.duties.map((shift) => (
                      <ShiftBlock key={shift.id} shift={shift} color={color} axis={axis} flash={flashId === shift.id} showPending={showPending} onEdit={onEdit} />
                    ))}
                    {lane.breaks.map((shift) => (
                      <ShiftBlock key={shift.id} shift={shift} color={color} axis={axis} flash={flashId === shift.id} showPending={showPending} onEdit={onEdit} />
                    ))}
                  </div>
                </div>
              ))}
              <div className="flex">
                <div className="sticky left-0 z-10 shrink-0 border-r border-white/10 bg-[#0F0F10] px-3 py-1.5" style={{ width: LABEL_WIDTH }}>
                  <button type="button" onClick={() => onCreate({ area_id: area.id, event_day: day.date })} data-testid={`duty-grid-add-${area.id}`}
                    className="tls-btn tls-btn--quiet inline-flex min-h-9 items-center gap-1.5 rounded-sm px-2 tls-type-label">
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" /> Einteilen
                  </button>
                </div>
                <div className="relative h-11" style={{ width: totalWidth, ...gridLines }} aria-hidden="true">
                  <div className="absolute inset-y-0 cursor-copy" style={clickArea} aria-hidden="true" onClick={(event) => createAt(area, event)}
                    data-testid={`duty-grid-empty-${area.id}`} />
                </div>
              </div>
            </section>
          );
        })}
      </div>
      <span className="sr-only">Raster mit {ticks.length} Schritten zu {gridMinutes} Minuten.</span>
    </div>
  );
}

function ShiftBlock({ shift, color, axis, flash, showPending, onEdit }) {
  const pause = shift.kind === "break";
  const left = offset(axis, shift.start_at);
  const size = width(shift.start_at, shift.end_at);
  const label = `${pause ? "Pause" : "Dienst"} ${shift.name}, ${rangeText(shift.start_at, shift.end_at)}, ${durationText(shift.minutes)}`
    + (shift.hints?.length ? ", mit Hinweis" : "") + (showPending && shift.state !== "published" ? ", noch nicht veröffentlicht" : "");
  const fill = pause
    ? { backgroundImage: "repeating-linear-gradient(135deg, rgb(255 255 255 / 0.18) 0 4px, transparent 4px 9px)", borderColor: color }
    : { backgroundColor: `${color}33`, borderColor: color };
  // Kurze Blöcke (Review #2635): nie ein halbes Wort - je nach Breite die ganze Zeit, nur der Beginn, ein Symbol oder nichts. Der
  // ganze Text steht immer im `aria-label` und im Tooltip, und ein Tippen öffnet den Block mit allen Angaben.
  const shown = blockLabel(shift, size);
  const Icon = pause ? Coffee : Clock;
  // Die Lage steht an der Hülle; der Knopf darin leuchtet nach dem Speichern einmal auf (`Glow`, ohne Bewegung bei „reduzieren“).
  return (
    <div className={`absolute ${pause ? "top-3 z-[2] h-6" : "top-1.5 h-9"}`} style={{ left, width: size }}>
      <Glow as="button" type="button" active={flash} tone="brand" onClick={() => onEdit(shift)} aria-label={label} title={label}
        data-testid={`duty-block-${shift.id}`} data-kind={shift.kind} data-state={shift.state} data-label={shown.kind}
        className={`flex h-full w-full items-center justify-start whitespace-nowrap rounded-sm border px-1.5 text-left tls-type-small tabular-nums transition-[transform,box-shadow] duration-fast ease-tls hover:-translate-y-px hover:shadow-[0_4px_12px_rgb(0_0_0_/_0.45)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#29B6E8] ${pause ? "bg-[#0F0F10] text-white/85" : "text-white"} ${showPending && shift.state !== "published" ? "border-dashed" : ""} ${shown.kind === "none" ? "px-0" : ""}`}
        style={fill}>
        {shown.kind === "icon" ? <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" /> : null}
        {shown.text ? <span>{shown.text}</span> : null}
        {/* Hinweis als Punkt in der Ecke - braucht keinen Platz im Block. */}
        {shift.hints?.length ? <span className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-warn ring-2 ring-[#0F0F10]" aria-hidden="true" data-testid={`duty-block-hint-${shift.id}`} /> : null}
      </Glow>
    </div>
  );
}

export function CoverageLegend({ showPending = true }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-2 tls-type-small text-white/70" aria-label="Legende der Besetzung" data-testid="duty-legend">
      {["short", "partial", "ok", "over", "free"].map((state) => (
        <li key={state} className="inline-flex items-center gap-1.5">
          <span className={`h-3 w-5 rounded-sm border ${SEGMENT_CLASS[state]}`} aria-hidden="true" />
          {COVERAGE[state].label}
        </li>
      ))}
      {showPending ? (
        <li className="inline-flex items-center gap-1.5">
          <span className="h-3 w-5 rounded-sm border border-dashed border-white/60" aria-hidden="true" />
          Noch nicht veröffentlicht
        </li>
      ) : null}
    </ul>
  );
}

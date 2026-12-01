// „Mein Dienst“ am Event (#2635): /events/<slug>/dienst - nur für Eingeteilte eines veröffentlichten Dienstplans (der Server prüft
// und antwortet allen anderen 404, auch bei vereinsinternen Events und Unter-Events). Oben die eigenen Dienste: Uhrzeit, Bereich, Ort,
// Aufgaben, Pause, Ansprechperson - das Telefon nur im eigenen Bereich. Darunter der ganze Plan: wer wann wo ist, mit Namen.
// Am Handy zuerst gedacht; die eigenen Karten steigen beim ersten Öffnen gestaffelt auf, neu Veröffentlichtes leuchtet einmal.
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Coffee, ListChecks, MapPin, Phone, UserRound } from "lucide-react";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { StatusChip } from "@/components/tls/StatusChip";
import { SkeletonDetailHeader, SkeletonLines } from "@/components/tls/Skeleton";
import { Glow } from "@/components/tls/motion/Glow";
import { StaggerIn } from "@/components/tls/motion/StaggerIn";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api } from "@/lib/api";
import { formatRange, formatWhen } from "@/lib/datetime";
import { areaColor, dayLabel, durationText, rangeText } from "@/lib/dutyRoster";

/** Die eigenen Blöcke je Tag: Dienste mit den Pausen, die in ihnen liegen; Pausen ohne Dienst stehen für sich. */
export function myDays(mine = []) {
  const duties = mine.filter((block) => block.kind !== "break");
  const breaks = mine.filter((block) => block.kind === "break");
  const placed = new Set();
  const rows = duties.map((duty) => {
    const inside = breaks.filter((pause) => Date.parse(pause.start_at) >= Date.parse(duty.start_at) && Date.parse(pause.start_at) < Date.parse(duty.end_at));
    inside.forEach((pause) => placed.add(pause.id));
    return { ...duty, breaks: inside };
  });
  const loose = breaks.filter((pause) => !placed.has(pause.id)).map((pause) => ({ ...pause, breaks: [] }));
  const days = new Map();
  for (const row of [...rows, ...loose].sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at))) {
    if (!days.has(row.event_day)) days.set(row.event_day, []);
    days.get(row.event_day).push(row);
  }
  return [...days.entries()].map(([date, blocks]) => ({ date, blocks }));
}

export default function EventDutyPage() {
  const { slug } = useParams();
  const [data, setData] = useState(null);
  const [missing, setMissing] = useState(false);
  const [failed, setFailed] = useState(false);
  const [planDay, setPlanDay] = useState("");

  const load = useCallback(async () => {
    try {
      const { data: view } = await api.get(`/events/${encodeURIComponent(slug)}/dienst`);
      setData(view);
      setMissing(false);
      setFailed(false);
    } catch (err) {
      if (err?.response?.status === 404) setMissing(true);
      else setFailed(true);
    }
  }, [slug]);
  useEffect(() => { load(); }, [load]);
  useDocumentTitle(data ? `Mein Dienst · ${data.event.name}` : "Mein Dienst", "Dein Dienst beim Event.", { robots: "noindex, nofollow" });

  const areas = useMemo(() => Object.fromEntries((data?.areas || []).map((area, index) => [area.id, { ...area, color: areaColor(area, index) }])), [data]);
  const days = useMemo(() => myDays(data?.mine || []), [data]);
  const plan = data?.plan || [];
  const shownPlan = plan.find((row) => row.date === planDay) || plan[0] || null;

  if (missing) {
    return (
      <PublicLayout>
        <section className="mx-auto max-w-3xl px-4 py-16 text-center" data-testid="event-duty-missing">
          <h1 className="tls-type-title">Kein Dienst gefunden</h1>
          <p className="mt-3 text-white/70">Für dich gibt es bei diesem Event keinen veröffentlichten Dienst. Bist du sicher eingeteilt, frag bei der Leitung nach.</p>
          <Link to="/events" className="tls-btn tls-btn--secondary mt-6 inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Zu den Events</Link>
        </section>
      </PublicLayout>
    );
  }
  if (!data) {
    return (
      <PublicLayout>
        <section className="mx-auto max-w-3xl px-4 py-10">
          {failed ? (
            <p className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 text-white/75" role="alert" data-testid="event-duty-error">
              Dein Dienst konnte gerade nicht geladen werden. Versuch es gleich noch einmal.
            </p>
          ) : (<><SkeletonDetailHeader label="Lade deinen Dienst" /><SkeletonLines lines={6} className="mt-6" label="Lade deinen Dienst" /></>)}
        </section>
      </PublicLayout>
    );
  }

  const event = data.event;
  // Aufbau- und Abbau-Tage (#2635) stehen mit ihrem Titel über den Diensten; der Zeitraum oben ist der des Events.
  const eventDays = (event.days || []).filter((day) => !day.kind || day.kind === "event");
  const dayTitles = Object.fromEntries((event.days || []).filter((day) => day.title).map((day) => [day.date, day.title]));
  return (
    <PublicLayout>
      <section className="mx-auto max-w-4xl px-4 py-6 pb-24 sm:px-6" data-testid="event-duty-page">
        <Breadcrumbs className="mb-4" items={[{ label: "Events", to: "/events" }, ...(event.url ? [{ label: event.name, to: event.url }] : []), { label: "Mein Dienst" }]} />
        <header className="mb-8">
          <h1 className="tls-type-title tls-wrap" data-testid="event-duty-title">Mein Dienst</h1>
          <p className="mt-2 text-lg text-white/85 tls-wrap">
            {event.name}
            {eventDays.length ? <span className="text-white/55"> · {formatRange(eventDays[0].start_at, eventDays[eventDays.length - 1].end_at || eventDays[0].start_at)}</span> : null}
          </p>
          <p className="mt-1 tls-type-small text-white/50" data-testid="event-duty-stand">Stand vom {formatWhen(data.published_at, { relative: false })}</p>
          {/* Abgesagt (#2635): deutlich oben - die Dienste darunter bleiben lesbar, sind aber als entfallen markiert. */}
          {event.cancelled ? (
            <div className="mt-5 flex flex-wrap items-start gap-3 rounded-sm border border-warn/50 bg-warn/10 px-4 py-3" role="status" data-testid="event-duty-cancelled">
              <StatusChip status="cancelled" label="Abgesagt" />
              <p className="min-w-0 flex-1 text-white">
                <span className="font-semibold">Das Event ist abgesagt – deine Dienste entfallen.</span>{" "}
                <span className="text-white/75">Du musst nicht kommen. Darunter steht, wie der Plan war.</span>
              </p>
            </div>
          ) : null}
        </header>

        <section aria-labelledby="duty-mine-heading" className="mb-12">
          <h2 id="duty-mine-heading" className="tls-type-section mb-4">Deine Dienste</h2>
          <div className="space-y-8">
            {days.map((day, dayIndex) => (
              <div key={day.date}>
                <h3 className="tls-type-label mb-3 text-white/60">{dayLabel(day.date)}{dayTitles[day.date] ? ` · ${dayTitles[day.date]}` : ""}</h3>
                <StaggerIn as="ul" className="space-y-3">
                  {day.blocks.map((block, index) => (
                    <li key={block.id}>
                      <DutyCard block={block} area={areas[block.area_id]} cancelled={event.cancelled}
                        glow={!event.cancelled && data.first_seen && dayIndex === 0 && index === 0} />
                    </li>
                  ))}
                </StaggerIn>
              </div>
            ))}
          </div>
        </section>

        {plan.length ? (
          <section aria-labelledby="duty-plan-heading">
            <h2 id="duty-plan-heading" className="tls-type-section">Ganzer Plan</h2>
            <p className="mb-4 mt-1 tls-type-small text-white/55">Wer wann wo ist – nur für die Eingeteilten sichtbar.</p>
            {plan.length > 1 ? (
              <div className="tls-swipe mb-4 flex gap-2" role="group" aria-label="Tag" data-testid="event-duty-plan-days">
                {plan.map((row) => (
                  <button key={row.date} type="button" onClick={() => setPlanDay(row.date)} aria-pressed={row.date === shownPlan.date}
                    className={`tls-btn ${row.date === shownPlan.date ? "tls-btn--secondary" : "tls-btn--quiet"} inline-flex min-h-11 shrink-0 items-center rounded-sm px-3 tls-type-label`}>
                    {dayLabel(row.date)}
                  </button>
                ))}
              </div>
            ) : null}
            <div className="grid gap-4 md:grid-cols-2" data-testid="event-duty-plan">
              {shownPlan.areas.map((entry) => {
                const area = areas[entry.area_id] || { name: "Bereich" };
                return (
                  <section key={entry.area_id} className="rounded-sm border border-white/10 bg-[#121212]" aria-labelledby={`plan-area-${entry.area_id}`}>
                    <h3 id={`plan-area-${entry.area_id}`} className="flex items-center gap-2 border-b border-white/10 px-4 py-3 font-bold text-white">
                      <span className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: area.color }} aria-hidden="true" />
                      <span className="tls-wrap">{area.name}</span>
                    </h3>
                    <ul className="divide-y divide-white/5">
                      {entry.blocks.map((block) => (
                        <li key={block.id} className={`flex items-baseline gap-3 px-4 py-2.5 ${block.me ? "tls-you" : ""}`} data-me={block.me ? "true" : undefined}>
                          <span className={`w-28 shrink-0 tls-type-small tabular-nums ${block.kind === "break" ? "text-white/50" : "text-white/80"}`}>
                            {rangeText(block.start_at, block.end_at)}
                          </span>
                          <span className={`min-w-0 tls-wrap ${block.me ? "font-semibold text-[#29B6E8]" : block.kind === "break" ? "tls-type-small text-white/55" : "text-white"}`}>
                            {block.kind === "break" ? `Pause · ${block.name}` : block.name}{block.me ? " (du)" : ""}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </section>
                );
              })}
            </div>
          </section>
        ) : null}
      </section>
    </PublicLayout>
  );
}

function DutyCard({ block, area = {}, glow = false, cancelled = false }) {
  const pauseOnly = block.kind === "break";
  const where = [area.location, area.place].filter(Boolean).join(" · ");
  return (
    <Glow as="article" active={glow} className={`block rounded-sm border border-white/10 bg-[#121212] p-4 sm:p-5 ${cancelled ? "opacity-75" : ""}`}
      data-testid={`event-duty-block-${block.id}`} data-cancelled={cancelled ? "true" : undefined}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className={`text-2xl font-bold tabular-nums text-white sm:text-3xl ${cancelled ? "line-through decoration-white/50" : ""}`}>{rangeText(block.start_at, block.end_at)}</p>
        <p className={`tls-type-small ${cancelled ? "font-semibold text-warn" : "text-white/55"}`}>{cancelled ? "Entfällt" : durationText(block.minutes)}</p>
      </div>
      <p className="mt-2 flex items-center gap-2 text-lg font-semibold text-white">
        {pauseOnly ? <Coffee className="h-4 w-4 text-white/60" aria-hidden="true" /> : (
          <span className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: area.color }} aria-hidden="true" />
        )}
        <span className="tls-wrap">{pauseOnly ? "Pause" : area.name}</span>
      </p>
      {!pauseOnly && (
        <div className="mt-4 space-y-3 text-white/80">
          {area.description ? <p className="whitespace-pre-line tls-wrap">{area.description}</p> : null}
          {where ? (
            <p className="flex items-start gap-2"><MapPin className="mt-1 h-4 w-4 shrink-0 text-white/45" aria-hidden="true" /><span className="tls-wrap">{where}</span></p>
          ) : null}
          {area.tasks?.length ? (
            <div>
              <p className="flex items-center gap-2 tls-type-label text-white/60"><ListChecks className="h-4 w-4" aria-hidden="true" /> Aufgaben</p>
              <ul className="mt-1.5 space-y-1 pl-6">
                {area.tasks.map((task) => <li key={task} className="list-[square] marker:text-white/35 tls-wrap">{task}</li>)}
              </ul>
            </div>
          ) : null}
          {area.contact_name ? (
            <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="inline-flex items-center gap-2"><UserRound className="h-4 w-4 text-white/45" aria-hidden="true" />Ansprechperson: {area.contact_name}</span>
              {area.contact_phone ? (
                <a href={`tel:${area.contact_phone.replace(/[^0-9+]/g, "")}`} data-testid="event-duty-phone"
                  className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-1.5 rounded-sm px-3 tabular-nums">
                  <Phone className="h-4 w-4" aria-hidden="true" /> {area.contact_phone}
                </a>
              ) : null}
            </p>
          ) : null}
          {block.breaks?.length ? (
            <ul className="space-y-1">
              {block.breaks.map((pause) => (
                <li key={pause.id} className="inline-flex items-center gap-2 rounded-sm border border-white/10 bg-white/5 px-2.5 py-1 tls-type-small tabular-nums text-white/80">
                  <Coffee className="h-4 w-4" aria-hidden="true" /> Pause {rangeText(pause.start_at, pause.end_at)}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      )}
    </Glow>
  );
}

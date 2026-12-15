// „Mein Dienst“ am Event (#2635): /events/<slug>/dienst - nur für Eingeteilte eines veröffentlichten Dienstplans (der Server prüft
// und antwortet allen anderen 404, auch bei vereinsinternen Events und Unter-Events). Oben die eigenen Dienste: Uhrzeit, Bereich, Ort,
// Aufgaben, Pause, Ansprechperson - das Telefon nur im eigenen Bereich. Darunter der ganze Plan: wer wann wo ist, mit Namen.
// Am Handy zuerst gedacht; die eigenen Karten steigen beim ersten Öffnen gestaffelt auf, neu Veröffentlichtes leuchtet einmal.
// Stufe 2: je Dienst „In den Kalender“ (Datei vom Server mit Erinnerung) und „Änderung wünschen“ samt Stand des Wunsches und Antwort
// der Leitung; Tausch-Anfragen an die Person stehen ganz oben zum Zusagen oder Ablehnen.
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeftRight, ArrowRight, ClipboardCheck, Coffee, ListChecks, MapPin, MessageSquarePlus, Phone, Sun, UserRound } from "lucide-react";
import { toast } from "sonner";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { StatusChip } from "@/components/tls/StatusChip";
import { AddToCalendar } from "@/components/tls/AddToCalendar";
import { SkeletonDetailHeader, SkeletonLines } from "@/components/tls/Skeleton";
import { Glow } from "@/components/tls/motion/Glow";
import { StaggerIn } from "@/components/tls/motion/StaggerIn";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, formatRequestError } from "@/lib/api";
import { formatRange, formatWhen } from "@/lib/datetime";
import { DONE_CHIP } from "@/lib/dutyDone";
import { REQUEST_CHIP, areaColor, dayLabel, durationText, rangeText, requestFor, requestable, swapOptions } from "@/lib/dutyRoster";
import { DutyRequestSheet } from "@/pages/public/duty/DutyRequestSheet";

/** Ein eigener Dienst als Termin für „In den Kalender“ - Titel wie am Server (services/club_calendar.py, duty_item), ohne fremde
 * Namen und ohne Telefon; die Datei kommt vom Server und trägt die Erinnerung eine Stunde vorher. */
export function dutyCalendarItem(block, area = {}, event = {}) {
  const where = [area.location, area.place].filter(Boolean).join(" · ");
  const path = `/events/${event.slug || event.id}/dienst`;
  return {
    id: `duty-${block.id}`, kind: "club", title: `Dienst: ${area.name || "Bereich"} · ${event.name || "Event"}`,
    start: block.start_at, end: block.end_at, location: where || null, detail: "Dienst – alles weitere unter „Mein Dienst“",
    url: typeof window !== "undefined" ? `${window.location.origin}${path}` : path, icsPath: `/api/calendar/duty/${encodeURIComponent(block.id)}.ics`,
  };
}

/** Die Frist der Schicht-Wünsche (#2718) - das Ende des gewählten Tages, darum der Tag davor um 23:59: „Fr 13. März“. */
export function wishDeadline(value) {
  const at = Date.parse(value);
  return Number.isFinite(at) ? formatWhen(at - 60000, { time: false, relative: false }) : "";
}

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
  const [asking, setAsking] = useState(null);
  const [busy, setBusy] = useState(false);

  // Wunsch abgeben, zurückziehen, beim Tausch zusagen oder ablehnen: der Server antwortet mit „Mein Dienst“ neu.
  const send = async (path, body, success) => {
    setBusy(true);
    try {
      const { data: view } = await api.post(`/events/${encodeURIComponent(slug)}/dienst/${path}`, body);
      setData(view);
      if (success) toast.success(success);
      return null;
    } catch (err) {
      return formatRequestError(err, "Das hat nicht geklappt.");
    } finally {
      setBusy(false);
    }
  };
  const submitRequest = async (payload) => {
    const error = await send("wuensche", payload, payload.kind === "swap" ? "Anfrage verschickt – jetzt sagt die andere Person zu oder ab." : "Wunsch abgegeben – die Leitung meldet sich.");
    if (!error) setAsking(null);
    return error;
  };
  const withdraw = async (request) => {
    const error = await send(`wuensche/${encodeURIComponent(request.id)}/zurueckziehen`, {}, "Wunsch zurückgezogen.");
    if (error) toast.error(error);
  };
  const answer = async (request, accept) => {
    const error = await send(`wuensche/${encodeURIComponent(request.id)}/antwort`, { accept },
      accept ? "Zugesagt – jetzt entscheidet die Leitung." : "Abgelehnt – dein Dienst bleibt.");
    if (error) toast.error(error);
  };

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
        <div className="tls-container tls-section">
          <section className="tls-read">
            {failed ? (
              <p className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 text-white/75" role="alert" data-testid="event-duty-error">
                Dein Dienst konnte gerade nicht geladen werden. Versuch es gleich noch einmal.
              </p>
            ) : (<><SkeletonDetailHeader label="Lade deinen Dienst" /><SkeletonLines lines={6} className="mt-6" label="Lade deinen Dienst" /></>)}
          </section>
        </div>
      </PublicLayout>
    );
  }

  const event = data.event;
  // Aufbau- und Abbau-Tage (#2635) stehen mit ihrem Titel über den Diensten; der Zeitraum oben ist der des Events.
  const eventDays = (event.days || []).filter((day) => !day.kind || day.kind === "event");
  const dayTitles = Object.fromEntries((event.days || []).filter((day) => day.title).map((day) => [day.date, day.title]));
  return (
    <PublicLayout>
      <div className="tls-container">
        <section className="max-w-4xl py-6 pb-24" data-testid="event-duty-page">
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

          {/* Schicht-Wünsche (#2718): Die Leitung fragt, welche Schicht passt - bis zur Frist änderbar. */}
          {data.shift_wishes && !event.cancelled ? (
            <Link to={data.shift_wishes.url} data-testid="event-duty-wishes"
              className="mb-10 flex flex-wrap items-center justify-between gap-3 rounded-sm border border-brand/40 bg-brand/[0.06] px-4 py-3 hover:bg-brand/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand">
              <span className="min-w-0">
                <span className="block font-semibold text-white">{data.shift_wishes.answered ? "Deine Schicht-Wünsche sind abgegeben" : "Welche Schicht passt dir?"}</span>
                <span className="block tls-type-small text-white/70">
                  {data.shift_wishes.answered ? "Ändern geht bis " : "Die Leitung fragt – sag es bis "}{wishDeadline(data.shift_wishes.deadline_at)}.
                </span>
              </span>
              <span className="inline-flex shrink-0 items-center gap-1 tls-type-label text-brand">
                {data.shift_wishes.answered ? "Ansehen" : "Wünsche abgeben"} <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </span>
            </Link>
          ) : null}

          {(data.incoming || []).length ? (
            <section aria-labelledby="duty-incoming-heading" className="mb-10" data-testid="event-duty-incoming">
              <h2 id="duty-incoming-heading" className="tls-type-section mb-4">Tausch-Anfragen</h2>
              <ul className="space-y-3">
                {data.incoming.map((row) => (
                  <li key={row.id}>
                    <Glow as="article" active className="block rounded-sm border border-brand/40 bg-brand/[0.06] p-4 sm:p-5" data-testid={`event-duty-incoming-${row.id}`}>
                      <p className="flex items-center gap-2 font-semibold text-white">
                        <ArrowLeftRight className="h-4 w-4 shrink-0 text-brand" aria-hidden="true" />
                        <span className="tls-wrap">{row.from_name} fragt nach einem Tausch</span>
                      </p>
                      <dl className="mt-3 grid gap-2 text-white/85 sm:grid-cols-2">
                        <div className="min-w-0"><dt className="tls-type-label text-white/55">Du übernimmst</dt><dd className="tabular-nums tls-wrap">{row.take_line}</dd></div>
                        <div className="min-w-0"><dt className="tls-type-label text-white/55">{row.from_name} übernimmt deinen Dienst</dt><dd className="tabular-nums tls-wrap">{row.give_line}</dd></div>
                      </dl>
                      <p className="mt-3 tls-type-small text-white/55">Sagst du zu, entscheidet danach die Leitung. Bis dahin bleibt alles, wie es ist.</p>
                      <div className="mt-4 flex flex-wrap gap-2">
                        <button type="button" onClick={() => answer(row, true)} disabled={busy} data-testid={`event-duty-incoming-yes-${row.id}`}
                          className="tls-btn tls-btn--primary inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Zusagen</button>
                        <button type="button" onClick={() => answer(row, false)} disabled={busy} data-testid={`event-duty-incoming-no-${row.id}`}
                          className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Ablehnen</button>
                      </div>
                    </Glow>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {/* Ansprechperson eines Bereichs (#2635, Stufe 4, Teil 3): dort „geleistet“ für die anderen festhalten. */}
          {data.contact_done_url ? (
            <Link to={data.contact_done_url} data-testid="event-duty-contact-done"
              className="tls-btn tls-btn--secondary mb-8 flex min-h-11 w-full items-center justify-between gap-3 rounded-sm px-4 py-3 text-left normal-case tracking-normal">
              <span className="flex min-w-0 items-center gap-2"><ClipboardCheck className="h-5 w-5 shrink-0 text-brand" aria-hidden="true" />
                <span className="tls-wrap">Du bist Ansprechperson – geleistete Dienste in deinem Bereich festhalten</span></span>
              <ArrowRight className="h-4 w-4 shrink-0" aria-hidden="true" />
            </Link>
          ) : null}

          <section aria-labelledby="duty-mine-heading" className="mb-12">
            <h2 id="duty-mine-heading" className="tls-type-section mb-4">Deine Dienste</h2>
            <div className="space-y-8">
              {days.map((day, dayIndex) => (
                <div key={day.date}>
                  <h3 className="tls-type-label mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-white/60">
                    <span>{dayLabel(day.date)}{dayTitles[day.date] ? ` · ${dayTitles[day.date]}` : ""}</span>
                    {/* „Halber Tag frei“ (#2718): nur ein Teil der Schichten - der Rest ist frei. */}
                    {data.day_free?.[day.date] ? (
                      <span className="inline-flex items-center gap-1.5 rounded-sm border border-ok/40 bg-ok/10 px-2 py-0.5 normal-case tracking-normal text-white" data-testid={`event-duty-free-${day.date}`}>
                        <Sun className="h-3.5 w-3.5 text-ok" aria-hidden="true" /> Halber Tag frei · {data.day_free[day.date].text}
                      </span>
                    ) : null}
                  </h3>
                  <StaggerIn as="ul" className="space-y-3">
                    {day.blocks.map((block, index) => (
                      <li key={block.id}>
                        <DutyCard block={block} area={areas[block.area_id]} cancelled={event.cancelled} event={event}
                          glow={!event.cancelled && data.first_seen && dayIndex === 0 && index === 0}
                          requests={data.requests || []} busy={busy} onAsk={setAsking} onWithdraw={withdraw} />
                      </li>
                    ))}
                  </StaggerIn>
                </div>
              ))}
            </div>
          </section>
          {asking ? (
            <DutyRequestSheet block={asking} area={areas[asking.area_id]} areas={data.areas || []} days={event.days || []} saving={busy}
              swaps={asking.kind === "break" ? [] : swapOptions(plan)} areaNames={Object.fromEntries((data.areas || []).map((area) => [area.id, area.name]))}
              onClose={() => setAsking(null)} onSubmit={submitRequest} />
          ) : null}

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
                            <span className={`min-w-0 tls-wrap ${block.me ? "font-semibold text-brand" : block.kind === "break" ? "tls-type-small text-white/55" : "text-white"}`}>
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
      </div>
    </PublicLayout>
  );
}

function DutyCard({ block, area = {}, glow = false, cancelled = false, event = {}, requests = [], busy = false, onAsk, onWithdraw }) {
  const pauseOnly = block.kind === "break";
  const where = [area.location, area.place].filter(Boolean).join(" · ");
  const request = requestFor(block.id, requests);
  const canAsk = requestable(block, { cancelled }) && !request?.open && Boolean(onAsk);
  const calendar = !pauseOnly && !cancelled && requestable(block) ? dutyCalendarItem(block, area, event) : null;
  return (
    <Glow as="article" active={glow} className={`block rounded-sm border border-white/10 bg-[#121212] p-4 sm:p-5 ${cancelled ? "opacity-75" : ""}`}
      data-testid={`event-duty-block-${block.id}`} data-cancelled={cancelled ? "true" : undefined}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        {/* Schicht (#2718): „Früh · 08:00–13:00“ - der Name so, wie die Leitung ihn vergeben hat. */}
        <p className={`text-2xl font-bold tabular-nums text-white sm:text-3xl tls-wrap ${cancelled ? "line-through decoration-white/50" : ""}`} data-testid={`event-duty-time-${block.id}`}>
          {block.shift_name ? <span className="text-white/70">{block.shift_name} · </span> : null}{rangeText(block.start_at, block.end_at)}
        </p>
        <p className={`tls-type-small ${cancelled ? "font-semibold text-warn" : "text-white/55"}`}>{cancelled ? "Entfällt" : durationText(block.minutes)}</p>
      </div>
      {/* Stufe 4: was die Leitung nach dem Dienst erfasst hat - nur am eigenen Dienst. */}
      {DONE_CHIP[block.done_state] ? (
        <div className="mt-2">
          <StatusChip kind={DONE_CHIP[block.done_state].kind} testId={`event-duty-done-${block.id}`}
            label={block.done_state === "done" ? `${DONE_CHIP.done.label} · ${durationText(block.done_minutes)}` : DONE_CHIP[block.done_state].label} />
        </div>
      ) : null}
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
            <ul className="space-y-2">
              {block.breaks.map((pause) => {
                const pauseRequest = requestFor(pause.id, requests);
                const askPause = requestable(pause, { cancelled }) && !pauseRequest?.open && Boolean(onAsk);
                return (
                  <li key={pause.id} className="space-y-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="inline-flex items-center gap-2 rounded-sm border border-white/10 bg-white/5 px-2.5 py-1 tls-type-small tabular-nums text-white/80">
                        <Coffee className="h-4 w-4" aria-hidden="true" /> Pause {rangeText(pause.start_at, pause.end_at)}
                      </span>
                      {/* Stufe 2: eine Pause im Dienst kann eine andere Zeit bekommen - der Wunsch geht an die Leitung. */}
                      {askPause ? (
                        <button type="button" onClick={() => onAsk(pause)} disabled={busy} data-testid={`event-duty-ask-${pause.id}`}
                          className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-3 tls-type-small">Andere Zeit wünschen</button>
                      ) : null}
                    </div>
                    {pauseRequest ? <RequestState request={pauseRequest} busy={busy} onWithdraw={onWithdraw} /> : null}
                  </li>
                );
              })}
            </ul>
          ) : null}
        </div>
      )}
      {request ? <RequestState request={request} busy={busy} onWithdraw={onWithdraw} /> : null}
      {calendar || canAsk ? (
        <div className="mt-4 flex flex-wrap gap-2 border-t border-white/10 pt-4" data-testid={`event-duty-actions-${block.id}`}>
          {calendar ? <AddToCalendar item={calendar} testId={`event-duty-calendar-${block.id}`} /> : null}
          {canAsk ? (
            <button type="button" onClick={() => onAsk(block)} disabled={busy} data-testid={`event-duty-ask-${block.id}`}
              className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
              <MessageSquarePlus className="h-4 w-4" aria-hidden="true" /> Änderung wünschen
            </button>
          ) : null}
        </div>
      ) : null}
    </Glow>
  );
}

/** Der Wunsch zu einem Block: Stand, was gewünscht ist, Antwort der Leitung - offen mit „Zurückziehen“. */
function RequestState({ request, busy, onWithdraw }) {
  const waiting = request.status === "partner" ? `Wartet auf die Zusage von ${request.partner_name || "der anderen Person"}.` : "";
  return (
    <div className="mt-4 rounded-sm border border-white/10 bg-white/[0.03] px-3 py-3" data-testid={`event-duty-request-${request.id}`} data-status={request.status}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <StatusChip kind={REQUEST_CHIP[request.status] || "waiting"} label={`Wunsch: ${request.status_label}`} />
        <span className="tls-type-small text-white/60">{request.kind_label}</span>
      </div>
      {request.wish_text ? <p className="mt-2 tls-type-small tabular-nums text-white/85 tls-wrap">{request.wish_text}</p> : null}
      {waiting ? <p className="mt-1 tls-type-small text-white/60">{waiting}</p> : null}
      {request.answer ? (
        <p className="mt-2 tls-type-small text-white/85 tls-wrap" data-testid={`event-duty-request-answer-${request.id}`}>
          <span className="font-semibold">Antwort der Leitung:</span> {request.answer}
        </p>
      ) : null}
      {/* Bestätigt heißt eingetragen - auch nach „selbst ändern“ der Leitung (Review #2635); sichtbar mit dem nächsten Veröffentlichen. */}
      {request.status === "approved" && !request.in_plan ? (
        <p className="mt-1 tls-type-small text-white/60">Eingetragen – du siehst es hier, sobald die Leitung die Änderungen veröffentlicht.</p>
      ) : null}
      {request.open ? (
        <button type="button" onClick={() => onWithdraw(request)} disabled={busy} data-testid={`event-duty-withdraw-${request.id}`}
          className="tls-btn tls-btn--quiet mt-2 inline-flex min-h-11 items-center rounded-sm px-3 tls-type-label">Zurückziehen</button>
      ) : null}
    </div>
  );
}

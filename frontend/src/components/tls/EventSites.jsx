import { useEffect, useState } from "react";
import { Clock, MapPin, Signpost } from "lucide-react";
import { StatusChip } from "@/components/tls/StatusChip";
import { PollCard } from "@/components/tls/EventPolls";
import { normalizeBallotList } from "@/components/tls/ballot/BallotParts";
import { siteLabel, siteStateText, siteTimeLine } from "@/lib/eventSites";

// Der Ablauf eines Events mit Standorten und Plänen (#2636): je Standort Zeit, Ort und der Plan, der gilt - oder „noch
// offen“ mit der Abstimmung gleich darunter. Ein abgesagter Standort bleibt stehen, durchgestrichen mit Grund, damit
// niemand ihn sucht. Die Zeit des Events oben (Fakten, Countdown, Kalender) kommt vom Server und passt schon dazu.

function stateChip(site) {
  if (site.cancelled) return { kind: "cancelled", label: "Fällt aus" };
  if (!site.has_plans) return null;
  return site.decided ? { kind: "joined", label: siteStateText(site) } : { kind: "waiting", label: siteStateText(site) };
}

export function EventSites({ event, accessToken = "", hasUser = false, now }) {
  const sites = event?.locations || [];
  const [polls, setPolls] = useState(() => normalizeBallotList(event?.polls));
  useEffect(() => { setPolls(normalizeBallotList(event?.polls)); }, [event?.polls]);
  const byId = new Map(polls.map((poll) => [poll.id, poll]));
  const skipped = new Set(event?.own_registration?.skipped_locations || []);
  const replace = (fresh) => {
    const [next] = normalizeBallotList([fresh]);
    if (next) setPolls((current) => current.map((poll) => (poll.id === next.id ? next : poll)));
  };
  return (
    <section className="min-w-0" data-testid="event-sites">
      <h2 className="tls-type-section mb-4 inline-flex items-center gap-2">
        <Clock className="w-5 h-5 text-event" aria-hidden="true" /> Ablauf
      </h2>
      <ol className="space-y-3">
        {sites.map((site, index) => {
          const chip = stateChip(site);
          const poll = site.poll_id && !site.cancelled ? byId.get(site.poll_id) : null;
          const plans = site.plans || [];
          const where = [site.place_name && site.place_name !== site.name ? site.place_name : "", site.address_line].filter(Boolean).join(" · ");
          return (
            <li key={site.key || index} className={`border rounded-sm p-4 sm:p-5 space-y-3 min-w-0 ${site.cancelled ? "border-quiet/30 bg-quiet/5" : "border-white/10 bg-surface-1"}`}
              data-testid={`event-site-${site.key || index}`} data-cancelled={site.cancelled ? "1" : undefined}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  {siteTimeLine(site, { now }) ? (
                    <div className={`tls-type-label ${site.cancelled ? "text-quiet line-through" : "text-event"}`} data-testid={`event-site-${site.key || index}-time`}>{siteTimeLine(site, { now })}</div>
                  ) : null}
                  <h3 className={`tls-type-card wrap-break-word ${site.cancelled ? "line-through text-white/55" : ""}`}>{siteLabel(site, index)}</h3>
                  {where ? (
                    <p className={`mt-1 tls-type-small inline-flex items-start gap-2 min-w-0 ${site.cancelled ? "text-white/45 line-through" : "text-white/70"}`}>
                      <MapPin className="w-4 h-4 text-event shrink-0 mt-0.5" aria-hidden="true" /> <span className="min-w-0 wrap-break-word">{where}</span>
                    </p>
                  ) : null}
                </div>
                {chip ? <StatusChip kind={chip.kind} label={chip.label} testId={`event-site-${site.key || index}-state`} /> : null}
              </div>
              {site.cancelled ? (
                <p className="tls-type-small text-white/75 wrap-break-word" data-testid={`event-site-${site.key || index}-reason`}>
                  {site.cancel_reason ? `Fällt aus: ${site.cancel_reason.replace(/^Alle Pläne abgesagt: /, "")}` : "Fällt aus."}
                </p>
              ) : null}
              {!site.cancelled && skipped.has(site.key) ? (
                <p className="tls-type-small text-quiet" data-testid={`event-site-${site.key || index}-skipped`}>Laut deiner Anmeldung kommst du nicht zu diesem Standort.</p>
              ) : null}
              {site.note && !site.cancelled ? <p className="tls-type-small text-white/60 wrap-break-word">{site.note}</p> : null}
              {plans.length && !site.cancelled ? (
                <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3" aria-label={`Pläne für ${siteLabel(site, index)}`}>
                  {plans.map((plan) => (
                    <li key={plan.key} className={`border rounded-sm px-3 py-2 min-w-0 ${plan.cancelled ? "border-white/5 text-white/45" : plan.current ? "border-event/50 bg-event/5" : "border-white/10"}`}
                      data-testid={`event-site-${site.key || index}-plan-${plan.key}`} data-current={plan.current ? "1" : undefined}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className={`tls-type-label inline-flex items-center gap-1.5 ${plan.cancelled ? "line-through" : "text-event"}`}>
                          <Signpost className="w-3.5 h-3.5" aria-hidden="true" /> {plan.label}
                        </span>
                        {plan.cancelled ? <span className="tls-type-small">abgesagt</span> : plan.current && site.decided ? <span className="tls-type-small text-ok">gilt</span> : null}
                      </div>
                      <div className={`tls-type-small font-bold wrap-break-word ${plan.cancelled ? "line-through" : "text-white"}`}>{plan.name || plan.address_line}</div>
                      {plan.own_time && plan.start_date ? <div className="tls-type-small text-white/60">{siteTimeLine(plan, { now })}</div> : null}
                      {plan.cancelled && plan.cancel_reason ? <div className="tls-type-small wrap-break-word">{plan.cancel_reason}</div> : null}
                      {!plan.cancelled && plan.note ? <div className="tls-type-small text-white/60 wrap-break-word">{plan.note}</div> : null}
                    </li>
                  ))}
                </ul>
              ) : null}
              {poll ? (
                <ul>
                  <PollCard poll={poll} eventId={event.id} accessToken={accessToken} onSaved={replace} now={now || new Date()} hasUser={hasUser} compact />
                </ul>
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export default EventSites;

import { ArrowDown, ArrowUp, Ban, CheckCircle2, Clock, MapPin, Plus, RotateCcw, Signpost, Trash2, Users, X } from "lucide-react";
import { StatusChip } from "@/components/tls/StatusChip";
import { toDateTimeLocalInput, normalizeDateTimeFields } from "@/lib/datetime";
import { MAX_SITE_PLANS, attendanceText, emptySitePlan, formToSitePlans, planLetter, sitePlansError, sitePlansToForm } from "@/lib/eventSites";

// Standorte eines Events (#203): hinzufügen, entfernen, sortieren. Jeder Standort hat Name
// (optional), Adresse, eigene Zeiten und eine Platzzahl als Hinweis. Ein Event mit einem
// Standort nutzt weiter die Felder oben; die Liste hier ist für „2, 3 oder mehr“.
// Die Anmeldung bleibt je Event - die Platzzahl je Standort ist eine Angabe, kein Limit.
//
// Pläne A/B/C je Standort (#2636): Ein Standort ist fix oder hat Pläne (Ausweichorte, über die abgestimmt wird). Die
// Pläne gehen mit „Speichern“; absagen, festlegen und „findet doch statt“ wirken sofort über eigene Knöpfe (``onAction``)
// - nur bei gespeicherten Standorten und ohne ungespeicherte Änderungen. Den Zustand zeigt ``sites`` (die Ansicht des
// Servers), die Maske selbst schickt ihn nie.

const DATE_FIELDS = ["start_date", "end_date", "door_time"];

export function emptyLocation() {
  return { key: "", name: "", address: "", postal_code: "", city: "", country: "Österreich", start_date: "", end_date: "", door_time: "", max_participants: "", note: "", plans: [] };
}

export function locationsToForm(locations) {
  return (locations || []).map((place) => ({
    key: place.key || "",
    name: place.name || "",
    address: place.address || "",
    postal_code: place.postal_code || "",
    city: place.city || "",
    country: place.country || "",
    start_date: toDateTimeLocalInput(place.start_date),
    end_date: toDateTimeLocalInput(place.end_date),
    door_time: toDateTimeLocalInput(place.door_time),
    max_participants: place.max_participants ?? "",
    note: place.note || "",
    plans: sitePlansToForm(place.plans),
  }));
}

export function formToLocations(form) {
  return (form || []).map((place, index) => {
    const payload = { ...place, key: place.key || `ort-${index + 1}`, max_participants: place.max_participants === "" ? null : Number(place.max_participants),
      plans: formToSitePlans(place.plans) };
    return normalizeDateTimeFields(payload, DATE_FIELDS);
  });
}

export function locationsFormError(form) {
  // Bei mehreren Standorten mit Plänen braucht jeder einen eigenen Beginn (#2636) - sonst kann die Zeit nicht nachrücken.
  const needsStart = (form || []).length > 1 && (form || []).some((place) => (place.plans || []).length);
  for (const [index, place] of (form || []).entries()) {
    const label = place.name?.trim() || `Standort ${index + 1}`;
    if (needsStart && !place.start_date) return `${label}: Bei mehreren Standorten mit Plänen braucht jeder Standort einen eigenen Beginn – sonst kann die Zeit des Events nicht nachrücken.`;
    if (!(place.plans || []).length && !place.name?.trim() && !place.address?.trim() && !place.city?.trim()) return `Standort ${index + 1}: Name oder Adresse fehlt.`;
    if (place.max_participants !== "" && !/^\d+$/.test(String(place.max_participants))) return `Standort ${index + 1}: Plätze als Zahl.`;
    const plans = sitePlansError(place.plans, label);
    if (plans) return plans;
  }
  return "";
}

/** Plan A aus dem, was am Standort schon steht - so geht beim ersten Ausweichort nichts verloren. */
export function planFromLocation(place) {
  return { ...emptySitePlan(), name: place?.name || "", address: place?.address || "", postal_code: place?.postal_code || "",
    city: place?.city || "", country: place?.country || "Österreich" };
}

function PlanState({ view, testId }) {
  if (!view) return <StatusChip kind="soon" label="Neu – erst speichern" testId={testId} />;
  if (view.cancelled) return <StatusChip kind="cancelled" label="Abgesagt" testId={testId} />;
  if (view.chosen) return <StatusChip kind="joined" label="Festgelegt" testId={testId} />;
  if (view.current) return <StatusChip kind="waiting" label="Gilt, noch offen" testId={testId} />;
  return <StatusChip kind="free" label="Offen" testId={testId} />;
}

// Was einen Plan „mit Inhalt“ macht - dann fragt „Fix“ nach, bevor er verworfen wird.
const PLAN_CONTENT = ["name", "address", "postal_code", "city", "note", "start_date", "end_date", "door_time"];

export function EventLocationsSection({ value, onChange, sites = [], onAction = null, actionsBlocked = "", confirmDropPlans = null }) {
  const places = value || [];
  const views = new Map((sites || []).map((site) => [site.key, site]));
  const setPlace = (index, patch) => onChange(places.map((place, i) => (i === index ? { ...place, ...patch } : place)));
  const move = (index, delta) => {
    const next = [...places];
    const target = index + delta;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    onChange(next);
  };
  const setPlan = (index, planIndex, patch) => setPlace(index, { plans: places[index].plans.map((plan, i) => (i === planIndex ? { ...plan, ...patch } : plan)) });
  const movePlan = (index, planIndex, delta) => {
    const next = [...places[index].plans];
    const target = planIndex + delta;
    if (target < 0 || target >= next.length) return;
    [next[planIndex], next[target]] = [next[target], next[planIndex]];
    setPlace(index, { plans: next });
  };
  // „Fix“ verwirft die Pläne - mit Inhalt erst nach einer Rückfrage (Nachprüfung #2636), per Klick wie per Pfeiltaste.
  const toFixed = async (index, place) => {
    const filled = (place.plans || []).some((plan) => PLAN_CONTENT.some((field) => String(plan[field] || "").trim()));
    if (filled && confirmDropPlans && !(await confirmDropPlans(place, index))) return false;
    setPlace(index, { plans: [] });
    return true;
  };
  const toPlans = (index, place) => setPlace(index, { plans: [planFromLocation(place), emptySitePlan()] });
  // Pfeiltasten in der Radiogruppe „Fix / Pläne“: wechseln und den Fokus mitnehmen.
  const switchByArrow = async (ev, index, place, withPlans) => {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(ev.key)) return;
    ev.preventDefault();
    const group = ev.currentTarget.parentElement;
    const wantPlans = !withPlans;
    if (wantPlans) toPlans(index, place);
    else if (!(await toFixed(index, place))) return;
    group?.querySelector(`[data-testid="event-location-${index}-${wantPlans ? "with-plans" : "fixed"}"]`)?.focus();
  };
  const error = locationsFormError(places);
  const input = "w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm tls-type-small";
  const fieldLabel = "uppercase tracking-widest text-white/45 font-bold mb-1";
  const canAct = Boolean(onAction) && !actionsBlocked;

  return (
    <section className="border border-[#9F7AEA]/30 rounded-sm p-4 space-y-3" data-testid="event-locations">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="tls-type-card inline-flex items-center gap-2"><MapPin className="w-4 h-4 text-[#9F7AEA]" /> Standorte</h3>
        <button type="button" onClick={() => onChange([...places, emptyLocation()])} className="inline-flex items-center gap-2 px-3 py-2 border border-white/15 text-white/70 hover:text-white tls-type-label rounded-sm" data-testid="event-locations-add">
          <Plus className="w-3.5 h-3.5" /> Standort
        </button>
      </div>
      {!places.length ? (
        <p className="tls-type-small text-white/55">Findet das Event an mehreren Orten statt (Treffpunkt, Halle, Lokal), kommen sie hier hin – jeder mit eigenem Datum, Zeiten, Adresse und Karte. Mit einem Ort reichen die Felder oben.</p>
      ) : (
        <>
          <p className="tls-type-small text-white/55">Der erste Standort, der stattfindet, ist der Hauptort und steht auch in Listen und in der App. Die Anmeldung gilt für das ganze Event; wer will, wählt einzelne Standorte ab. „Plätze“ ist ein Hinweis, kein Limit.</p>
          {actionsBlocked && onAction ? <p className="tls-type-small text-quiet" data-testid="event-sites-save-first">{actionsBlocked}</p> : null}
          {places.map((place, index) => {
            const view = views.get(place.key);
            const saved = Boolean(view);
            const withPlans = (place.plans || []).length > 0;
            const label = place.name?.trim() || `Standort ${index + 1}`;
            const planViews = new Map((view?.plans || []).map((plan) => [plan.key, plan]));
            return (
              <div key={place.key || `neu-${index}`} className={`border rounded-sm p-3 grid gap-2 md:grid-cols-12 ${view?.cancelled ? "border-quiet/40 bg-quiet/5" : "border-white/10"}`} data-testid={`event-location-${index}`}>
                <div className="md:col-span-12 flex flex-wrap items-center justify-between gap-2 tls-type-label text-white/45">
                  <span className="inline-flex flex-wrap items-center gap-2">
                    <span>Standort {index + 1}{index === 0 ? " · Hauptort" : ""}</span>
                    {view?.cancelled ? <StatusChip kind="cancelled" label="Fällt aus" testId={`event-location-${index}-cancelled`} /> : null}
                    {view?.attendance ? (
                      <span className="inline-flex items-center gap-1 normal-case tracking-normal text-white/60" data-testid={`event-location-${index}-attendance`}>
                        <Users className="w-3.5 h-3.5" aria-hidden="true" /> {attendanceText(view.attendance)}
                      </span>
                    ) : null}
                  </span>
                  <span className="flex items-center gap-1">
                    <button type="button" onClick={() => move(index, -1)} disabled={index === 0} className="p-1.5 border border-white/10 rounded-sm disabled:opacity-30" aria-label={`Standort ${index + 1} nach oben`}><ArrowUp className="w-3.5 h-3.5" /></button>
                    <button type="button" onClick={() => move(index, 1)} disabled={index === places.length - 1} className="p-1.5 border border-white/10 rounded-sm disabled:opacity-30" aria-label={`Standort ${index + 1} nach unten`}><ArrowDown className="w-3.5 h-3.5" /></button>
                    <button type="button" onClick={() => onChange(places.filter((_, i) => i !== index))} className="p-1.5 border border-live/40 text-live rounded-sm" aria-label={`Standort ${index + 1} entfernen`}><Trash2 className="w-3.5 h-3.5" /></button>
                  </span>
                </div>
                {view?.cancelled ? (
                  <p className="md:col-span-12 tls-type-small text-white/75 wrap-break-word" data-testid={`event-location-${index}-reason`}>
                    Abgesagt{view.cancel_reason ? `: ${view.cancel_reason}` : ""}
                  </p>
                ) : null}
                <label className="md:col-span-6 tls-type-small"><div className={fieldLabel}>{withPlans ? "Name des Standorts" : "Veranstaltungsort (Name, optional)"}</div><input value={place.name} onChange={(ev) => setPlace(index, { name: ev.target.value })} className={input} placeholder={withPlans ? "Rodeln" : "Vereinsheim, Gemeindesaal Telfs"} data-testid={`event-location-name-${index}`} /></label>
                {/* Fix oder mit Plänen (#2636): ein Umschalter statt zweier Haken. */}
                <div className="md:col-span-6 tls-type-small">
                  <div className={fieldLabel}>Ort</div>
                  {/* Radiogruppe wie üblich (Review #2636): Tab führt zur gewählten Option, Pfeiltasten wechseln. */}
                  <div role="radiogroup" aria-label={`${label}: fix oder mit Plänen`} className="inline-flex border border-white/10 rounded-sm overflow-hidden">
                    <button type="button" role="radio" aria-checked={!withPlans} tabIndex={withPlans ? -1 : 0} onClick={() => { if (withPlans) toFixed(index, place); }}
                      onKeyDown={(ev) => switchByArrow(ev, index, place, withPlans)}
                      className={`min-h-11 px-3 py-2 tls-type-label ${!withPlans ? "bg-event/20 text-white" : "text-white/60"}`} data-testid={`event-location-${index}-fixed`}>Fix</button>
                    <button type="button" role="radio" aria-checked={withPlans} tabIndex={withPlans ? 0 : -1} onClick={() => { if (!withPlans) toPlans(index, place); }}
                      onKeyDown={(ev) => switchByArrow(ev, index, place, withPlans)}
                      className={`min-h-11 px-3 py-2 tls-type-label inline-flex items-center gap-1.5 ${withPlans ? "bg-event/20 text-white" : "text-white/60"}`} data-testid={`event-location-${index}-with-plans`}>
                      <Signpost className="w-3.5 h-3.5" aria-hidden="true" /> Pläne A, B, C
                    </button>
                  </div>
                </div>
                {!withPlans ? (
                  <>
                    <label className="md:col-span-6 tls-type-small"><div className={fieldLabel}>Adresse</div><input value={place.address} onChange={(ev) => setPlace(index, { address: ev.target.value })} className={input} placeholder="Bahnhofstraße 1" /></label>
                    <label className="md:col-span-2 tls-type-small"><div className={fieldLabel}>PLZ</div><input value={place.postal_code} onChange={(ev) => setPlace(index, { postal_code: ev.target.value })} className={input} placeholder="6410" /></label>
                    <label className="md:col-span-4 tls-type-small"><div className={fieldLabel}>Stadt</div><input value={place.city} onChange={(ev) => setPlace(index, { city: ev.target.value })} className={input} placeholder="Telfs" /></label>
                    <label className="md:col-span-3 tls-type-small"><div className={fieldLabel}>Land</div><input value={place.country} onChange={(ev) => setPlace(index, { country: ev.target.value })} className={input} placeholder="Österreich" /></label>
                  </>
                ) : null}
                <label className="md:col-span-3 tls-type-small"><div className={fieldLabel}>Plätze (Hinweis)</div><input value={place.max_participants} onChange={(ev) => setPlace(index, { max_participants: ev.target.value })} inputMode="numeric" className={input} placeholder="optional" /></label>
                <label className="md:col-span-4 tls-type-small"><div className={fieldLabel}>Start</div><input type="datetime-local" value={place.start_date} onChange={(ev) => setPlace(index, { start_date: ev.target.value })} className={input} data-testid={`event-location-start-${index}`} /></label>
                <label className="md:col-span-4 tls-type-small"><div className={fieldLabel}>Ende</div><input type="datetime-local" value={place.end_date} onChange={(ev) => setPlace(index, { end_date: ev.target.value })} className={input} data-testid={`event-location-end-${index}`} /></label>
                <label className="md:col-span-4 tls-type-small"><div className={fieldLabel}>Einlass</div><input type="datetime-local" value={place.door_time} onChange={(ev) => setPlace(index, { door_time: ev.target.value })} className={input} /></label>
                <label className="md:col-span-12 tls-type-small"><div className={fieldLabel}>Hinweis</div><input value={place.note} onChange={(ev) => setPlace(index, { note: ev.target.value })} className={input} placeholder="z. B. Treffpunkt Parkplatz, Fahrt mit dem Bus" /></label>

                {withPlans ? (
                  <div className="md:col-span-12 border-t border-white/10 pt-3 space-y-2" data-testid={`event-location-${index}-plans`}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="tls-type-label text-event inline-flex items-center gap-2"><Signpost className="w-3.5 h-3.5" aria-hidden="true" /> Pläne für {label}</span>
                      <button type="button" onClick={() => setPlace(index, { plans: [...place.plans, emptySitePlan()] })} disabled={place.plans.length >= MAX_SITE_PLANS}
                        className="inline-flex min-h-11 items-center gap-2 px-3 py-2 border border-white/15 text-white/70 hover:text-white tls-type-label rounded-sm disabled:opacity-40" data-testid={`event-location-${index}-plan-add`}>
                        <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Plan {planLetter(place.plans.length)}
                      </button>
                    </div>
                    <p className="tls-type-small text-white/55">Plan A ist der Ort, mit dem ihr rechnet. Über die Pläne kann abgestimmt werden; ohne Eingriff entscheidet die Abstimmung. Ein Plan übernimmt die Zeit des Standorts – oder hat eine eigene.</p>
                    <ol className="space-y-2">
                      {place.plans.map((plan, planIndex) => {
                        const planView = saved && plan.key ? planViews.get(plan.key) : null;
                        const letter = planLetter(planIndex);
                        const hasTime = Boolean(plan.start_date || plan.end_date || plan.door_time);
                        return (
                          <li key={plan.key || `neu-${planIndex}`} className={`border rounded-sm p-3 grid gap-2 md:grid-cols-12 ${planView?.cancelled ? "border-quiet/40 bg-quiet/5" : planView?.current ? "border-event/50 bg-event/5" : "border-white/10"}`}
                            data-testid={`event-location-${index}-plan-${planIndex}`}>
                            <div className="md:col-span-12 flex flex-wrap items-center justify-between gap-2">
                              <span className="inline-flex flex-wrap items-center gap-2">
                                <span className={`tls-type-label text-event ${planView?.cancelled ? "line-through" : ""}`}>Plan {letter}</span>
                                <PlanState view={planView} testId={`event-location-${index}-plan-${planIndex}-state`} />
                              </span>
                              <span className="flex flex-wrap items-center gap-1">
                                {planView && canAct && !view.cancelled && !planView.cancelled && !planView.chosen ? (
                                  <button type="button" onClick={() => onAction("choose_plan", view, planView)} className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-1.5 px-3 py-2 rounded-sm tls-type-label" data-testid={`event-location-${index}-plan-${planIndex}-choose`}>
                                    <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" /> Festlegen
                                  </button>
                                ) : null}
                                {planView && canAct && !view.cancelled && !planView.cancelled ? (
                                  <button type="button" onClick={() => onAction("cancel_plan", view, planView)} className="tls-btn tls-btn--danger inline-flex min-h-11 items-center gap-1.5 px-3 py-2 rounded-sm tls-type-label" data-testid={`event-location-${index}-plan-${planIndex}-cancel`}>
                                    <Ban className="w-3.5 h-3.5" aria-hidden="true" /> Absagen
                                  </button>
                                ) : null}
                                {planView && canAct && planView.cancelled ? (
                                  <button type="button" onClick={() => onAction("reopen_plan", view, planView)} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-1.5 px-3 py-2 rounded-sm tls-type-label" data-testid={`event-location-${index}-plan-${planIndex}-reopen`}>
                                    <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" /> Absage zurücknehmen
                                  </button>
                                ) : null}
                                <button type="button" onClick={() => movePlan(index, planIndex, -1)} disabled={planIndex === 0} className="p-1.5 border border-white/10 rounded-sm disabled:opacity-30 min-h-11 min-w-11 inline-flex items-center justify-center" aria-label={`${label}: Plan ${letter} nach oben`}><ArrowUp className="w-3.5 h-3.5" /></button>
                                <button type="button" onClick={() => movePlan(index, planIndex, 1)} disabled={planIndex === place.plans.length - 1} className="p-1.5 border border-white/10 rounded-sm disabled:opacity-30 min-h-11 min-w-11 inline-flex items-center justify-center" aria-label={`${label}: Plan ${letter} nach unten`}><ArrowDown className="w-3.5 h-3.5" /></button>
                                <button type="button" onClick={() => setPlace(index, { plans: place.plans.filter((_, i) => i !== planIndex) })} disabled={Boolean(planView?.chosen)} className="p-1.5 border border-live/40 text-live rounded-sm disabled:opacity-30 min-h-11 min-w-11 inline-flex items-center justify-center" aria-label={`${label}: Plan ${letter} entfernen`}><X className="w-3.5 h-3.5" /></button>
                              </span>
                            </div>
                            {planView?.cancelled && planView.cancel_reason ? <p className="md:col-span-12 tls-type-small text-white/70 wrap-break-word" data-testid={`event-location-${index}-plan-${planIndex}-reason`}>Abgesagt: {planView.cancel_reason}</p> : null}
                            <label className="md:col-span-6 tls-type-small"><div className={fieldLabel}>Ort oder Treffpunkt (Name)</div><input value={plan.name} onChange={(ev) => setPlan(index, planIndex, { name: ev.target.value })} maxLength={120} className={input} placeholder="Rodelbahn Hochegg" data-testid={`event-location-${index}-plan-${planIndex}-name`} /></label>
                            <label className="md:col-span-6 tls-type-small"><div className={fieldLabel}>Adresse</div><input value={plan.address} onChange={(ev) => setPlan(index, planIndex, { address: ev.target.value })} maxLength={120} className={input} placeholder="Straße und Nummer" /></label>
                            <label className="md:col-span-2 tls-type-small"><div className={fieldLabel}>PLZ</div><input value={plan.postal_code} onChange={(ev) => setPlan(index, planIndex, { postal_code: ev.target.value })} maxLength={20} className={input} placeholder="6410" /></label>
                            <label className="md:col-span-5 tls-type-small"><div className={fieldLabel}>Stadt</div><input value={plan.city} onChange={(ev) => setPlan(index, planIndex, { city: ev.target.value })} maxLength={120} className={input} placeholder="Telfs" data-testid={`event-location-${index}-plan-${planIndex}-city`} /></label>
                            <label className="md:col-span-5 tls-type-small"><div className={fieldLabel}>Land</div><input value={plan.country} onChange={(ev) => setPlan(index, planIndex, { country: ev.target.value })} maxLength={120} className={input} placeholder="Österreich" /></label>
                            <label className="md:col-span-12 tls-type-small"><div className={fieldLabel}>Hinweis</div><input value={plan.note} onChange={(ev) => setPlan(index, planIndex, { note: ev.target.value })} maxLength={300} className={input} placeholder="z. B. nur bei genug Schnee, Treffpunkt Talstation" /></label>
                            <details className="md:col-span-12 tls-type-small" open={hasTime}>
                              <summary className="cursor-pointer min-h-11 inline-flex items-center gap-2 text-white/70" data-testid={`event-location-${index}-plan-${planIndex}-time-toggle`}>
                                <Clock className="w-3.5 h-3.5" aria-hidden="true" /> {hasTime ? "Eigene Uhrzeit" : "Eigene Uhrzeit (sonst die des Standorts)"}
                              </summary>
                              <div className="mt-2 grid gap-2 md:grid-cols-3">
                                <label><div className={fieldLabel}>Start</div><input type="datetime-local" value={plan.start_date} onChange={(ev) => setPlan(index, planIndex, { start_date: ev.target.value })} className={input} data-testid={`event-location-${index}-plan-${planIndex}-start`} /></label>
                                <label><div className={fieldLabel}>Ende</div><input type="datetime-local" value={plan.end_date} onChange={(ev) => setPlan(index, planIndex, { end_date: ev.target.value })} className={input} /></label>
                                <label><div className={fieldLabel}>Einlass</div><input type="datetime-local" value={plan.door_time} onChange={(ev) => setPlan(index, planIndex, { door_time: ev.target.value })} className={input} /></label>
                              </div>
                            </details>
                          </li>
                        );
                      })}
                    </ol>
                  </div>
                ) : null}

                {view && onAction ? (
                  <div className="md:col-span-12 flex flex-wrap items-center gap-2 border-t border-white/10 pt-3">
                    {!view.cancelled ? (
                      <button type="button" onClick={() => onAction("cancel_site", view)} disabled={!canAct} className="tls-btn tls-btn--danger inline-flex min-h-11 items-center gap-1.5 px-3 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid={`event-location-${index}-cancel`}>
                        <Ban className="w-3.5 h-3.5" aria-hidden="true" /> Standort absagen
                      </button>
                    ) : (
                      <button type="button" onClick={() => onAction("reopen_site", view)} disabled={!canAct || (view.has_plans && view.plans.every((plan) => plan.cancelled))} className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-1.5 px-3 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid={`event-location-${index}-reopen`}>
                        <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" /> Findet doch statt
                      </button>
                    )}
                    <span className="tls-type-small text-quiet">Wirkt sofort, mit Vorschau der Nachricht an die Angemeldeten.</span>
                  </div>
                ) : null}
              </div>
            );
          })}
          {error && <div className="tls-type-small text-warn" data-testid="event-locations-error">{error}</div>}
          <p className="tls-type-small text-white/45">Ohne eigene Zeit gilt für einen Standort die Zeit des Events. Fällt ein Standort weg oder hat der geltende Plan eine eigene Zeit, rückt die Zeit des Events nach: Beginn ist der früheste Standort, Ende der späteste. Die Karte sucht nach der Adresse; der Name steht daneben.</p>
        </>
      )}
    </section>
  );
}

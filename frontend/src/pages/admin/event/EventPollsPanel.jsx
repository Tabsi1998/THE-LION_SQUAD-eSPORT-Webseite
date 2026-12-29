import { useCallback, useEffect, useId, useState } from "react";
import { Ban, Play, Plus, Signpost, Trash2, Tv, Vote, X } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { PersonPicker } from "@/components/tls/PersonPicker";
import { StatusChip } from "@/components/tls/StatusChip";
import { BallotResult } from "@/components/tls/ballot/BallotParts";
import { formatWhen, normalizeDateTimeFields, toDateTimeLocalInput } from "@/lib/datetime";
import { AUDIENCE_KINDS, REMINDER_DEFAULT_HOURS, pollChip, pollDeadlineText, pollReminderText, pollRuleText, reminderChoices, reminderLabel } from "@/lib/eventPolls";

// Abstimmungen am Event (#2612) in der Verwaltung: anlegen, ändern, früher beenden, löschen. Die Verwaltung sieht nur
// Zahlen - wer wie gestimmt hat, zeigt der Server nie. Sind die Antworten die Ort-Pläne (#2613), lässt sich das
// Ergebnis mit einem Klick als Ort übernehmen. Eigene Knöpfe statt Speichern der Maske: alles hier wirkt sofort.
// Live-Abstimmung am Event-Abend (#1670): Art wählen (Spiel des Abends, Publikumsliebling, Beste Aktion), je Antwort auf
// Wunsch eine Person (sie bekommt beim Sieg das Abzeichen). Sie wartet, bis du sie hier öffnest; der TV-Link steht unter
// TV & Beamer („Live-Abstimmung“).

export const OPTION_MAX = 12;
// So lang darf eine Antwort sein - dieselbe Grenze wie am Server (event_polls.LABEL_MAX).
export const LABEL_MAX = 80;

/** Zu lange Texte (etwa „Plan A: “ plus ein langer Ortsname) auf die Grenze kürzen, mit … am Ende. */
export function clip(text, max = LABEL_MAX) {
  const value = String(text || "");
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

export function emptyPollForm() {
  return { question: "", options: [{ code: "", label: "" }, { code: "", label: "" }], multiple: false, max_choices: 2, closes_at: "",
    results_visibility: "live", voters: "registered", reminder_hours: REMINDER_DEFAULT_HOURS, notify: false, audience: "" };
}

/** Eine Live-Abstimmung (#1670): ohne Frage heißt sie wie ihre Art, je Person eine Stimme, Ergebnis live. */
export function liveForm(audience = "crowd_favourite") {
  return { ...emptyPollForm(), audience, reminder_hours: 0 };
}

/** Eine Abstimmung über die Ort-Pläne: je Plan eine Antwort, der Code ist der Schlüssel des Plans. */
export function pollFormFromPlans(plans) {
  return { ...emptyPollForm(), question: "Welcher Ort?",
    options: (plans || []).map((plan) => ({ code: plan.key, label: clip([plan.label, plan.name].filter(Boolean).join(": ")) })) };
}

/** Eine Abstimmung über die Pläne eines Standorts (#2636): je offenem Plan eine Antwort, gebunden an den Standort. */
export function pollFormFromSite(site) {
  return { ...emptyPollForm(), question: `${site.label}: welcher Plan?`, location_key: site.key,
    options: (site.plans || []).filter((plan) => !plan.cancelled).map((plan) => ({ code: plan.key, label: clip([plan.label, plan.name].filter(Boolean).join(": ")) })) };
}

/** Standorte, über deren Pläne sich noch eine Abstimmung anlegen lässt: findet statt, mindestens zwei offene Pläne, keine Abstimmung. */
export function sitesForPolls(sites, polls) {
  const bound = new Set((polls || []).map((poll) => poll.location_key).filter(Boolean));
  return (sites || []).filter((site) => site.has_plans && !site.cancelled && !bound.has(site.key)
    && (site.plans || []).filter((plan) => !plan.cancelled).length >= 2);
}

export function pollFormFromPoll(poll) {
  const people = poll.option_people || {};
  const personOf = (code) => (people[code]?.user_id ? { id: people[code].user_id, name: people[code].name || "" } : null);
  return { question: poll.question || "", audience: poll.audience || "",
    options: (poll.options || []).map((option) => ({ ...option, ...(poll.audience ? { person: personOf(option.code) } : {}) })), multiple: Number(poll.max_choices) > 1,
    max_choices: Math.max(2, Number(poll.max_choices) || 2), closes_at: toDateTimeLocalInput(poll.closes_at),
    results_visibility: poll.results_visibility || "live", voters: poll.voters || "registered",
    reminder_hours: Number.isInteger(poll.reminder_hours) ? poll.reminder_hours : REMINDER_DEFAULT_HOURS, notify: false };
}

export function pollFormError(form) {
  const question = (form.question || "").trim();
  // Eine Live-Abstimmung ohne Frage heißt wie ihre Art (#1670).
  if (question.length < 3 && !(form.audience && !question)) return "Die Frage braucht mindestens 3 Zeichen.";
  const labels = form.options.map((option) => option.label.trim()).filter(Boolean);
  if (labels.length < 2) return "Mindestens zwei Antworten.";
  if (labels.length !== form.options.length) return "Eine Antwort ist leer – ausfüllen oder entfernen.";
  const long = labels.findIndex((label) => label.length > LABEL_MAX);
  if (long >= 0) return `Antwort ${long + 1}: höchstens ${LABEL_MAX} Zeichen.`;
  if (new Set(labels.map((label) => label.toLowerCase())).size !== labels.length) return "Eine Antwort steht doppelt da.";
  if (form.multiple && !(Number(form.max_choices) >= 2 && Number(form.max_choices) <= form.options.length)) return `Mehrere Antworten: 2 bis ${form.options.length}.`;
  return "";
}

export function formToPoll(form, { create = false } = {}) {
  const payload = {
    question: form.question.trim(),
    options: form.options.map((option) => ({ ...(option.code ? { code: option.code } : {}), label: option.label.trim(),
      ...(form.audience ? { user_id: option.person?.id || null } : {}) })),
    max_choices: form.multiple ? Number(form.max_choices) : 1,
    closes_at: form.closes_at || null,
    results_visibility: form.results_visibility,
    // Wer abstimmt (#2615): nur Angemeldete oder auch ihre Begleitpersonen.
    voters: form.voters || "registered",
    // Erinnerung vor der Frist (#2618): Stunden vorher, 0 = keine.
    reminder_hours: Number.isInteger(Number(form.reminder_hours)) ? Number(form.reminder_hours) : REMINDER_DEFAULT_HOURS,
  };
  normalizeDateTimeFields(payload, ["closes_at"]);
  if (create) payload.notify = Boolean(form.notify);
  // Über die Pläne eines Standorts (#2636): einmal beim Anlegen gebunden, danach fest.
  if (create && form.location_key) payload.location_key = form.location_key;
  // Live-Abstimmung (#1670): die Art beim Anlegen; je Person eine Stimme und Ergebnis live legt der Server fest.
  if (form.audience) {
    payload.max_choices = 1;
    payload.results_visibility = "live";
    if (create) payload.audience = form.audience;
  }
  return payload;
}

/** Der Satz unter der Erinnerung: wem sie wann geht - oder warum es keine gibt. */
export function reminderHint(form, remindedAt, now = new Date()) {
  if (remindedAt) return `Ist am ${formatWhen(remindedAt, { now })} hinausgegangen – je Person nur einmal.`;
  if (!form?.closes_at) return "Nur mit Frist.";
  if (!Number(form.reminder_hours)) return "Niemand wird vor der Frist erinnert.";
  return "An alle, die abstimmen dürfen und noch nicht abgestimmt haben – je Person einmal. Ist die Abstimmung kürzer als der Vorlauf, entfällt sie.";
}

export function PollForm({ initial, onCancel, onSubmit, busy, create, canNotify, closed = false, remindedAt = null, siteBound = false }) {
  const [form, setForm] = useState(initial);
  // Die Antworten einer Abstimmung über die Pläne eines Standorts sind seine Pläne - umbenennen ja, dazu oder weg nein.
  const fixedOptions = siteBound || Boolean(form.location_key);
  const set = (patch) => setForm((current) => ({ ...current, ...patch }));
  const setOption = (index, label) => set({ options: form.options.map((option, i) => (i === index ? { ...option, label } : option)) });
  const setPerson = (index, person) => set({ options: form.options.map((option, i) => (i === index ? { ...option, person } : option)) });
  const live = Boolean(form.audience);
  const error = pollFormError(form);
  const reminderHintId = useId();
  const input = "w-full bg-surface-0 border border-white/10 focus:border-event px-3 py-2 rounded-sm tls-type-small";
  const label = "block tls-type-label text-white/45 mb-1";
  const blockEnter = (ev) => { if (ev.key === "Enter") ev.preventDefault(); };
  return (
    <div className="border border-event/30 rounded-sm p-4 space-y-3" data-testid="event-poll-form">
      {live ? (
        <label className="block tls-type-small"><span className={label}>Art der Live-Abstimmung</span>
          <select value={form.audience} onChange={(ev) => set({ audience: ev.target.value })} disabled={!create} className={`${input} disabled:opacity-40`} data-testid="event-poll-audience">
            {AUDIENCE_KINDS.map((kind) => <option key={kind.key} value={kind.key}>{kind.label}</option>)}
          </select>
          <span className="mt-1 block tls-type-small text-quiet" data-testid="event-poll-audience-hint">Je Person eine Stimme, der Stand läuft live am TV. Sie wartet, bis du sie öffnest. Nennt eine Antwort eine Person und gewinnt sie mit klarer Mehrheit, bekommt diese Person das Abzeichen „Vom Publikum gewählt“.</span>
        </label>
      ) : null}
      <label className="block tls-type-small"><span className={label}>{live ? "Frage (optional)" : "Frage"}</span>
        <input value={form.question} onKeyDown={blockEnter} onChange={(ev) => set({ question: ev.target.value })} maxLength={200} className={input}
          placeholder={live ? (AUDIENCE_KINDS.find((kind) => kind.key === form.audience)?.label || "") : "Garage oder Garten?"} data-testid="event-poll-question" />
      </label>
      <div className="space-y-2">
        <span className={label}>Antworten</span>
        {form.options.map((option, index) => (
          <div key={option.code || `neu-${index}`} className={live ? "space-y-2 border-l border-white/10 pl-3" : ""}>
          <div className="flex items-center gap-2">
            <input value={option.label} onKeyDown={blockEnter} onChange={(ev) => setOption(index, ev.target.value)} maxLength={80} className={input}
              placeholder={`Antwort ${index + 1}`} aria-label={`Antwort ${index + 1}`} data-testid={`event-poll-option-${index}`} />
            {!fixedOptions ? (
              <button type="button" onClick={() => set({ options: form.options.filter((_, i) => i !== index) })} disabled={form.options.length <= 2}
                className="tls-btn tls-btn--quiet min-h-11 min-w-11 inline-flex items-center justify-center rounded-sm disabled:opacity-30" aria-label={`Antwort ${index + 1} entfernen`}>
                <X className="w-3.5 h-3.5" />
              </button>
            ) : null}
          </div>
          {live ? (
            <PersonPicker purpose="event_vote" value={option.person || null} onChange={(person) => setPerson(index, person)} disabled={closed}
              label={`Person zu Antwort ${index + 1} (optional)`} hint={closed ? "Die Abstimmung ist beendet – die Person bleibt." : ""}
              testId={`event-poll-option-${index}-person`} />
          ) : null}
          </div>
        ))}
        {fixedOptions ? (
          <p className="tls-type-small text-quiet" data-testid="event-poll-site-hint">Die Antworten sind die offenen Pläne des Standorts. Abstimmen kann, wer dort dabei ist. Endet die Abstimmung, gilt der Plan mit den meisten Stimmen – außer du legst vorher selbst einen fest.</p>
        ) : (
          <button type="button" onClick={() => set({ options: [...form.options, { code: "", label: "" }] })} disabled={form.options.length >= OPTION_MAX}
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="event-poll-option-add">
            <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Antwort
          </button>
        )}
      </div>
      {live ? (
        <label className="block tls-type-small"><span className={label}>Frist (optional)</span>
          <input type="datetime-local" value={form.closes_at} onKeyDown={blockEnter} onChange={(ev) => set({ closes_at: ev.target.value })} disabled={closed} className={`${input} disabled:opacity-40`} data-testid="event-poll-closes" />
          <span className="mt-1 block tls-type-small text-quiet">Meist ohne Frist: Du öffnest und beendest sie am Abend selbst.</span>
        </label>
      ) : (
      <div className="grid gap-3 md:grid-cols-2">
        <label className="block tls-type-small"><span className={label}>Frist (optional)</span>
          <input type="datetime-local" value={form.closes_at} onKeyDown={blockEnter} onChange={(ev) => set({ closes_at: ev.target.value })} disabled={closed} className={`${input} disabled:opacity-40`} data-testid="event-poll-closes" />
          <span className="mt-1 block tls-type-small text-quiet" data-testid="event-poll-closes-hint">{closed ? "Die Abstimmung ist beendet – eine neue Frist öffnet sie nicht wieder." : "Genau zur Frist ist die Abstimmung zu. Ohne Frist beendest du sie selbst. Verlängern geht, solange sie läuft."}</span>
        </label>
        <div className="tls-type-small">
          <label className="block"><span className={label}>Erinnerung vor der Frist</span>
            <select value={String(form.reminder_hours)} onChange={(ev) => set({ reminder_hours: Number(ev.target.value) })} disabled={closed || !form.closes_at || Boolean(remindedAt)}
              aria-describedby={reminderHintId} className={`${input} disabled:opacity-40`} data-testid="event-poll-reminder">
              {reminderChoices(form.reminder_hours).map((hours) => (
                <option key={hours} value={String(hours)}>{reminderLabel(hours)}{hours === REMINDER_DEFAULT_HOURS ? " (Vorgabe)" : ""}</option>
              ))}
            </select>
          </label>
          <span id={reminderHintId} className="mt-1 block tls-type-small text-quiet" data-testid="event-poll-reminder-hint">{reminderHint(form, remindedAt)}</span>
        </div>
        <label className="block tls-type-small"><span className={label}>Ergebnis zeigen</span>
          <select value={form.results_visibility} onChange={(ev) => set({ results_visibility: ev.target.value })} disabled={closed} className={`${input} disabled:opacity-40`} data-testid="event-poll-results">
            <option value="live">Sofort (Stand läuft mit)</option>
            <option value="after_close">Erst nach der Frist bzw. dem Ende</option>
          </select>
        </label>
        <label className="block tls-type-small"><span className={label}>Wer stimmt ab</span>
          <select value={form.voters || "registered"} onChange={(ev) => set({ voters: ev.target.value })} disabled={closed} className={`${input} disabled:opacity-40`} data-testid="event-poll-voters">
            <option value="registered">Nur die Angemeldeten</option>
            <option value="with_companions">Angemeldete und ihre Begleitpersonen</option>
          </select>
          <span className="mt-1 block tls-type-small text-quiet" data-testid="event-poll-voters-hint">Begleitpersonen stimmen nur mit eigenem Konto ab, das sie mit ihrem persönlichen Link verknüpft haben – je Person eine Stimme.</span>
        </label>
      </div>
      )}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        {!live ? (
        <label className="inline-flex min-h-11 items-center gap-2 tls-type-small">
          <input type="checkbox" checked={form.multiple} disabled={closed} onChange={(ev) => set({ multiple: ev.target.checked })} data-testid="event-poll-multiple" /> Mehrere Antworten erlauben
        </label>
        ) : null}
        {form.multiple && !live ? (
          <label className="inline-flex items-center gap-2 tls-type-small">bis zu
            <input type="number" min={2} max={form.options.length} value={form.max_choices} onKeyDown={blockEnter} onChange={(ev) => set({ max_choices: ev.target.value })} disabled={closed}
              className="w-20 bg-surface-0 border border-white/10 px-2 py-2 rounded-sm tls-type-small" data-testid="event-poll-max" />
          </label>
        ) : null}
        {create && canNotify ? (
          <label className="inline-flex min-h-11 items-center gap-2 tls-type-small">
            <input type="checkbox" checked={form.notify} onChange={(ev) => set({ notify: ev.target.checked })} data-testid="event-poll-notify" /> {live ? "Beim Öffnen Angemeldete informieren" : "Angemeldete informieren"}
          </label>
        ) : null}
      </div>
      {error ? <p className="tls-type-small text-warn" data-testid="event-poll-form-error">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => onSubmit(form)} disabled={busy || Boolean(error)} className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="event-poll-save">
          <Vote className="w-4 h-4" aria-hidden="true" /> {create ? "Abstimmung anlegen" : "Änderungen speichern"}
        </button>
        <button type="button" onClick={onCancel} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center px-4 py-2 rounded-sm tls-type-label">Abbrechen</button>
      </div>
    </div>
  );
}

export function EventPollsPanel({ eventId, plans = [], sites = [], activePlan, onTakeOver, canNotify = true }) {
  const confirm = useConfirm();
  const [polls, setPolls] = useState(null);
  const [failed, setFailed] = useState(false);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState("");
  const load = useCallback(() => {
    api.get(`/admin/events/${eventId}/polls`)
      .then(({ data }) => { setPolls(Array.isArray(data) ? data : []); setFailed(false); })
      .catch(() => setFailed(true));
  }, [eventId]);
  useEffect(() => { load(); }, [load]);

  const save = async (form) => {
    const create = editing === "new" || editing === "live" || editing === "plans" || String(editing || "").startsWith("site:");
    setBusy("save");
    try {
      const { data } = create
        ? await api.post(`/admin/events/${eventId}/polls`, formToPoll(form, { create: true }))
        : await api.patch(`/admin/events/${eventId}/polls/${editing}`, formToPoll(form));
      toast.success(create ? (data?.notice?.notified ? `Abstimmung angelegt, ${data.notice.notified} informiert.` : "Abstimmung angelegt.") : "Abstimmung gespeichert.");
      setEditing(null);
      load();
    } catch (err) {
      toast.error(formatApiError(err?.response?.data?.detail) || "Die Abstimmung wurde nicht gespeichert.");
    } finally {
      setBusy("");
    }
  };
  const close = async (poll) => {
    if (!await confirm({ title: "Abstimmung beenden?", description: `„${poll.question}“ nimmt danach keine Stimmen mehr an. Das Ergebnis ist dann für alle zu sehen.`, confirmLabel: "Beenden", tone: "info" })) return;
    setBusy(poll.id);
    try {
      await api.post(`/admin/events/${eventId}/polls/${poll.id}/close`);
      toast.success("Abstimmung beendet.");
      load();
    } catch (err) {
      toast.error(formatApiError(err?.response?.data?.detail) || "Das hat nicht geklappt.");
    } finally {
      setBusy("");
    }
  };
  const openPoll = async (poll) => {
    setBusy(poll.id);
    try {
      const { data } = await api.post(`/admin/events/${eventId}/polls/${poll.id}/open`);
      toast.success(data?.notice?.notified ? `Abstimmung geöffnet, ${data.notice.notified} informiert.` : "Abstimmung geöffnet – ab jetzt wird abgestimmt.");
      load();
    } catch (err) {
      toast.error(formatApiError(err?.response?.data?.detail) || "Das hat nicht geklappt.");
    } finally {
      setBusy("");
    }
  };
  const remove = async (poll) => {
    if (!await confirm({ title: "Abstimmung löschen?", description: `„${poll.question}“ und ${poll.voters_count === 1 ? "die 1 Stimme" : `alle ${poll.voters_count} Stimmen`} sind danach weg. Das lässt sich nicht rückgängig machen.`, confirmLabel: "Löschen", tone: "danger" })) return;
    setBusy(poll.id);
    try {
      await api.delete(`/admin/events/${eventId}/polls/${poll.id}`);
      toast.success("Abstimmung gelöscht.");
      load();
    } catch (err) {
      toast.error(formatApiError(err?.response?.data?.detail) || "Das hat nicht geklappt.");
    } finally {
      setBusy("");
    }
  };

  const planKeys = new Set((plans || []).map((plan) => plan.key));
  const siteKey = String(editing || "").startsWith("site:") ? editing.slice(5) : null;
  const siteNames = new Map((sites || []).map((site) => [site.key, site.label]));
  const openForPolls = sitesForPolls(sites, polls);
  const creating = editing === "new" || editing === "live" || editing === "plans" || Boolean(siteKey);
  const initial = editing === "plans" ? pollFormFromPlans(plans) : editing === "new" ? emptyPollForm() : editing === "live" ? liveForm()
    : siteKey ? pollFormFromSite((sites || []).find((site) => site.key === siteKey) || { key: siteKey, label: siteKey, plans: [] })
      : polls?.find((poll) => poll.id === editing);
  return (
    <div className="space-y-4" data-testid="event-polls-admin">
      <p className="tls-type-small text-white/60">
        Abstimmen können alle, die angemeldet sind – nicht die Warteliste. Du siehst nur Zahlen, nie wer wie gestimmt hat.
      </p>
      {failed ? <p className="tls-type-small text-warn" data-testid="event-polls-admin-failed">Die Abstimmungen konnten nicht geladen werden.</p> : null}
      {polls?.length === 0 && !editing ? <p className="tls-type-small text-quiet" data-testid="event-polls-admin-empty">Noch keine Abstimmung.</p> : null}
      <ul className="space-y-3">
        {(polls || []).map((poll) => {
          if (editing === poll.id) {
            return <li key={poll.id}><PollForm initial={pollFormFromPoll(poll)} onCancel={() => setEditing(null)} onSubmit={save} busy={busy === "save"} closed={poll.status === "closed"} remindedAt={poll.reminded_at} siteBound={Boolean(poll.location_key)} /></li>;
          }
          const chip = pollChip({ ...poll, rights: [] });
          const winner = poll.result?.winner;
          const takeOver = poll.place_plan_poll && winner && planKeys.has(winner) && winner !== activePlan && onTakeOver;
          return (
            <li key={poll.id} className="border border-white/10 rounded-sm p-4 space-y-3 min-w-0" data-testid={`event-poll-admin-${poll.id}`}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  {poll.audience ? (
                    <div className="tls-type-label text-event inline-flex items-center gap-1.5" data-testid={`event-poll-admin-${poll.id}-live`}>
                      <Tv className="w-3.5 h-3.5" aria-hidden="true" /> Live-Abstimmung · {poll.audience_label}
                    </div>
                  ) : null}
                  {poll.location_key ? (
                    <div className="tls-type-label text-event inline-flex items-center gap-1.5" data-testid={`event-poll-admin-${poll.id}-site`}>
                      <Signpost className="w-3.5 h-3.5" aria-hidden="true" /> Pläne von {siteNames.get(poll.location_key) || poll.location_key}
                    </div>
                  ) : null}
                  <div className="tls-type-card break-words">{poll.question}</div>
                  <div className="tls-type-small text-white/60">{pollDeadlineText(poll)}</div>
                  <div className="tls-type-small text-quiet">{pollRuleText(poll)}</div>
                  {pollReminderText(poll) ? <div className="tls-type-small text-quiet" data-testid={`event-poll-admin-${poll.id}-reminder`}>{pollReminderText(poll)}</div> : null}
                </div>
                <StatusChip kind={chip.kind} label={chip.label} testId={`event-poll-admin-${poll.id}-status`}
                  meta={`${poll.voters_count} von ${poll.eligible_count} abgestimmt`} metaTestId={`event-poll-admin-${poll.id}-turnout`} />
              </div>
              <BallotResult result={poll.result} bars title={poll.status === "closed" ? "Ergebnis" : "Stand (nur für dich)"} testId={`event-poll-admin-${poll.id}-result`} />
              {(poll.cancelled_options || []).length ? (
                <p className="tls-type-small text-white/60 break-words" data-testid={`event-poll-admin-${poll.id}-cancelled`}>
                  Abgesagt und nicht mehr zur Wahl: {poll.cancelled_options.map((option) => option.label).join(", ")}
                </p>
              ) : null}
              <div className="flex flex-wrap gap-2">
                {takeOver ? (
                  <button type="button" onClick={() => onTakeOver(winner, poll.result.winner_label)} className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label" data-testid={`event-poll-admin-${poll.id}-take-over`}>
                    <Signpost className="w-3.5 h-3.5" aria-hidden="true" /> Als Ort übernehmen
                  </button>
                ) : null}
                {poll.status === "waiting" ? (
                  <button type="button" onClick={() => openPoll(poll)} disabled={busy === poll.id} className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label" data-testid={`event-poll-admin-${poll.id}-open`}>
                    <Play className="w-3.5 h-3.5" aria-hidden="true" /> Jetzt öffnen
                  </button>
                ) : null}
                <button type="button" onClick={() => setEditing(poll.id)} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center px-3 py-2 rounded-sm tls-type-label" data-testid={`event-poll-admin-${poll.id}-edit`}>Bearbeiten</button>
                {poll.status === "open" ? (
                  <button type="button" onClick={() => close(poll)} disabled={busy === poll.id} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label" data-testid={`event-poll-admin-${poll.id}-close`}>
                    <Ban className="w-3.5 h-3.5" aria-hidden="true" /> Jetzt beenden
                  </button>
                ) : null}
                <button type="button" onClick={() => remove(poll)} disabled={busy === poll.id} className="tls-btn tls-btn--danger inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label" data-testid={`event-poll-admin-${poll.id}-delete`}>
                  <Trash2 className="w-3.5 h-3.5" aria-hidden="true" /> Löschen
                </button>
              </div>
            </li>
          );
        })}
      </ul>
      {creating ? (
        <PollForm key={editing} initial={initial} onCancel={() => setEditing(null)} onSubmit={save} busy={busy === "save"} create canNotify={canNotify} />
      ) : (
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setEditing("new")} disabled={!polls} className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="event-poll-new">
            <Plus className="w-4 h-4" aria-hidden="true" /> Neue Abstimmung
          </button>
          <button type="button" onClick={() => setEditing("live")} disabled={!polls} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="event-poll-new-live">
            <Tv className="w-4 h-4" aria-hidden="true" /> Live-Abstimmung am Event-Abend
          </button>
          {plans.length >= 2 ? (
            <button type="button" onClick={() => setEditing("plans")} disabled={!polls} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="event-poll-new-plans">
              <Signpost className="w-4 h-4" aria-hidden="true" /> Über die Ort-Pläne abstimmen
            </button>
          ) : null}
          {/* Je Standort mit Plänen (#2636): eine Abstimmung, gebunden an den Standort. */}
          {openForPolls.map((site) => (
            <button key={site.key} type="button" onClick={() => setEditing(`site:${site.key}`)} disabled={!polls} className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid={`event-poll-new-site-${site.key}`}>
              <Signpost className="w-4 h-4" aria-hidden="true" /> Über die Pläne von „{site.label}“ abstimmen
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

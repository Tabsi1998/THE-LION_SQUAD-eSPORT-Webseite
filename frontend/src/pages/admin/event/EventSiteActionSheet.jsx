import { useEffect, useState } from "react";
import { api, formatRequestError } from "@/lib/api";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { CheckField, TextAreaField } from "@/components/tls/FormFields";
import { SITE_ACTIONS, changeSummary } from "@/lib/eventSites";

// Absagen und Festlegen an einem Standort (#2636) als Blatt: erst der Grund (bei Absagen Pflicht), dann die Vorschau -
// was sich an Zeit und Ort ändert, wer eine Nachricht bekommt, und der vorgeschlagene Text, den die Leitung anpassen
// kann. Fällt ein Standort weg oder ändert sich die Zeit, geht die Nachricht immer hinaus (Entscheidung 30.11.2026); sonst
// fragt das Blatt „Angemeldete informieren“. Der Server prüft beim Ausführen, ob der Stand noch der der Vorschau ist.

const REASON_MAX = 300;
const MESSAGE_MAX = 1000;

export function EventSiteActionSheet({ eventId, action, site, plan = null, onClose, onDone }) {
  const meta = SITE_ACTIONS[action] || SITE_ACTIONS.cancel_site;
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState(null);
  const [message, setMessage] = useState("");
  const [notify, setNotify] = useState(false);
  const [problem, setProblem] = useState("");
  const [saving, setSaving] = useState(false);
  const body = { action, location_key: site.key, ...(plan ? { plan_key: plan.key } : {}) };
  const what = plan ? `${site.label}: ${plan.label}${plan.name ? ` (${plan.name})` : ""}` : site.label;

  const loadPreview = async (withReason) => {
    setSaving(true);
    setProblem("");
    try {
      const { data } = await api.post(`/admin/events/${eventId}/sites/action`, { ...body, reason: withReason || null, dry_run: true });
      setPreview(data);
      setMessage(data.message || "");
      setNotify(Boolean(data.must_notify));
    } catch (err) {
      setProblem(formatRequestError(err, "Die Vorschau konnte nicht geladen werden."));
    }
    setSaving(false);
  };

  useEffect(() => {
    if (!meta.needsReason) loadPreview("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submit = async (formEvent) => {
    formEvent.preventDefault();
    if (!preview) {
      if (meta.needsReason && reason.trim().length < 3) {
        setProblem("Bitte einen Grund angeben (mindestens 3 Zeichen) – er steht in der Nachricht und auf der Event-Seite.");
        return;
      }
      await loadPreview(reason.trim());
      return;
    }
    if (preview.minimum_problem) {
      setProblem(preview.minimum_problem);
      return;
    }
    const sending = preview.must_notify || notify;
    if (sending && !message.trim()) {
      setProblem("Der Text an die Angemeldeten ist leer.");
      return;
    }
    setSaving(true);
    setProblem("");
    try {
      const { data } = await api.post(`/admin/events/${eventId}/sites/action`, {
        ...body, reason: reason.trim() || null, message: sending ? message.trim() : null, notify: sending, expected_round: preview.round,
      });
      onDone(data);
    } catch (err) {
      setProblem(formatRequestError(err, "Das hat nicht geklappt."));
      setSaving(false);
    }
  };

  const recipients = preview?.recipients || 0;
  const people = recipients === 1 ? "die 1 angemeldete Person" : `die ${recipients} Angemeldeten`;
  return (
    <AdminSheet title={`${meta.title}: ${what}`} eyebrow="Standorte" accent={meta.tone === "danger" ? "var(--tls-warn)" : "var(--tls-cyan)"}
      onClose={onClose} onSubmit={submit} saving={saving} savingLabel={preview ? "Wird ausgeführt …" : "Lade Vorschau …"}
      submitLabel={preview ? (preview.must_notify || notify ? `${meta.confirm} und informieren` : meta.confirm) : "Weiter: Nachricht ansehen"}
      submitTestId="event-site-action-confirm" testId="event-site-action-sheet" noValidate submitDisabled={Boolean(preview?.minimum_problem)}>
      {meta.needsReason ? (
        <>
          <TextAreaField label="Grund" required rows={2} value={reason} disabled={Boolean(preview)}
            onChange={(value) => { setReason(value.slice(0, REASON_MAX)); setProblem(""); }}
            placeholder={action === "cancel_plan" ? "z. B. zu wenig Schnee, Lift außer Betrieb" : "z. B. Sturmwarnung"}
            hint="Steht auf der Event-Seite beim Standort und in der Nachricht." testId="event-site-action-reason" />
          {/* Den Grund nach der Vorschau noch ändern (Review #2636): zurück zum Bearbeiten, die Vorschau kommt neu. */}
          {preview ? (
            <button type="button" onClick={() => { setPreview(null); setMessage(""); setProblem(""); }}
              className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center px-3 py-2 rounded-sm tls-type-label" data-testid="event-site-action-edit-reason">
              Grund ändern
            </button>
          ) : null}
        </>
      ) : null}
      {preview ? (
        <div className="space-y-3" data-testid="event-site-action-preview">
          {changeSummary(preview) ? <p className="tls-type-body text-white/85 wrap-break-word" data-testid="event-site-action-changes">{changeSummary(preview)}</p> : null}
          {preview.only_here ? (
            <p className="tls-type-small text-warn wrap-break-word" data-testid="event-site-action-only-here">
              {preview.only_here === 1 ? "1 Person kommt" : `${preview.only_here} Personen kommen`} nur zu diesem Standort. Sie bekommen dazu den Satz „Der Teil, zu dem du kommen wolltest, fällt aus. Kommst du trotzdem …? Sonst melde dich bitte ab.“ – ihre Auswahl bleibt, wie sie ist.
            </p>
          ) : null}
          {preview.hint ? <p className="tls-type-small text-warn wrap-break-word" data-testid="event-site-action-hint">{preview.hint}</p> : null}
          {preview.minimum_problem ? <p className="tls-type-small text-live wrap-break-word" role="alert" data-testid="event-site-action-minimum">{preview.minimum_problem}</p> : null}
          {preview.can_notify ? (
            preview.must_notify ? (
              <p className="tls-type-small text-white/70" data-testid="event-site-action-must">
                {preview.dropped ? "Ein Standort fällt weg" : preview.reopened ? "Ein Standort kommt dazu" : "Die Zeit ändert sich"} – darum bekommen {people} (samt Warteliste) diese Nachricht. Du kannst den Text anpassen.
              </p>
            ) : (
              <CheckField label={`Angemeldete informieren (${people})`} checked={notify} onChange={setNotify} testId="event-site-action-notify" />
            )
          ) : (
            <p className="tls-type-small text-quiet" data-testid="event-site-action-nobody">Niemand ist angemeldet oder das Event ist noch ein Entwurf – es geht keine Nachricht hinaus.</p>
          )}
          {preview.can_notify && (preview.must_notify || notify) ? (
            <TextAreaField label="Nachricht an die Angemeldeten" rows={4} value={message} onChange={(value) => { setMessage(value.slice(0, MESSAGE_MAX)); setProblem(""); }}
              hint="Geht als Benachrichtigung und Mail „Nachricht zum Event“." testId="event-site-action-message" />
          ) : null}
        </div>
      ) : null}
      {problem ? <p className="tls-type-small text-warn wrap-break-word" role="alert" data-testid="event-site-action-problem">{problem}</p> : null}
    </AdminSheet>
  );
}

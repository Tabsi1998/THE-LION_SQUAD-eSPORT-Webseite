// „Absage zurücknehmen“ für eine einzeln abgesagte Staffel (#2766) - nach dem Muster der Season (`SeasonRestoreSheet`, #2745). Vorher fragt
// das Blatt den Server, was zurückkommt (`…/staffeln/<id>/restore-plan`): der Stand von vorher, wer die Nachricht „Staffel findet doch
// statt“ bekommt, und Hinweise (Stand nicht festgehalten, herausgenommen, alte Termine). Zurückgenommen wird nur mit Grund (mindestens
// fünf Zeichen) - er steht in der Nachricht an alle. Brach ein Zurücknehmen ab, holt dasselbe Blatt den Rest nach.
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { TextAreaField } from "@/components/tls/FormFields";
import { staffelRestoreConsequences } from "@/lib/seasonCancel";

export const MIN_REASON = 5;

export function StaffelRestoreSheet({ tournament, name, onClose, onDone }) {
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const base = `/admin/leagues/staffeln/${tournament.id}`;

  useEffect(() => {
    let alive = true;
    api.get(`${base}/restore-plan`)
      .then(({ data }) => { if (alive) setPlan(data); })
      .catch((err) => { if (alive) setError(formatApiError(err.response?.data?.detail)); });
    return () => { alive = false; };
  }, [base]);

  const reasonOk = reason.trim().length >= MIN_REASON;
  const submit = async (event) => {
    event.preventDefault();
    if (!reasonOk || !plan?.can_restore) return;
    setSaving(true);
    try {
      const { data } = await api.post(`${base}/restore`, { reason: reason.trim() });
      toast.success(data.message || (data.already ? `${name}: Zurücknehmen fortgesetzt.` : `${name} findet doch statt.`));
      onDone?.(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
      setSaving(false);
      // 409: inzwischen hat sich etwas geändert (zurückgenommen, Season abgesagt, jemand dazu) - den Plan neu holen.
      if (err.response?.status === 409) {
        try {
          const { data } = await api.get(`${base}/restore-plan`);
          setPlan(data);
        } catch (reloadErr) {
          setError(formatApiError(reloadErr.response?.data?.detail));
        }
      }
    }
  };

  const blocked = plan && !plan.can_restore;
  const lines = plan?.can_restore ? staffelRestoreConsequences(plan) : [];
  const resume = Boolean(plan?.resume);
  const action = resume ? "Zurücknehmen fortsetzen" : "Absage zurücknehmen";
  return (
    <AdminSheet title={resume ? `${name}: Zurücknehmen fortsetzen` : `Absage von ${name} zurücknehmen`} eyebrow={action} onClose={onClose}
      onSubmit={plan?.can_restore ? submit : undefined} saving={saving} savingLabel="Nehme zurück …" submitLabel={action}
      submitDisabled={!reasonOk} submitTestId="staffel-restore-confirm" testId="staffel-restore-sheet" noValidate>
      {error ? <p className="tls-type-small text-warn" role="alert">{error}</p> : null}
      {!plan && !error ? <p className="tls-type-small text-white/60" role="status">Prüfe, was zurückkommt …</p> : null}

      {blocked ? (
        <div className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3" data-testid="staffel-restore-blocked">
          <h3 className="tls-type-label text-warn">{plan.restored ? "Schon zurückgenommen" : "Zurücknehmen geht nicht"}</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 tls-type-small text-white/80">
            {(plan.problems || []).map((text) => <li key={text} className="wrap-break-word">{text}</li>)}
          </ul>
        </div>
      ) : null}

      {plan?.can_restore ? (
        <div className="space-y-4" data-testid="staffel-restore-plan">
          <p className="tls-type-body text-white/85">
            {resume ? "Die Staffel steht schon wieder – jetzt bekommen alle Bescheid:" : "Die Staffel kommt auf ihren Stand von vor der Absage – in einem Schritt:"}
          </p>
          <ul className="space-y-2 rounded-sm border border-white/10 bg-[#0A0A0A] px-4 py-3 tls-type-small text-white/80">
            {lines.map((line) => (
              <li key={line.key} className="wrap-break-word" data-testid={`staffel-restore-${line.key}`}>{line.text}</li>
            ))}
          </ul>
          {plan.hints?.length ? (
            <div className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3" data-testid="staffel-restore-hints">
              <h3 className="tls-type-label text-warn">Bitte beachten</h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 tls-type-small text-white/80">
                {plan.hints.map((text) => <li key={text} className="wrap-break-word">{text}</li>)}
              </ul>
            </div>
          ) : null}
          <TextAreaField label="Grund" required rows={2} value={reason} onChange={(value) => setReason(value.slice(0, 500))}
            placeholder="z. B. zwei Teams sind nachgekommen" hint={`Steht in der Nachricht an alle, mindestens ${MIN_REASON} Zeichen.`}
            testId="staffel-restore-reason" />
        </div>
      ) : null}
    </AdminSheet>
  );
}

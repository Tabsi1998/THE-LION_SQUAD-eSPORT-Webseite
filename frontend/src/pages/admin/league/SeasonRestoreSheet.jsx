// „Absage zurücknehmen“ (#2745, Entscheidung Nr. 310) - das Gegenstück zu „Season absagen“, als Blatt in der Seite. Vorher fragt das Blatt
// den Server, was zurückkommt (`…/restore-plan`): Season, Staffeln mit ihrem Stand von vorher, Anmeldungen, wer die Nachricht „Season
// findet doch statt“ bekommt, und Hinweise (Vorgänger übernommen, Stand nicht festgehalten). Zurückgenommen wird nur mit Grund (mindestens
// fünf Zeichen) - er steht in der Nachricht an alle.
import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { TextAreaField } from "@/components/tls/FormFields";
import { StatusChip } from "@/components/tls/StatusChip";
import { restoreConsequences } from "@/lib/seasonCancel";
import { toast } from "sonner";

export const MIN_REASON = 5;

export function SeasonRestoreSheet({ season, onClose, onDone }) {
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const base = `/admin/leagues/seasons/${season.id}`;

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
      toast.success(data.already ? `Die Absage von ${season.name} war schon zurückgenommen.` : `${season.name} findet doch statt.`);
      onDone?.(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
      setSaving(false);
      // 409: inzwischen hat sich etwas geändert (zurückgenommen, Staffel dazu) - den Plan neu holen, damit der Stand dasteht.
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
  const lines = plan?.can_restore ? restoreConsequences(plan) : [];
  // Brach ein Zurücknehmen ab (Review #2745), holt dasselbe Blatt den Rest nach - „Zurücknehmen fortsetzen“.
  const resume = Boolean(plan?.resume);
  const action = resume ? "Zurücknehmen fortsetzen" : "Absage zurücknehmen";
  return (
    <AdminSheet title={resume ? `${season.name}: Zurücknehmen fortsetzen` : `Absage von ${season.name} zurücknehmen`} eyebrow={action} onClose={onClose}
      onSubmit={plan?.can_restore ? submit : undefined} saving={saving} savingLabel="Nehme zurück …" submitLabel={action}
      submitDisabled={!reasonOk} submitTestId="season-restore-confirm" testId="season-restore-sheet" noValidate>
      {error ? <p className="tls-type-small text-warn" role="alert">{error}</p> : null}
      {!plan && !error ? <p className="tls-type-small text-white/60" role="status">Prüfe, was zurückkommt …</p> : null}

      {blocked ? (
        <div className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3" data-testid="season-restore-blocked">
          <h3 className="tls-type-label text-warn">{plan.restored ? "Schon zurückgenommen" : "Zurücknehmen geht nicht"}</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 tls-type-small text-white/80">
            {plan.problems.map((text) => <li key={text} className="wrap-break-word">{text}</li>)}
          </ul>
        </div>
      ) : null}

      {plan?.can_restore ? (
        <div className="space-y-4" data-testid="season-restore-plan">
          <p className="tls-type-body text-white/85">
            {resume ? "Der Rest kommt auf den Stand von vor der Absage – in einem Schritt:" : "Alles kommt auf den Stand von vor der Absage – in einem Schritt:"}
          </p>
          <ul className="space-y-2 rounded-sm border border-white/10 bg-[#0A0A0A] px-4 py-3 tls-type-small text-white/80">
            {lines.map((line) => (
              <li key={line.key} className="wrap-break-word" data-testid={`season-restore-${line.key}`}>{line.text}</li>
            ))}
          </ul>
          {plan.staffeln.length ? (
            <ul className="space-y-1.5" aria-label="Staffeln und ihr Stand danach" data-testid="season-restore-staffel-list">
              {plan.staffeln.map((row) => (
                <li key={row.id} className="flex flex-wrap items-center gap-2 tls-type-small text-white/80" data-testid={`season-restore-staffel-${row.id}`}>
                  <span className="min-w-0 wrap-break-word font-semibold text-white">{row.name}</span>
                  <span aria-hidden="true" className="text-quiet">→</span>
                  <StatusChip status={row.status} />
                  {row.guessed ? <span className="text-warn">Stand nicht festgehalten</span> : null}
                </li>
              ))}
            </ul>
          ) : null}
          {plan.hints?.length ? (
            <div className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3" data-testid="season-restore-hints">
              <h3 className="tls-type-label text-warn">Bitte beachten</h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 tls-type-small text-white/80">
                {plan.hints.map((text) => <li key={text} className="wrap-break-word">{text}</li>)}
              </ul>
            </div>
          ) : null}
          <p className="tls-type-small text-white/65" data-testid="season-restore-next">
            Danach setzt du neue Termine. Die Teams können ihre Anmeldung wie gewohnt zurückziehen.
          </p>
          <TextAreaField label="Grund" required rows={2} value={reason} onChange={(value) => setReason(value.slice(0, 500))}
            placeholder="z. B. neuer Anlauf mit späterem Start" hint={`Steht in der Nachricht an alle, mindestens ${MIN_REASON} Zeichen.`}
            testId="season-restore-reason" />
        </div>
      ) : null}
    </AdminSheet>
  );
}

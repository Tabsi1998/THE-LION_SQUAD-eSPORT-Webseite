import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { formatWhen } from "@/lib/datetime";
import { euro, tallyError } from "@/lib/eventTally";

// Abrechnen nach dem Abschließen (#3328) - nur für die Kasse. Der Server sagt je Person, was passiert: Offenes ab der Grenze
// wird eine Rechnung, Offenes darunter und Guthaben gehen auf die nächste Liste. Eine Bestätigung löst alles zusammen aus.
// Wer kein Website-Konto hat, steht als eigene Gruppe da und zahlt vor Ort.

const GROUPS = [
  { action: "onsite", title: "Vor Ort abrechnen", hint: "Bitte oben unter „Kasse“ kassieren oder auszahlen – ohne Website-Konto gibt es weder Rechnung noch Übertrag." },
  { action: "invoice", title: "Bekommt eine Rechnung", hint: "Mit den Getränken, als PDF und mit QR-Code zum Überweisen. Die Person wird per E-Mail verständigt." },
  { action: "carry_debt", title: "Offen auf die nächste Liste", hint: "" },
  { action: "carry_credit", title: "Guthaben auf die nächste Liste", hint: "Auszahlen geht trotzdem jederzeit oben unter „Kasse“." },
];

const count = (number, one, many) => `${number} ${number === 1 ? one : many}`;

export function TallySettle({ base, refresh, onSettled }) {
  const confirm = useConfirm();
  const [plan, setPlan] = useState(null);
  const [failed, setFailed] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`${base}/settlement`);
      setPlan(data);
      setFailed("");
    } catch (err) {
      setFailed(tallyError(err, "Die Abrechnung konnte nicht geladen werden."));
    }
  }, [base]);
  useEffect(() => { load(); }, [load, refresh]);

  if (failed) return <p className="tls-type-small text-warn" data-testid="tally-settle-failed">{failed}</p>;
  if (!plan) return null;
  const rows = plan.rows || [];
  const of = (action) => rows.filter((row) => row.action === action);
  const sum = (list) => list.reduce((total, row) => total + row.cents, 0);

  const settle = async () => {
    const invoices = of("invoice");
    const debts = of("carry_debt");
    const credits = of("carry_credit");
    const parts = [
      invoices.length ? `${count(invoices.length, "Rechnung", "Rechnungen")} über ${invoices.length > 1 ? "zusammen " : ""}${euro(sum(invoices))}.` : "",
      debts.length ? `${euro(sum(debts))} Offenes kommen auf die nächste Liste.` : "",
      credits.length ? `${euro(sum(credits))} Guthaben kommen auf die nächste Liste.` : "",
      plan.notices ? `${count(plan.notices, "Person bekommt", "Personen bekommen")} die Aufstellung ihrer Getränke per E-Mail.` : "",
    ].filter(Boolean);
    const ok = await confirm({ title: "Jetzt abrechnen?", description: `${parts.join(" ")}${invoices.length ? " Die Rechnungen gehen gleich hinaus; zurücknehmen geht danach nur mit einer Gutschrift in Dolibarr." : ""}`, confirmLabel: "Abrechnen", cancelLabel: "Zurück", tone: "info" });
    if (!ok) return;
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/settlement`, { token: plan.token });
      setPlan(data);
      toast.success("Abgerechnet.");
      onSettled?.();
    } catch (err) {
      toast.error(tallyError(err, "Das hat nicht geklappt."));
      await load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="space-y-3" data-testid="tally-settle">
      <h4 className="tls-type-card">Abrechnen</h4>
      {!rows.length && plan.can_settle ? (
        <p className="tls-type-small text-white/85" data-testid="tally-settle-notices">Alle sind ausgeglichen. Beim Abrechnen geht noch die Aufstellung der Getränke hinaus ({count(plan.notices, "Person", "Personen")}).</p>
      ) : !rows.length ? (
        <p className="tls-type-small text-white/60" data-testid="tally-settle-done">
          {plan.settled_at ? `Abgerechnet ${formatWhen(plan.settled_at)} – alle sind ausgeglichen.` : "Alle sind ausgeglichen – es gibt nichts abzurechnen."}
        </p>
      ) : !plan.closed ? null : GROUPS.map(({ action, title, hint }) => {
        const list = of(action);
        if (!list.length) return null;
        return (
          <div key={action} className="space-y-1" data-testid={`tally-settle-${action}`}>
            <h5 className="tls-type-label text-white/45">{title} · <span className="tabular-nums">{euro(sum(list))}</span></h5>
            <ul className="divide-y divide-white/10 border border-white/10 rounded-sm">
              {list.map((row) => (
                <li key={row.key} className="flex items-start justify-between gap-3 px-3 py-2 tls-type-small">
                  <span className="min-w-0">
                    <span className="block text-white/85 break-words">{row.name}{row.tag ? ` (${row.tag})` : ""}</span>
                    {row.note ? <span className="block text-warn break-words">{row.note}</span> : null}
                    {row.lines?.length ? <span className="block text-quiet break-words">{row.lines.map((line) => `${line.quantity} × ${line.label}`).join(", ")}</span> : null}
                  </span>
                  <span className="tabular-nums shrink-0">{action === "onsite" ? `${row.credit ? "Guthaben" : "offen"} ` : ""}{euro(row.cents)}</span>
                </li>
              ))}
            </ul>
            {hint ? <p className="tls-type-small text-quiet">{hint}</p> : null}
          </div>
        );
      })}
      {rows.length && !plan.closed ? <p className="tls-type-small text-quiet" data-testid="tally-settle-early">Nach dem Abschließen: Offenes ab {euro(plan.invoice_from_cents)} wird eine Rechnung, weniger und Guthaben gehen auf die nächste Liste.</p> : null}
      {plan.invoice_hint && plan.closed ? <p className="tls-type-small text-warn break-words" data-testid="tally-settle-hint">{plan.invoice_hint}</p> : null}
      {plan.reason_text && plan.closed ? <p className="tls-type-small text-warn break-words" data-testid="tally-settle-reason">{plan.reason_text}</p> : null}
      {rows.length && plan.closed && plan.notices ? <p className="tls-type-small text-quiet" data-testid="tally-settle-notices">{count(plan.notices, "Person bekommt", "Personen bekommen")} dazu die Aufstellung ihrer Getränke per E-Mail.</p> : null}
      {plan.can_settle ? (
        <button type="button" onClick={settle} disabled={busy} className="tls-btn tls-btn--primary min-h-11 px-4 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-settle-go">Abrechnen</button>
      ) : null}
    </section>
  );
}

export default TallySettle;

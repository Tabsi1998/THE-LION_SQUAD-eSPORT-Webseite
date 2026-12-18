import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { formatWhen } from "@/lib/datetime";
import { euro, tallyError } from "@/lib/eventTally";

// Barverkauf in Dolibarr (#2633) - nur für die Kasse: ein Beleg je Event, ohne Namen, über das Abgehakte.
// ``refresh``: ändert sich, wenn sich an Summen oder Abschluss etwas getan hat - dann neu lesen.
export function TallySale({ base, refresh }) {
  const confirm = useConfirm();
  const [sale, setSale] = useState(null);
  const [failed, setFailed] = useState("");
  const [account, setAccount] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`${base}/sale`);
      setSale(data);
      setFailed("");
    } catch (err) {
      setFailed(tallyError(err, "Der Barverkauf konnte nicht geladen werden."));
    }
  }, [base]);
  useEffect(() => { load(); }, [load, refresh]);

  if (failed) return <p className="tls-type-small text-warn" data-testid="tally-sale-failed">{failed}</p>;
  if (!sale) return null;
  const booked = sale.sale?.state === "booked";
  const accounts = sale.accounts || [];
  const accountId = Number(account || accounts[0]?.id || 0);

  const book = async () => {
    const open = sale.open_cents > 0 ? ` ${euro(sale.open_cents)} sind noch offen und kommen nicht auf den Beleg.` : "";
    const ok = await confirm({ title: "Barverkauf buchen?", description: `${euro(sale.amount_cents)} werden in Dolibarr als bar bezahlte Rechnung ohne Namen gebucht. Je Event geht das nur einmal.${open}`, confirmLabel: "Buchen", cancelLabel: "Zurück" });
    if (!ok) return;
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/sale`, { account_id: accountId, amount_cents: sale.amount_cents });
      setSale(data);
      toast.success("Barverkauf gebucht.");
    } catch (err) {
      toast.error(tallyError(err, "Das hat nicht geklappt."));
      await load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="space-y-3" data-testid="tally-sale">
      <h4 className="tls-type-card">Barverkauf in Dolibarr</h4>
      {booked ? (
        <>
          <p className="tls-type-small text-white/85 wrap-break-word" data-testid="tally-sale-booked">
            Gebucht: {sale.sale.invoice_ref} · <span className="tabular-nums">{euro(sale.sale.total_cents ?? sale.sale.amount_cents)}</span> · {formatWhen(sale.sale.booked_at)}
          </p>
          {sale.sale.difference_cents ? (
            <p className="tls-type-small text-warn" data-testid="tally-sale-difference">
              Seit der Buchung hat sich das Abgehakte um {sale.sale.difference_cents > 0 ? "+" : "−"}{euro(Math.abs(sale.sale.difference_cents))} geändert – bitte in Dolibarr nachtragen.
            </p>
          ) : null}
        </>
      ) : (
        <>
          {sale.lines?.length ? (
            <ul className="tls-type-small text-white/85" data-testid="tally-sale-lines">
              {sale.lines.map((line) => (
                <li key={`${line.drink_id}-${line.price_cents}`} className="wrap-break-word">
                  {line.qty} × {line.name} · <span className="tabular-nums">{euro(line.qty * line.price_cents)}</span>
                </li>
              ))}
            </ul>
          ) : null}
          <p className="tls-type-small text-white/85">
            Zu buchen <span className="tls-type-num">{euro(sale.amount_cents)}</span>
            {sale.open_cents > 0 ? ` · offen (nicht dabei) ${euro(sale.open_cents)}` : ""}
          </p>
          {sale.pending_ref ? (
            <p className="tls-type-small text-warn wrap-break-word" data-testid="tally-sale-pending">
              Der Beleg liegt schon in Dolibarr und wird mit diesem Betrag fertig gebucht.
              {sale.later_cents ? ` Seither ${sale.later_cents > 0 ? "+" : "−"}${euro(Math.abs(sale.later_cents))} – das bitte in Dolibarr nachtragen.` : ""}
            </p>
          ) : null}
          {sale.sale?.error ? <p className="tls-type-small text-warn wrap-break-word" data-testid="tally-sale-error">{sale.sale.error}</p> : null}
          {sale.reason_text ? <p className="tls-type-small text-quiet" data-testid="tally-sale-reason">{sale.reason_text}</p> : null}
          {sale.can_book ? (
            <div className="flex flex-wrap items-end gap-2">
              <label className="min-w-0 grow sm:grow-0">
                <span className="block tls-type-label text-white/45 mb-1">Kassakonto</span>
                <select value={accountId} onChange={(ev) => setAccount(ev.target.value)} className="w-full bg-surface-0 border border-white/10 focus:border-event px-3 py-2 rounded-sm tls-type-small min-h-11" data-testid="tally-sale-account">
                  {accounts.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
                </select>
              </label>
              <button type="button" onClick={book} disabled={busy || !accountId} className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-sale-book">
                {sale.sale ? "Noch einmal buchen" : "In Dolibarr buchen"}
              </button>
            </div>
          ) : null}
        </>
      )}
      {(sale.hints || []).map((hint) => <p key={hint} className="tls-type-small text-quiet">{hint}</p>)}
    </section>
  );
}

export default TallySale;

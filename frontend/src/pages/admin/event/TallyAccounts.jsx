import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { amountCents, euro, tallyError } from "@/lib/eventTally";

// Getränkekonten (#3328) - nur für die Kasse: wer Guthaben hat oder noch etwas offen, zwischen zwei Strichlisten. Der Link führt
// zur Liste, auf der zuletzt abgerechnet wurde: dort unter „Kasse“ auszahlen oder kassieren. Dazu die Grenze für Rechnungen.

const plain = (cents) => euro(cents).replace(" €", "");

export function TallyAccounts() {
  const [data, setData] = useState(null);
  const [limit, setLimit] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState("");
  const show = (raw) => {
    const value = { credit_cents: 0, open_cents: 0, invoice_from_cents: 500, ...raw, rows: Array.isArray(raw?.rows) ? raw.rows : [] };
    setData(value);
    setLimit(plain(value.invoice_from_cents));
  };
  useEffect(() => {
    api.get("/admin/tallies/accounts").then(({ data: value }) => show(value))
      .catch((err) => setFailed(tallyError(err, "Die Getränkekonten konnten nicht geladen werden.")));
  }, []);
  if (failed) return <p className="tls-type-small text-warn" data-testid="tally-accounts-failed">{failed}</p>;
  if (!data) return null;
  const cents = amountCents(limit);
  const valid = cents !== null && cents <= 10000;
  const save = async () => {
    setBusy(true);
    try {
      const { data: value } = await api.put("/admin/tallies/accounts", { invoice_from_cents: cents });
      show(value);
      toast.success(`Ab ${euro(value.invoice_from_cents)} gibt es eine Rechnung.`);
    } catch (err) {
      toast.error(tallyError(err, "Speichern hat nicht geklappt."));
    }
    setBusy(false);
  };
  return (
    <section className="space-y-3" data-testid="tally-accounts">
      <h2 className="tls-type-card">Getränkekonten</h2>
      <p className="tls-type-small text-white/85">
        Guthaben <span className="tls-type-num">{euro(data.credit_cents)}</span> · offen <span className="tls-type-num">{euro(data.open_cents)}</span>
        {data.credit_cents > 0 ? " – das Guthaben liegt in der Kassa, gehört aber den Gästen." : ""}
      </p>
      {data.rows.length ? (
        <ul className="divide-y divide-white/10 border border-white/10 rounded-sm">
          {data.rows.map((row) => {
            const line = (
              <>
                <span className="min-w-0 break-words text-white/85">{row.name}</span>
                <span className="shrink-0 tabular-nums">{row.cents > 0 ? "Guthaben" : "offen"} {euro(Math.abs(row.cents))}</span>
              </>
            );
            const box = "flex items-center justify-between gap-3 px-4 py-2 min-h-11 tls-type-small";
            return (
              <li key={row.key} data-testid={`tally-account-${row.key}`}>
                {row.event_id ? <Link to={`/admin/strichlisten/${encodeURIComponent(row.event_id)}`} className={`${box} hover:bg-white/5`}>{line}</Link> : <span className={box}>{line}</span>}
              </li>
            );
          })}
        </ul>
      ) : <p className="tls-type-small text-white/60" data-testid="tally-accounts-empty">Niemand hat gerade Guthaben oder etwas offen.</p>}
      <div className="flex flex-wrap items-end gap-2">
        <label className="block w-40"><span className="block tls-type-label text-white/45 mb-1">Rechnung ab (€)</span>
          <input value={limit} onChange={(ev) => setLimit(ev.target.value)} inputMode="decimal" autoComplete="off" data-testid="tally-accounts-limit"
            className="w-full bg-surface-0 border border-white/10 focus:border-event px-3 py-2 rounded-sm tls-type-small min-h-11 tabular-nums" />
        </label>
        <button type="button" onClick={save} disabled={busy || !valid || cents === data.invoice_from_cents} data-testid="tally-accounts-save"
          className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label disabled:opacity-40">Speichern</button>
      </div>
      <p className="tls-type-small text-quiet">{valid ? "Ist beim Abrechnen weniger offen, kommt der Betrag auf die nächste Strichliste." : "Betrag wie 5 oder 7,50 eingeben, höchstens 100 €."}</p>
    </section>
  );
}

export default TallyAccounts;

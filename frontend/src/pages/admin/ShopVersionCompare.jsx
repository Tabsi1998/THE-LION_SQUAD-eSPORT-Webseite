import { useEffect, useState } from "react";
import { GitCompare } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";

// Version vergleichen (#1707): eine frühere Fassung des Aufbaus gegen die aktuelle - was sich an Flächen, Ebenen und
// Motiven, Angebot, Preisen und Stand geändert hat. Der Server legt die Fassung vor jeder Änderung ab und rechnet den
// Vergleich; Bestellungen hängen nicht daran (sie frieren ihre Druckdateien selbst ein).

const BASE = "/admin/shop/products";
const SELECT = "mt-1 w-full sm:w-auto min-h-10 bg-black/40 border border-white/15 rounded-sm px-2 tls-type-small focus:border-brand outline-hidden disabled:opacity-50";

function versionLabel(row) {
  return `Fassung ${row.version} · bis ${formatWhen(row.replaced_at, { relative: false })} · ${row.cause_label}`;
}

export default function ShopVersionCompare({ productId, version }) {
  const [open, setOpen] = useState(false);
  const [against, setAgainst] = useState(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    setLoading(true);
    api.get(`${BASE}/${productId}/versions`, { params: against ? { against } : {} })
      .then(({ data: next }) => { if (live) { setData(next); setError(""); } })
      .catch((failure) => { if (live) setError(formatRequestError(failure, "Die früheren Fassungen lassen sich gerade nicht laden.")); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [open, productId, version, against]);

  const groups = data ? Object.entries(data.groups || {}).map(([key, label]) => ({ key, label, items: data.changes.filter((item) => item.group === key) })).filter((group) => group.items.length) : [];
  return (
    <section className="border border-white/10 bg-surface-1 rounded-sm p-4 space-y-3" data-testid="shop-versions">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="tls-type-label text-white/70 inline-flex items-center gap-2"><GitCompare className="w-3.5 h-3.5 text-white/50" aria-hidden="true" /> Version vergleichen</h2>
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="tls-btn tls-btn--secondary min-h-9 px-3 tls-type-label rounded-sm" data-testid="shop-versions-toggle">
          {open ? "Schließen" : "Frühere Fassung ansehen"}
        </button>
      </div>
      {open && (
        <div className="space-y-3" aria-busy={loading} data-testid="shop-versions-body">
          {error && <p className="tls-type-small text-warn" role="alert" data-testid="shop-versions-error">{error}</p>}
          {!data && !error && <p className="tls-type-small text-white/45" role="status">Lade frühere Fassungen …</p>}
          {data && !data.versions.length && (
            <p className="tls-type-small text-white/55" data-testid="shop-versions-none">Noch keine frühere Fassung - der Vergleich gibt es ab der nächsten Änderung am Aufbau.</p>
          )}
          {data && data.versions.length > 0 && (
            <>
              <label className="block tls-type-small"><span className="text-white/70">Frühere Fassung</span>
                <select value={data.against || ""} onChange={(event) => setAgainst(event.target.value)} className={SELECT} data-testid="shop-versions-select">
                  {data.versions.map((row) => <option key={row.id} value={row.id}>{versionLabel(row)}</option>)}
                </select>
              </label>
              <p className="tls-type-small text-white/55" data-testid="shop-versions-summary">
                Gegen die aktuelle Fassung {data.current.version}{data.current.updated_at ? ` (${formatWhen(data.current.updated_at, { relative: false })})` : ""}:
                {" "}{data.changes.length ? `${data.changes.length} ${data.changes.length === 1 ? "Änderung" : "Änderungen"}` : "keine Änderung an Flächen, Motiven, Angebot oder Preisen"}.
              </p>
              {groups.map((group) => (
                <div key={group.key} className="space-y-1" data-testid={`shop-versions-group-${group.key}`}>
                  <h3 className="tls-type-small font-bold text-white/80">{group.label}</h3>
                  <ul className="space-y-0.5 tls-type-small text-white/70 list-disc pl-5">
                    {group.items.map((item, index) => <li key={`${group.key}-${index}`} className="tls-wrap">{item.text}</li>)}
                  </ul>
                </div>
              ))}
              <p className="tls-type-small text-white/45">Bestellungen behalten immer die Druckdateien ihrer Fassung - ein Vergleich ändert nichts.</p>
            </>
          )}
        </div>
      )}
    </section>
  );
}

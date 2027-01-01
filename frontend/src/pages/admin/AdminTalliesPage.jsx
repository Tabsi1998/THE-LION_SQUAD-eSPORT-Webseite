import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Beer } from "lucide-react";
import { api } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { StatusChip } from "@/components/tls/StatusChip";
import { formatWhen } from "@/lib/datetime";
import { euro, listChip, tallyError } from "@/lib/eventTally";
import { EventTallyPanel } from "@/pages/admin/event/EventTallyPanel";
import { TallyAccounts } from "@/pages/admin/event/TallyAccounts";
import { TallyCompare, TallyStats } from "@/pages/admin/event/TallyStats";
import { useAuth } from "@/context/AuthContext";
import { canUseArea } from "@/lib/permissions";

// Strichlisten für die Kasse (#2616): der Kassier hat oft nur den Bereich Finanzen und kommt nicht in die Event-Maske.
// Hier stehen alle Events mit Getränke-Strichliste mit ihren Summen; je Event dieselbe Verwaltung wie in der Maske - für
// Finanzen allein nur ansehen, „bezahlt“ abhaken und CSV (der Server entscheidet, `can_manage`).
// Statistik (#2633): nur Finanzen - in der Übersicht der Vergleich zwischen Events (`can_see_stats`), je Event die Auswertung.

function Overview() {
  const [rows, setRows] = useState(null);
  const [stats, setStats] = useState(false);
  const [failed, setFailed] = useState("");
  useEffect(() => {
    api.get("/admin/tallies").then(({ data }) => {
      setRows(Array.isArray(data?.events) ? data.events : []);
      setStats(data?.can_see_stats === true);
    })
      .catch((err) => setFailed(tallyError(err, "Die Strichlisten konnten nicht geladen werden.")));
  }, []);
  if (failed) return <p className="tls-type-small text-warn" data-testid="tallies-failed">{failed}</p>;
  if (!rows) return <p className="tls-type-small text-white/60">Lade die Strichlisten …</p>;
  if (!rows.length) return <p className="tls-type-small text-white/60" data-testid="tallies-empty">Noch kein Event mit Getränke-Strichliste.</p>;
  return (
    <>
    <ul className="divide-y divide-white/10 border border-white/10 rounded-sm" data-testid="tallies-list">
      {rows.map((row) => {
        const chip = listChip(row.closed ? "closed" : "open");
        return (
          <li key={row.id}>
            <Link to={`/admin/strichlisten/${encodeURIComponent(row.id)}`} className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto] items-center px-4 py-3 hover:bg-white/5"
              data-testid={`tallies-row-${row.id}`}>
              <span className="min-w-0">
                <span className="block tls-type-card break-words">{row.name}</span>
                <span className="block tls-type-small text-quiet">
                  {formatWhen(row.start_date, { fallback: "ohne Termin" })} · {row.marks} {row.marks === 1 ? "Strich" : "Striche"}
                </span>
                {/* Lagerbuchungen (#2655): nur, wenn etwas offen oder fehlgeschlagen ist - Fehlgeschlagenes in Warnfarbe. */}
                {row.stock_pending > 0 || row.stock_failed > 0 ? (
                  <span className={`block tls-type-small ${row.stock_failed > 0 ? "text-warn" : "text-quiet"}`} data-testid={`tallies-stock-${row.id}`}>
                    Lager: {row.stock_pending || 0} offen · {row.stock_failed || 0} fehlgeschlagen
                  </span>
                ) : null}
              </span>
              <span className="flex flex-wrap items-center gap-3 sm:justify-end tls-type-small text-white/85">
                <span>Gesamt <span className="tls-type-num">{euro(row.total_cents)}</span></span>
                <span>offen <span className="tls-type-num">{euro(row.open_cents)}</span></span>
                <StatusChip kind={chip.kind} label={chip.label} />
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
    {stats ? <TallyAccounts /> : null}
    {stats ? <TallyCompare /> : null}
    </>
  );
}

export default function AdminTalliesPage() {
  const { id } = useParams();
  const auth = useAuth();
  const finance = canUseArea(auth?.user || null, "finance");
  return (
    <AdminLayout>
    <div className="max-w-5xl space-y-6" data-testid="admin-tallies">
      <div className="flex flex-wrap items-center gap-3">
        {id ? (
          <Link to="/admin/strichlisten" className="tls-btn tls-btn--quiet min-h-11 min-w-11 inline-flex items-center justify-center rounded-sm" aria-label="Zurück zu allen Strichlisten">
            <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          </Link>
        ) : null}
        <h1 className="tls-type-title inline-flex items-center gap-2"><Beer className="w-6 h-6 text-event" aria-hidden="true" /> Strichlisten</h1>
      </div>
      {id ? <EventTallyPanel eventId={id} showEvent /> : <Overview />}
      {id && finance ? <TallyStats eventId={id} /> : null}
    </div>
    </AdminLayout>
  );
}

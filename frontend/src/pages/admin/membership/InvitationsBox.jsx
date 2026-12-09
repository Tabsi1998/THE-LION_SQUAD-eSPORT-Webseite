import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Send, X as XIcon } from "lucide-react";
import { api, formatApiError } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { asInstant } from "@/lib/vienna";
import { wordFor } from "@/lib/adminWords";

// Einladungen zum Mitgliedsantrag (#507): wen der Vorstand eingeladen hat, seit wann, ob der Antrag schon
// gestellt ist; offene Einladungen lassen sich zurückziehen. Eingeladen wird seit #1356 oben auf dieser Seite
// („+ Zum Antrag einladen“) - `reloadKey` lädt die Liste danach neu.
const STATUS_LABEL = { open: "offen", applied: "Antrag gestellt", withdrawn: "zurückgezogen", expired: "abgelaufen" };

function formatDay(value) {
  const date = asInstant(value);
  return Number.isNaN(date.getTime()) ? "" : formatWhen(date, { time: false, relative: false });
}

export function InvitationsBox({ reloadKey = 0 }) {
  const [rows, setRows] = useState(null);
  const [showAll, setShowAll] = useState(false);
  const load = useCallback(() => {
    api.get(`/admin/membership-invitations${showAll ? "" : "?status=open"}`).then(({ data }) => setRows(Array.isArray(data) ? data : [])).catch(() => setRows([]));
  }, [showAll]);
  useEffect(() => { load(); }, [load, reloadKey]);

  const withdraw = async (row) => {
    try {
      await api.post(`/admin/membership-invitations/${row.id}/withdraw`);
      toast.success("Einladung zurückgezogen.");
      load();
    } catch (err) {
      toast.error(formatApiError(err?.response?.data?.detail) || "Zurückziehen hat nicht geklappt.");
    }
  };

  return (
    <div className="mt-6 border border-white/10 bg-[#121212] rounded-sm p-4" data-testid="invitations-box">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="tls-type-label inline-flex items-center gap-2"><Send className="w-4 h-4 text-honor" /> Einladungen zum Antrag</div>
          <p className="tls-type-small text-white/45 mt-1">Eingeladen wird oben mit „+ Zum Antrag einladen“. Die Person sieht den Hinweis beim nächsten Besuch und füllt den Antrag direkt aus; nach 30 Tagen läuft eine Einladung ab.</p>
        </div>
        <label className="tls-type-small inline-flex items-center gap-2 text-white/60">
          <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} data-testid="invitations-show-all" className="accent-honor" /> auch erledigte
        </label>
      </div>
      {rows === null ? <div className="tls-type-small text-quiet mt-3">Lade …</div> : !rows.length ? (
        <div className="tls-type-small text-white/45 mt-3" data-testid="invitations-empty">Keine {showAll ? "" : "offenen "}Einladungen.</div>
      ) : (
        <ul className="divide-y divide-white/5 mt-3 tls-type-small">
          {rows.map((row) => (
            <li key={row.id} className="py-2 flex flex-wrap items-center gap-x-3 gap-y-1" data-testid={`invitation-${row.id}`}>
              <span className="font-bold">{row.user?.display_name || row.user?.username || row.user_id}</span>
              <span className="tls-type-small text-white/45">@{row.user?.username}</span>
              <span className="tls-type-small text-white/45">eingeladen am {formatDay(row.created_at)}{row.invited_by_name ? ` von ${row.invited_by_name}` : ""}</span>
              <span className={`tls-type-label px-2 py-0.5 rounded-sm border ${row.status === "open" ? "border-honor/50 text-honor" : row.status === "applied" ? "border-ok/40 text-ok" : "border-white/15 text-white/45"}`}>{wordFor(STATUS_LABEL, row.status)}</span>
              {row.note ? <span className="basis-full tls-type-small text-white/50 italic">„{row.note}“</span> : null}
              {row.status === "open" ? (
                <button type="button" onClick={() => withdraw(row)} data-testid={`invitation-withdraw-${row.id}`} className="ml-auto inline-flex items-center gap-1 tls-type-small text-white/60 hover:text-live"><XIcon className="w-3.5 h-3.5" /> zurückziehen</button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default InvitationsBox;

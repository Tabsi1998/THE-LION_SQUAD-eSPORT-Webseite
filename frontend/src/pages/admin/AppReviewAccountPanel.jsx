import { useCallback, useEffect, useState } from "react";
import { Copy, KeyRound, Lock, Trash2, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { formatWhen } from "@/lib/datetime";

// Prüfkonto für die App-Stores (#3146): Apple und Google brauchen ein Testkonto. Ein Knopf legt es an - ohne echtes
// Postfach. Kennung und Passwort stehen genau einmal hier; danach kennt sie nur noch App Store Connect / Play Console.
// Nur für den Superadmin - alle anderen bekommen 403 und sehen den Block nicht.

function when(value) {
  if (!value) return "–";
  try {
    return formatWhen(value);
  } catch {
    return value;
  }
}

async function copy(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    toast.success(`${label} kopiert.`);
  } catch {
    toast.error("Kopieren ging nicht – bitte von Hand markieren.");
  }
}

export default function AppReviewAccountPanel() {
  const confirm = useConfirm();
  const [status, setStatus] = useState(null);
  const [credentials, setCredentials] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/admin/review-account");
      setStatus(data && typeof data.exists === "boolean" ? data : null);
    } catch {
      setStatus(null);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (!status) return null;

  const run = async (action) => {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setBusy(false);
    }
  };

  const create = () => run(async () => {
    const { data } = await api.post("/admin/review-account");
    setCredentials({ login: data.login, password: data.password });
    setStatus(data.status);
    toast.success("Prüfkonto angelegt.");
  });

  const lock = async () => {
    if (!(await confirm({ title: "Prüfkonto sperren?", description: "Die Anmeldung geht danach nicht mehr, offene Sitzungen enden.", confirmLabel: "Sperren", tone: "danger" }))) return;
    await run(async () => {
      const { data } = await api.post("/admin/review-account/lock");
      setStatus(data);
      setCredentials(null);
      toast.success("Prüfkonto gesperrt.");
    });
  };

  const remove = async () => {
    if (!(await confirm({ title: "Prüfkonto löschen?", description: "Das Konto wird anonymisiert. Danach lässt sich ein neues anlegen.", confirmLabel: "Löschen", tone: "danger" }))) return;
    await run(async () => {
      const { data } = await api.delete("/admin/review-account");
      setStatus(data);
      setCredentials(null);
      toast.success("Prüfkonto gelöscht.");
    });
  };

  return (
    <section className="mb-6 rounded-sm border border-white/10 bg-[#121212] px-4 py-4 tls-type-small space-y-3" data-testid="review-account">
      <div className="font-bold inline-flex items-center gap-2"><KeyRound className="w-4 h-4 text-brand" /> Prüfkonto für App-Stores</div>
      <p className="text-white/55 max-w-2xl">
        Für die Store-Prüfung bei Apple und Google: ein Konto „App Review“ mit Rolle Spieler und aktiver Mitgliedschaft,
        ohne echtes Postfach und ohne Personendaten. Es sperrt sich nach {status.lifetime_days} Tagen von selbst.
      </p>

      {credentials ? (
        <div className="rounded-sm border border-warn/40 bg-warn/10 px-4 py-3 space-y-2" data-testid="review-account-credentials">
          <div className="font-bold">Jetzt in App Store Connect bzw. Play Console eintragen – die Zugangsdaten stehen nur dieses eine Mal hier.</div>
          {[["Anmeldung (E-Mail)", credentials.login, "review-account-login"], ["Passwort", credentials.password, "review-account-password"]].map(([label, value, testId]) => (
            <div key={testId} className="flex flex-wrap items-center gap-3">
              <span className="text-white/60 w-40">{label}</span>
              <code className="font-mono select-all break-all" data-testid={testId}>{value}</code>
              <button type="button" onClick={() => copy(value, label)} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label">
                <Copy className="w-3.5 h-3.5" /> Kopieren
              </button>
            </div>
          ))}
        </div>
      ) : null}

      {status.exists ? (
        <div className="space-y-3" data-testid="review-account-status">
          <div className="text-white/70">
            {status.username} · angelegt {when(status.created_at)} ·{" "}
            {status.locked
              ? <span className="text-live">gesperrt{status.locked_reason === "expired" ? " (abgelaufen)" : ""}</span>
              : <span className="text-ok">aktiv bis {when(status.expires_at)}</span>}
          </div>
          <div className="flex flex-wrap gap-3">
            {!status.locked ? (
              <button type="button" onClick={lock} disabled={busy} data-testid="review-account-lock" className="tls-btn tls-btn--secondary min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40">
                <Lock className="w-3.5 h-3.5" /> Sperren
              </button>
            ) : null}
            <button type="button" onClick={remove} disabled={busy} data-testid="review-account-delete" className="tls-btn tls-btn--danger min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40">
              <Trash2 className="w-3.5 h-3.5" /> Löschen
            </button>
          </div>
        </div>
      ) : (
        <button type="button" onClick={create} disabled={busy} data-testid="review-account-create" className="tls-btn tls-btn--primary min-h-11 inline-flex items-center gap-2 px-4 rounded-sm tls-type-label disabled:opacity-50">
          <UserPlus className="w-4 h-4" /> Prüfkonto für App-Stores anlegen
        </button>
      )}
    </section>
  );
}

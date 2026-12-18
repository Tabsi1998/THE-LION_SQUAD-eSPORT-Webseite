import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle, UserCheck } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";

// Die Sicht einer Begleitperson (#2615): Wer über den persönlichen Link oder das verknüpfte Konto kommt, liest hier, mit
// wem sie dabei ist - nur den eigenen Eintrag, nie die anderen Begleitungen. Mit Konto lässt sich der Link einmal
// verknüpfen; danach braucht es ihn nicht mehr. Abgestimmt wird nur mit verknüpftem Konto (Entscheidung 29.11.2026).
// Das Token steht nach dem Laden nicht mehr in der Adresse (lib/eventAccess.js) - der Weg zur Anmeldung trägt es darum
// auch nicht mit.

const STATUS_TEXT = {
  registered: "Du bist als Begleitung dabei",
  checked_in: "Du bist als Begleitung dabei",
  waitlist: "Die Anmeldung steht auf der Warteliste",
};

export function EventCompanionAccess({ event, user, accessToken = "", onChanged }) {
  const access = event?.companion_access;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!access) return null;
  const loginTarget = typeof window !== "undefined" ? `/login?next=${encodeURIComponent(window.location.pathname)}` : "/login";

  const claim = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post(`/events/${event.id}/companion/account`, null, { params: accessToken ? { access: accessToken } : undefined });
      toast.success("Dein Konto ist verknüpft – das Event findest du ab jetzt auch ohne Link.");
      await onChanged?.();
    } catch (err) {
      setError(formatRequestError(err, "Das Konto konnte nicht verknüpft werden."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-5 border border-ok/30 bg-ok/10 rounded-sm p-4 space-y-2" data-testid="event-companion-access">
      <div className="inline-flex items-center gap-2 text-ok tls-type-label" data-testid="event-companion-status">
        <CheckCircle className="w-4 h-4" aria-hidden="true" /> {STATUS_TEXT[access.status] || "Du bist als Begleitung eingetragen"}
      </div>
      <p className="tls-type-small text-white/80 wrap-break-word" data-testid="event-companion-name">
        Eingetragen als <strong className="text-white">{access.name}</strong>{access.registrant_name ? <> · mit {access.registrant_name}</> : null}
      </p>
      <p className="tls-type-small text-white/60">
        {access.account_linked
          ? "Dein Konto ist verknüpft. Abstimmen geht hier, solange die Abstimmung für Begleitpersonen offen ist."
          : "Dein persönlicher Link gilt nur für dich und nur für dieses Event. Gib ihn nicht weiter."}
      </p>
      {!access.account_linked ? (
        <p className="tls-type-small text-white/60" data-testid="event-companion-vote-hint">Zum Abstimmen melde dich an und verknüpfe deinen Link mit deinem Konto.</p>
      ) : null}
      {access.can_link_account ? (
        <button type="button" onClick={claim} disabled={busy}
          className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="event-companion-claim">
          <UserCheck className="w-4 h-4" aria-hidden="true" /> Mit meinem Konto verknüpfen
        </button>
      ) : !user && !access.account_linked ? (
        <p className="tls-type-small text-quiet">
          Du hast ein Konto bei uns? <Link to={loginTarget} className="font-bold text-brand hover:underline underline-offset-4">Anmelden</Link> und danach hier verknüpfen. Zum Ansehen brauchst du kein Konto.
        </p>
      ) : null}
      {error ? <p className="tls-type-small text-warn" role="status" data-testid="event-companion-error">{error}</p> : null}
    </div>
  );
}

export default EventCompanionAccess;

import { useState } from "react";
import { Copy, Link2, Mail, Unlink, Users } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { companionStateText } from "@/lib/eventCompanions";

// Deine Begleitpersonen (#2615) im Kasten „Dein Event“: je Person der Stand (Link, Mail, Konto) und der persönliche
// Link. Der Link wird nur einmal gezeigt - wie jeder Zugangslink speichert der Server nur seinen Prüfwert; ein neuer
// ersetzt den alten. Eine Mail an die Begleitung geht nur über „Per Mail schicken“, nie von selbst. Hat ein Konto den
// Link verknüpft, lässt sich das lösen - etwa, wenn der Link bei der falschen Person gelandet ist (Review 3).

function CompanionRow({ event, companion, onChanged }) {
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const confirm = useConfirm();

  const make = async (sendMail) => {
    setError("");
    let unlinkAccount = false;
    if (companion.account_linked) {
      // Mit Konto gilt ein neuer Link nur mit diesem Konto - die Frage ist also: Verknüpfung lösen?
      const ok = await confirm({
        title: "Verknüpfung lösen?",
        description: `${companion.name} ist mit einem Konto verknüpft. Der neue Link löst diese Verknüpfung – das Konto sieht das Event danach nicht mehr und seine Stimme als Begleitung fällt weg.`,
        confirmLabel: "Lösen und neuer Link",
        cancelLabel: "Abbrechen",
        tone: "danger",
      });
      if (!ok) return;
      unlinkAccount = true;
    } else if (companion.has_link && !link) {
      const ok = await confirm({
        title: "Neuen Link erstellen?",
        description: `Der bisherige Link von ${companion.name} gilt danach nicht mehr.`,
        confirmLabel: "Neuer Link",
        cancelLabel: "Abbrechen",
      });
      if (!ok) return;
    }
    setBusy(true);
    try {
      const { data } = await api.post(`/events/${event.id}/registrations/me/companions/${companion.id}/link`,
        { send_mail: Boolean(sendMail), ...(unlinkAccount ? { unlink_account: true } : {}) });
      setLink(data.absolute_url || data.url || "");
      toast.success(sendMail ? `Der Link ist per Mail an ${companion.name} unterwegs.` : "Der Link ist bereit – kopiere ihn und gib ihn weiter.");
      await onChanged?.();
    } catch (err) {
      setError(formatRequestError(err, "Der Link konnte nicht erstellt werden."));
    } finally {
      setBusy(false);
    }
  };

  const unlink = async () => {
    setError("");
    const ok = await confirm({
      title: "Verknüpfung lösen?",
      description: `Das Konto, das den Link von ${companion.name} verknüpft hat, sieht das Event danach nicht mehr. ${companion.name} bekommt von dir einen neuen Link.`,
      confirmLabel: "Lösen",
      cancelLabel: "Abbrechen",
      tone: "danger",
    });
    if (!ok) return;
    setBusy(true);
    try {
      await api.delete(`/events/${event.id}/registrations/me/companions/${companion.id}/account`);
      setLink("");
      toast.success("Verknüpfung gelöst.");
      await onChanged?.();
    } catch (err) {
      setError(formatRequestError(err, "Die Verknüpfung ließ sich nicht lösen."));
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      toast.success("Link kopiert.");
    } catch {
      toast.error("Kopieren ging nicht – markiere den Link und kopiere ihn selbst.");
    }
  };

  return (
    <li className="border border-white/10 rounded-sm p-3 space-y-2 min-w-0" data-testid={`event-companion-${companion.id}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="tls-type-small font-bold text-white tls-wrap">{companion.name}</span>
        <span className="tls-type-small text-white/55" data-testid={`event-companion-${companion.id}-state`}>{companionStateText(companion)}</span>
      </div>
      {link ? (
        <div className="flex items-center gap-2 min-w-0">
          <input readOnly value={link} onFocus={(ev) => ev.target.select()} aria-label={`Persönlicher Link von ${companion.name}`}
            className="min-w-0 flex-1 min-h-11 bg-surface-0 border border-white/10 px-3 py-2 rounded-sm tls-type-small" data-testid={`event-companion-${companion.id}-url`} />
          <button type="button" onClick={copy} className="tls-btn tls-btn--secondary min-h-11 min-w-11 inline-flex items-center justify-center rounded-sm" aria-label="Link kopieren">
            <Copy className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => make(false)} disabled={busy}
          className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid={`event-companion-${companion.id}-link`}>
          <Link2 className="w-4 h-4" aria-hidden="true" /> {companion.has_link || link ? "Neuen Link erstellen" : "Link erstellen"}
        </button>
        {companion.email ? (
          <button type="button" onClick={() => make(true)} disabled={busy}
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid={`event-companion-${companion.id}-mail`}>
            <Mail className="w-4 h-4" aria-hidden="true" /> Per Mail schicken
          </button>
        ) : null}
        {companion.account_linked ? (
          <button type="button" onClick={unlink} disabled={busy}
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label disabled:opacity-40" data-testid={`event-companion-${companion.id}-unlink`}>
            <Unlink className="w-4 h-4" aria-hidden="true" /> Verknüpfung lösen
          </button>
        ) : null}
      </div>
      {error ? <p className="tls-type-small text-warn" role="status">{error}</p> : null}
    </li>
  );
}

/** Die Begleitpersonen der eigenen Anmeldung - nichts, wenn sie ohne Namen ist (Altbestand). */
export function EventCompanionList({ event, own, onChanged }) {
  const companions = Array.isArray(own?.companions) ? own.companions : [];
  if (!companions.length) return null;
  return (
    <div className="mt-3 space-y-2" data-testid="event-companions-own">
      <div className="inline-flex items-center gap-2 tls-type-label text-white/50"><Users className="w-4 h-4" aria-hidden="true" /> Deine Begleitung</div>
      <p className="tls-type-small text-white/60">
        Mit ihrem persönlichen Link sieht deine Begleitung dieses Event. Abstimmen kann sie, wenn sie den Link mit ihrem eigenen Konto verknüpft.
        Der Link endet, wenn du dich abmeldest oder sie entfernst, spätestens eine Woche nach dem Event.
      </p>
      <ul className="space-y-2">
        {companions.map((companion) => <CompanionRow key={companion.id} event={event} companion={companion} onChanged={onChanged} />)}
      </ul>
    </div>
  );
}

export default EventCompanionList;

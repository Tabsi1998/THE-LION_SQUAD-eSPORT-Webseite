import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { Vote, X } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { BALLOT_OVERLAY, claimOverlay, releaseOverlay, useTourOpen } from "@/lib/overlayGate";
import { BallotChoice, normalizeBallotList } from "@/components/tls/ballot/BallotParts";

// Abstimmung live (#844): Öffnet die Versammlungsleitung in Dolibarr eine Abstimmung, erscheint sie auf jeder Seite -
// für angemeldete Mitglieder mit offenem Stimmrecht. Antwort wählen, „Stimme abgeben“, fertig. „Später“ macht daraus
// ein Band am unteren Rand, bis abgestimmt ist oder die Abstimmung schließt. Geheime Wahlen laufen auf Papier im Saal -
// dafür gibt es nur den Hinweis. Im Admin und auf Anzeige-Seiten bleibt es still, wie bei den Zeremonien.

const QUIET_PREFIXES = ["/admin", "/display", "/print", "/setup", "/consent", "/benutzername"];

/**
 * Die Antwort des Servers in eine sichere Form (#986): nur echte Listen, nur Abstimmungen mit Kennung, Antworten mit
 * Code und Stimmrechte als Objekte. Eine kaputte Antwort heißt „keine Abstimmung“ statt eines Absturzes. Die Form einer
 * einzelnen Abstimmung teilt das Popup mit den Abstimmungen am Event (#2612, ballot/BallotParts).
 */
export function normalizeBallots(data) {
  return {
    poll_seconds: Number(data?.poll_seconds) || 0,
    ballots: normalizeBallotList(data?.ballots),
  };
}

export function rightLabel(right) {
  return right.for === "proxy" ? `Vollmacht für ${right.name || "ein Mitglied"}` : "Deine Stimme";
}

export function BallotPopup({ quietPrefixes = QUIET_PREFIXES }) {
  const { user, isClubMember } = useAuth();
  const { pathname } = useLocation();
  const [view, setView] = useState(null);
  const [later, setLater] = useState(() => new Set());
  const [chosen, setChosen] = useState({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const timer = useRef(null);
  const active = Boolean(user && isClubMember);

  const load = useCallback(async () => {
    if (!active) return;
    try {
      const { data } = await api.get("/membership/me/ballots/open");
      setView(normalizeBallots(data));
    } catch {
      // still: ein Fehler beim Nachsehen soll keine Seite stören
    }
  }, [active]);

  useEffect(() => {
    load();
  }, [load]);
  useApiInvalidation(load, ["ballots"]);
  useEffect(() => {
    clearTimeout(timer.current);
    const seconds = Number(view?.poll_seconds || 0);
    if (active && seconds > 0) timer.current = setTimeout(load, seconds * 1000);
    return () => clearTimeout(timer.current);
  }, [active, view, load]);

  const shown = Boolean(active && view?.ballots?.length && !quietPrefixes.some((prefix) => pathname.startsWith(prefix)));
  const ballot = shown ? view.ballots.find((item) => !later.has(item.id)) || null : null;
  // Vorrang vor dem Rundgang (#2690): Die Abstimmung meldet sich an (lib/overlayGate), der Rundgang pausiert - erst wenn er
  // zu ist, erscheint sie. So steht nie ein zweites Fenster da. Danach geht der Rundgang beim selben Schritt weiter.
  const wanted = Boolean(ballot);
  const tourOpen = useTourOpen();
  const dialog = wanted && !tourOpen;
  useEffect(() => {
    if (!wanted) return undefined;
    claimOverlay(BALLOT_OVERLAY);
    return () => releaseOverlay(BALLOT_OVERLAY);
  }, [wanted]);

  const postpone = (id) => {
    setLater((current) => new Set([...current, id]));
    setMessage("");
  };
  const reopen = (id) => setLater((current) => new Set([...current].filter((item) => item !== id)));

  // Tastatur (#937): der Fokus springt ins Popup, Tab bleibt darin, Escape heißt „Später“ (bzw. „Verstanden“) und gibt
  // den Fokus dorthin zurück, wo er vorher war.
  const dialogRef = useModalBehavior(dialog, () => { if (ballot) postpone(ballot.id); });

  if (!shown) return null;
  const waiting = view.ballots.filter((item) => later.has(item.id) && item.can_vote);
  const usable = Boolean(ballot && ballot.options.length && ballot.rights.some((right) => right.can_use));

  const cast = async () => {
    const rights = ballot.rights.filter((right) => right.can_use && chosen[`${ballot.id}:${right.right_id}`]);
    if (!rights.length) return;
    setBusy(true);
    setMessage("");
    try {
      for (const right of rights) {
        await api.post(`/membership/me/ballots/${ballot.id}/votes`, { right_id: right.right_id, option: chosen[`${ballot.id}:${right.right_id}`] });
      }
      toast.success("Danke – deine Stimme ist angekommen.");
      await load();
    } catch (err) {
      setMessage(formatApiError(err.response?.data?.detail) || "Die Stimme ist nicht angekommen – bitte noch einmal versuchen.");
      await load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {dialog ? (
        <div className="fixed inset-0 z-[90] grid place-items-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-labelledby="ballot-popup-title" data-testid="ballot-popup">
          <div ref={dialogRef} className="w-full max-w-lg rounded-sm border border-[#29B6E8]/40 bg-[#0F1012] p-5 shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <Vote className="w-6 h-6 text-[#29B6E8] shrink-0 mt-0.5" aria-hidden="true" />
              <div className="min-w-0">
                <div className="tls-type-label text-[#29B6E8]">Abstimmung offen{ballot.meeting ? ` · ${ballot.meeting}` : ""}</div>
                <h2 id="ballot-popup-title" className="tls-type-section leading-tight mt-1">{ballot.question}</h2>
                {ballot.item ? <div className="tls-type-small text-white/45 mt-1">Tagesordnungspunkt {ballot.item} · {ballot.kind_label}</div> : null}
              </div>
              <button type="button" onClick={() => postpone(ballot.id)} aria-label="Später" className="ml-auto text-white/50 hover:text-white" data-testid="ballot-popup-later-x">
                <X className="w-5 h-5" />
              </button>
            </div>
            {ballot.secret ? (
              <p className="tls-type-body text-white/75 border border-brand/40 bg-brand/10 rounded-sm p-3" data-testid="ballot-popup-secret">
                Geheime Wahl auf Papier: Den Stimmzettel bekommst du im Saal. Über die Website wird hier nicht abgestimmt.
              </p>
            ) : (
              <>
                <p className="tls-type-small text-white/55" data-testid="ballot-popup-open-note">Offene Abstimmung: Deine Stimme wird mit deinem Namen gespeichert. Eine Stimme lässt sich nicht ändern.</p>
                {!usable ? (
                  <p className="tls-type-body text-white/75" role="status" data-testid="ballot-popup-unusable">
                    Diese Abstimmung lässt sich hier gerade nicht anzeigen. Lade die Seite neu oder wende dich an die Versammlungsleitung.
                  </p>
                ) : null}
                <div className="space-y-4">
                  {ballot.rights.filter((right) => right.can_use).map((right) => (
                    <BallotChoice key={right.right_id} ballot={ballot} right={right} label={rightLabel(right)} disabled={busy} chosen={chosen[`${ballot.id}:${right.right_id}`]}
                      onChoose={(code) => setChosen((current) => ({ ...current, [`${ballot.id}:${right.right_id}`]: code }))} />
                  ))}
                </div>
              </>
            )}
            {message ? <p className="tls-type-body text-white/80" role="status" data-testid="ballot-popup-message">{message}</p> : null}
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" onClick={() => postpone(ballot.id)} className="tls-btn tls-btn--quiet px-4 py-2 rounded-sm tls-type-label" data-testid="ballot-popup-later">
                {ballot.secret ? "Verstanden" : "Später"}
              </button>
              {!ballot.secret ? (
                <button type="button" onClick={cast} disabled={busy || !ballot.rights.some((right) => right.can_use && chosen[`${ballot.id}:${right.right_id}`])}
                  data-testid="ballot-popup-cast" className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label disabled:opacity-40">
                  Stimme abgeben
                </button>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
      {/* Das Band wartet, solange der Rundgang steht - es läge sonst am Handy unter seiner Karte. */}
      {!ballot && waiting.length && !tourOpen ? (
        <button type="button" onClick={() => reopen(waiting[0].id)} data-testid="ballot-band"
          className="fixed bottom-20 lg:bottom-4 left-1/2 -translate-x-1/2 z-[80] max-w-[calc(100%-2rem)] truncate rounded-full border border-[#29B6E8]/50 bg-[#0F1012]/95 px-4 py-2 tls-type-small font-bold text-[#29B6E8] shadow-lg">
          Abstimmung offen: {waiting[0].question} – jetzt abstimmen
        </button>
      ) : null}
    </>
  );
}

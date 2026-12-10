import { Link } from "react-router-dom";
import { CalendarClock, Users, Wallet } from "lucide-react";
import { StatusBadge } from "@/components/tls/StatusBadge";
import { StepBar, tournamentStep, tournamentSteps } from "@/components/tls/StepBar";
import { checkInLine, checkInState } from "@/lib/checkInTimes";
import { formatCents } from "@/lib/pricing";
import { methodLabel, ownPayOnsite, paymentMode } from "@/lib/onsiteFees";
import { TeamDayPanel } from "@/components/tls/tournament/TeamDayPanel";
import { ResultShareButton } from "@/components/tls/ResultShareButton";
import { LiveQueueStatus } from "@/components/tls/live/LiveQueueStatus";
import { isPublicLive } from "@/lib/publicPhase";

const FINISHED = new Set(["completed", "results_published", "archived"]);

// Turnierseite (#401): „Dein Stand“ für Angemeldete - Status, Team, Startgeld und Zahlungsstand,
// Check-in-Fenster, Weg zum Spielplan; Abmelden als leiser Link am Ende, nicht als roter Knopf vorne.

export function paymentLine(price) {
  if (!price) return null;
  const amount = formatCents(price.total_cents, price.currency);
  if (price.billing_status === "cancelled") return `${amount} · storniert`;
  // Vor Ort (#2902): keine Rechnung vorab - offen heißt „beim Check-in“, bezahlt nennt die Zahlart.
  if (price.billing_status === "onsite") return `${amount} · zahlst du beim Check-in vor Ort – bar oder mit Karte`;
  if (price.billing_status === "paid" && price.onsite_method) return `${amount} · vor Ort bezahlt (${methodLabel(price.onsite_method)}) – danke!`;
  if (price.billing_status === "paid") return `${amount} · Rechnung ${price.invoice_ref || ""} bezahlt – danke!`.replace("  ", " ");
  if (price.invoice_ref && price.invoice_status !== "draft") return `${amount} · Rechnung ${price.invoice_ref} offen – unter „Meine Rechnungen“`;
  return `${amount} · die Rechnung kommt unter „Meine Rechnungen“`;
}

// Kein Link, der kommentarlos verschwindet (#2113, L-C4): warum es hier nicht weitergeht und wer es kann.
export function unregisterNote(t, myReg, { canUnregister = false, leagueSquad = false, responsible = true } = {}) {
  if (canUnregister || leagueSquad || FINISHED.has(t.status) || ["rejected", "withdrawn", "cancelled"].includes(myReg.status)) return null;
  return responsible ? "Abmelden und Angaben ändern nur noch über die Turnierleitung" : "Abmelden und Angaben ändern kann nur die Teamleitung";
}

export function MyStandCard({ tournament: t, registration: myReg, team = null, isTeamTournament = false, canCheckIn = false, staffOnlyCheckIn = false, canUnregister = false, leagueSquad = false, responsible = true, canRemoveRejected = false, detailsEdit = null, onCheckin, onUnregister, onRemoveRejected, busy = false, scheduleTo = "" }) {
  if (!myReg) return null;
  const note = unregisterNote(t, myReg, { canUnregister, leagueSquad, responsible });
  // Nach dem Check-in-Ende (#1551) steht der Baum - der Status bleibt „Check-in“, der Knopf geht weg.
  const checkinOpen = checkInState(t).open;
  const line = paymentLine(myReg.price);
  const checkIn = checkInLine(t);
  // Wo die Anmeldung steht (#1081): Freigabe, Startgeld, Check-in, Turnier - immer aus dem echten Stand.
  const steps = tournamentSteps(t, myReg);
  const step = tournamentStep(steps, myReg);
  return (
    <section className="border border-brand/40 rounded-sm bg-brand/5 p-4" data-testid="tournament-my-stand">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="tls-type-label">Dein Stand</div>
        <StatusBadge status={myReg.status} size="lg" own />
      </div>
      {step >= 0 ? <StepBar steps={steps} current={step} className="mt-3" testId="tournament-my-steps" /> : null}
      {/* Abgelehnt (#2113, L-C3): sagen, was das heißt und was jetzt geht - der Grund steht in der Nachricht. */}
      {myReg.status === "rejected" ? (
        <div className="mt-3 rounded-sm border border-warn/35 bg-warn/5 p-3 tls-type-small" data-testid="tournament-rejected-note">
          <p className="text-white/80">Die Turnierleitung hat {isTeamTournament ? "die Anmeldung deines Teams" : "deine Anmeldung"} abgelehnt. Den Grund findest du, falls angegeben, in deiner Benachrichtigung; Fragen klärt die Turnierleitung.</p>
          {canRemoveRejected ? (
            <button type="button" onClick={onRemoveRejected} disabled={busy} data-testid="tournament-remove-rejected" className="tls-btn tls-btn--quiet mt-2 min-h-11 rounded-sm px-4 tls-type-label disabled:opacity-50">Anmeldung entfernen</button>
          ) : null}
        </div>
      ) : null}
      <dl className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 tls-type-small">
        {isTeamTournament ? (
          <div className="flex items-start gap-2"><Users className="w-4 h-4 text-white/50 mt-0.5" /><div><dt className="tls-type-label text-white/50">Team</dt><dd data-testid="tournament-my-team">{team?.name ? `${team.name}${team.tag ? ` [${team.tag}]` : ""}` : "–"}</dd></div></div>
        ) : null}
        {line ? (
          <div className="flex items-start gap-2"><Wallet className="w-4 h-4 text-white/50 mt-0.5" /><div><dt className="tls-type-label text-white/50">Startgeld</dt><dd data-testid="tournament-own-price">{line}</dd></div></div>
        ) : null}
        {!line && t.offer && myReg.user_id && ["pending", "waitlist"].includes(myReg.status) ? (
          <div className="flex items-start gap-2"><Wallet className="w-4 h-4 text-white/50 mt-0.5" /><div><dt className="tls-type-label text-white/50">Startgeld</dt><dd className="text-white/60" data-testid="tournament-price-pending">{paymentMode(t.offer) === "onsite" || ownPayOnsite(myReg) ? "Bezahlt wird beim Check-in vor Ort, sobald deine Teilnahme bestätigt ist." : "Bezahlt wird erst, wenn deine Teilnahme bestätigt ist."}</dd></div></div>
        ) : null}
        {/* Die wirksamen Zeiten (#1938): nach einem Check-in von Hand nie „ab 10:56 bis 10:48“. */}
        {checkIn ? (
          <div className="flex items-start gap-2"><CalendarClock className="w-4 h-4 text-white/50 mt-0.5" /><div><dt className="tls-type-label text-white/50">Check-in</dt><dd data-testid="tournament-my-checkin">{checkIn}{staffOnlyCheckIn ? " · vor Ort bei der Turnierleitung" : ""}</dd></div></div>
        ) : null}
      </dl>
      {/* Vor Ort im laufenden Turnier (#1556): wo und wann dein nächstes Spiel ist - aus der Warteschlange je Station. */}
      {isPublicLive(t) && t.event_mode && t.event_mode !== "online" ? <LiveQueueStatus tournamentId={t.id} eventId={t.event_id} className="mt-3" /> : null}
      {/* Team am Spieltag (#1192): Aufstellung und „Wer ist da“ - nur bei Team-Turnieren. */}
      {isTeamTournament ? <TeamDayPanel tournament={t} /> : null}
      {/* Ergebnis teilen (#1194): nach dem Turnier ein Bild für Status und Story. */}
      {FINISHED.has(t.status) && ["approved", "checked_in"].includes(myReg.status) ? <div className="mt-3"><ResultShareButton tournamentId={t.id} /></div> : null}
      <div className="mt-3 flex flex-wrap items-center gap-3">
        {canCheckIn && myReg.status === "approved" && checkinOpen ? (
          <button type="button" onClick={onCheckin} disabled={busy} data-testid="tournament-checkin-btn" className="tls-btn tls-btn--primary px-5 py-2.5 tls-type-label rounded-sm disabled:opacity-50">Jetzt einchecken</button>
        ) : null}
        {scheduleTo ? <Link to={scheduleTo} className="tls-type-label text-brand hover:text-white">Zum Spielplan</Link> : null}
        {detailsEdit}
        {canUnregister ? (
          <button type="button" onClick={onUnregister} disabled={busy} data-testid="tournament-unregister-btn" className="ml-auto tls-type-small text-white/45 hover:text-live underline underline-offset-2 disabled:opacity-50">Vom Turnier abmelden</button>
        ) : leagueSquad && !FINISHED.has(t.status) ? (
          // Liga-Staffel (#2110): ein Co-Team ist zugeteilt - abmelden kann es nur die Liga-Leitung (#2424).
          <span className="ml-auto tls-type-small text-white/45" data-testid="tournament-unregister-league">Austritt nur über die Liga-Leitung</span>
        ) : note ? (
          <span className="ml-auto tls-type-small text-white/45" data-testid="tournament-unregister-note">{note}</span>
        ) : null}
      </div>
    </section>
  );
}

export default MyStandCard;

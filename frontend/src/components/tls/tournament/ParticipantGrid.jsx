import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { User } from "lucide-react";
import { LazyImg } from "@/components/tls/LazyImg";
import { StatusChip } from "@/components/tls/StatusChip";
import { Glow } from "@/components/tls/motion";
import { resolveMediaUrl } from "@/lib/api";
import { motionAllowed } from "@/lib/motion";
import { Avatar } from "@/components/tls/Avatar";
import { youLabel } from "@/lib/youLabel";
import { nameWrapClass } from "@/lib/headName";
import { BreakableName } from "@/components/tls/BreakableName";
import {
  participantDeviation, participantPhase, participantSummary, participantSummaryText, showsCheckMark,
} from "@/lib/participantGrid";

// Teilnehmer als Gesichter (#1330): statt dreizehn gleicher Schilder „Eingecheckt“ oben die Zeile „12 eingecheckt ·
// 1 fehlt noch“ mit grünem Balken, darunter ein Raster mit Bild und Name. Eingecheckt trägt nur ein kleines grünes
// Häkchen am Bild; ein Schild (StatusChip) bekommt nur, wer abweicht. Deine Kachel trägt die Ecken-Klammern (#1316).
// Team-Turniere zeigen Teams: Logo oder Platzhalter, Name, Kürzel und „4 Spieler“.
// Bewegung: Der Balken wächst beim ersten Sichtbarwerden auf seinen Stand und gleitet bei Änderungen nach; wer gerade
// eincheckt (Live-Nachladen), dessen Häkchen setzt sich, zeichnet sich nach und leuchtet einmal grün. „Bewegung
// reduzieren“: alles steht sofort.
// Dasselbe Raster auf der Event-Seite (#2676, `scope="event"`): Phase, Kopfzeile und Schild kommen von dort
// (lib/participantGrid.js → eventParticipant…), unter dem Namen steht „+2 Begleitung“ (`metaOf`). Kacheln, die „+N weitere“
// aufdeckt (`revealIds`, nach Kennung), heben sich gestaffelt ins Bild; die erste bekommt den Fokus (`focusId`).

const FRESH_MS = 1200;
// Gestaffelt aufdecken: höchstens so viele Stufen, damit auch 200 Kacheln nach einem Augenblick stehen.
const REVEAL_STEPS = 8;

function displayName(registration, fallback) {
  return registration.display_name || registration.ingame_name || registration.user?.display_name || fallback;
}

/** Wer seit dem letzten Stand frisch eingecheckt ist - nie beim ersten Laden. Gilt kurz, dann ist wieder Ruhe. */
function useFreshCheckIns(registrations) {
  const previous = useRef(null);
  const [fresh, setFresh] = useState(() => new Set());
  // Vor dem Zeichnen: So steht das Häkchen nie erst still da und springt dann in die Bewegung.
  useLayoutEffect(() => {
    const now = new Map(registrations.map((row) => [row.id, row.status]));
    const before = previous.current;
    previous.current = now;
    if (!before || !motionAllowed()) return;
    const arrived = registrations.filter((row) => row.status === "checked_in" && before.has(row.id) && before.get(row.id) !== "checked_in").map((row) => row.id);
    if (arrived.length) setFresh((current) => new Set([...current, ...arrived]));
  }, [registrations]);
  useEffect(() => {
    if (!fresh.size) return undefined;
    const timer = window.setTimeout(() => setFresh(new Set()), FRESH_MS);
    return () => window.clearTimeout(timer);
  }, [fresh]);
  return fresh;
}

/** Wächst einmal auf seinen Stand, sobald er zu sehen ist; ohne Beobachter oder mit „Bewegung reduzieren“ sofort. */
function useGrownOnSight() {
  const ref = useRef(null);
  const [grown, setGrown] = useState(() => !motionAllowed() || typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (grown || !ref.current) return undefined;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        setGrown(true);
        observer.disconnect();
      }
    }, { threshold: 0.4 });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [grown]);
  return [ref, grown];
}

const TONE_CLASS = { warn: "text-warn", ok: "text-ok", quiet: "text-white/55", strong: "" };

/** Die Teile der Kopfzeile (Event-Seite, #2676): „6 Anmeldungen · 8 Plätze belegt · 22 frei“ - je Teil die Zahl fett. */
function SummaryParts({ parts, scope }) {
  // Umgebrochen wird nur zwischen den Teilen - nie „1 auf der / Warteliste“.
  return parts.map((part, index) => (
    <span key={part.key}>
      {index ? <span className="text-quiet"> · </span> : null}
      <span className={`whitespace-nowrap ${TONE_CLASS[part.tone] || ""}`} data-testid={`${scope}-count-${part.key}`}>
        {part.value != null ? <span className={`tls-type-num font-bold${part.tone === "strong" ? " text-white" : ""}`}>{part.value}</span> : null}
        {part.value != null && part.word ? " " : ""}{part.word}
      </span>
    </span>
  ));
}

/** Die Kopfzeile mit Balken - im Raster oder für sich (Event-Seite: auch ohne öffentliche Liste, #2676). */
export function ParticipantSummary({ summary, scope = "tournament", className = "mb-4" }) {
  const [barRef, grown] = useGrownOnSight();
  const restClass = summary.restTone === "warn" ? "text-warn" : summary.restTone === "ok" ? "text-ok" : "text-white/55";
  return (
    <div className={className} data-testid={`${scope}-participants-summary`} data-phase={summary.phase}>
      <p className="tls-type-small text-white/70">
        <span className="sr-only">{participantSummaryText(summary)}</span>
        <span aria-hidden="true">
          {Array.isArray(summary.parts) ? <SummaryParts parts={summary.parts} scope={scope} /> : (
            <>
              <span className="tls-type-num font-bold text-white" data-testid={`${scope}-participants-count`}>{summary.count}</span> {summary.countWord}
              {summary.restWord ? (
                <>
                  <span className="text-quiet"> · </span>
                  <span className={restClass} data-testid={`${scope}-participants-rest`}>
                    {summary.rest != null ? <span className="tls-type-num font-bold">{summary.rest}</span> : null}
                    {summary.rest != null ? " " : ""}{summary.restWord}
                  </span>
                </>
              ) : null}
            </>
          )}
        </span>
      </p>
      {summary.share != null ? (
        <div ref={barRef} className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
          <div className="tls-participants-bar h-full w-full origin-left rounded-full bg-ok" data-testid={`${scope}-participants-bar`} style={{ transform: `scaleX(${grown ? summary.share : 0})` }} />
        </div>
      ) : null}
    </div>
  );
}

function CheckBadge({ fresh, testId }) {
  return (
    <Glow as="span" active={fresh} tone="ok" style={{ "--tls-glow-radius": "9999px" }} className={`tls-participant__check${fresh ? " tls-participant__check--fresh" : ""}`} data-testid={testId}>
      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
        <path d="M5 12.5l4.5 4.5L19 7.5" pathLength="1" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" className={fresh ? "tls-lead-check-draw" : undefined} />
      </svg>
      <span className="sr-only">, eingecheckt</span>
    </Glow>
  );
}

function Face({ registration, name, team }) {
  // Gelöschtes Konto (#2676, Kennzeichen vom Server): ein neutrales Symbol statt „GU“ aus „Gelöschter User“ - nie ein Bild.
  if (registration.deleted && !team) {
    return (
      <span className="tls-participant__face" aria-hidden="true">
        <User className="tls-participant__gone" strokeWidth={1.75} data-testid={`participant-deleted-${registration.id}`} />
      </span>
    );
  }
  // Das Bild steht am Konto (`user.avatar_url`: Leitung, eigene Zeile) oder an der Zeile (Events, fremde Turnier-Anmeldungen) -
  // beides nach derselben Regel: das eigene immer, sonst nur bei sichtbarem Profil (#2676).
  const src = resolveMediaUrl((team ? registration.team?.logo_url : null) || registration.user?.avatar_url || registration.avatar_url || "");
  // Ohne Bild derselbe Platzhalter wie in Baum und Spielerliste (#1319), rund auch bei einem Team: Farbe aus dem Konto,
  // ein Team und ein Gast aus dem Namen - bei einem Team ist `user_id`, wer es angemeldet hat. Dieselbe Regel wie im Baum
  // (`team_id`), damit die Kachel und die Zeile im Baum gleich aussehen. Die Mitgliedschaft ist hier nicht sichtbar: keine Krone.
  const accountId = registration.team_id ? null : registration.user?.id || registration.user_id;
  return (
    <span className={`tls-participant__face${team && src ? " tls-participant__face--team" : ""}`} aria-hidden="true">
      {src
        ? <LazyImg src={src} alt="" sizes="56px" widths={[96, 192]} width={56} height={56} className="h-full w-full object-cover" />
        : <Avatar fill size={56} id={accountId} name={name} testId={`participant-avatar-${registration.id}`} />}
    </span>
  );
}

/**
 * @param registrations  Anmeldungen in der Reihenfolge der Seite (Endplatz, Status, Setzplatz)
 * @param tournament     das Turnier (Status, Plätze, Modus) - auf der Event-Seite leer
 * @param user           angemeldetes Konto - die eigene Kachel trägt die Ecken-Klammern
 * @param finalRank      Map Anmeldung → Endplatz (nur nach dem Ende); sonst steht der Setzplatz in der Ecke
 * @param scope          Vorsilbe der Test-Kennungen: „tournament“ oder „event“
 * @param phase          „before“, „checkin“ oder „after“ - ohne Angabe aus dem Turnier
 * @param summary        die Kopfzeile (null: keine) - ohne Angabe aus dem Turnier
 * @param deviationOf    (Anmeldung, Phase) → Schild oder null - ohne Angabe die Regel der Turniere
 * @param metaOf         Anmeldung → Zusatzzeilen unter dem Namen `[{ text, testId }]` (Event: „+2 Begleitung“)
 * @param revealIds      Kennungen, die „+N weitere“ gerade aufgedeckt hat, in ihrer Reihenfolge - sie heben sich gestaffelt
 *                       ins Bild. Nach Kennung, nicht nach Stelle: Live-Nachladen schiebt so keine andere Kachel in die Bewegung.
 * @param focusId        diese Kachel bekommt einmal den Fokus (die erste neu sichtbare nach „+N weitere“)
 * @param fallbackName   Name, wenn keiner da ist
 */
export function ParticipantGrid({
  registrations, tournament, user, finalRank = new Map(), scope = "tournament", phase: phaseProp, summary: summaryProp,
  deviationOf = participantDeviation, metaOf, revealIds = null, focusId = null, fallbackName = "—",
}) {
  const phase = phaseProp || participantPhase(tournament);
  const revealStep = new Map((revealIds || []).map((id, order) => [id, Math.min(order, REVEAL_STEPS)]));
  const listRef = useRef(null);
  // Der Knopf „+N weitere“ verschwindet: Der Fokus geht an die erste neu sichtbare Kachel statt an den Anfang der Seite.
  useEffect(() => {
    if (!focusId || !listRef.current) return;
    const card = [...listRef.current.children].find((node) => node.dataset.participantId === focusId);
    card?.focus?.({ preventScroll: true });
  }, [focusId]);
  const team = (tournament?.team_mode || "solo") !== "solo";
  const fresh = useFreshCheckIns(registrations);
  // Nur Eigene sehen (Liste nicht öffentlich): dann zählt die Zeile nicht alle - keine Kopfzeile.
  const summary = summaryProp !== undefined
    ? summaryProp
    : tournament?.show_participants === false && !tournament?.can_check_in ? null : participantSummary(registrations, tournament);
  const ranked = finalRank.size > 0;

  return (
    <div data-testid={`${scope}-participants-grid`}>
      {summary ? <ParticipantSummary summary={summary} scope={scope} /> : null}
      <ul ref={listRef} className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5" data-testid={`${scope}-participants-list`}>
        {registrations.map((registration) => {
          const name = displayName(registration, fallbackName);
          const mine = !!user && (registration.user_id === user.id || registration.is_mine);
          const deviation = deviationOf(registration, phase);
          const checked = showsCheckMark(registration, phase);
          const isTeamEntry = team || !!registration.team;
          const corner = ranked
            ? { text: finalRank.has(registration.id) ? `${finalRank.get(registration.id)}.` : "–", title: "Endplatz", testId: `tournament-participant-rank-${registration.id}` }
            : registration.seed ? { text: `#${registration.seed}`, title: "Setzplatz", testId: `participant-seed-${registration.id}` } : null;
          const revealed = revealStep.has(registration.id);
          const meta = metaOf ? metaOf(registration).filter((line) => line?.text) : [];
          return (
            <li
              key={registration.id}
              className={`tls-participant${mine ? " tls-you" : ""}${revealed ? " tls-participant--revealed" : ""}`}
              style={revealed ? { "--tls-reveal-step": revealStep.get(registration.id) } : undefined}
              tabIndex={registration.id === focusId ? -1 : undefined}
              data-participant-id={registration.id}
              data-status={registration.status}
              data-testid={`${scope}-participant-${registration.id}`}
            >
              {corner ? <span className={`tls-participant__corner tls-type-num ${ranked ? "text-white/80" : "text-white/45"}`} title={corner.title} data-testid={corner.testId}>{corner.text}</span> : null}
              <span className="tls-participant__avatar">
                <Face registration={registration} name={name} team={isTeamEntry} />
                {checked ? <CheckBadge key={fresh.has(registration.id) ? "fresh" : "still"} fresh={fresh.has(registration.id)} testId={`participant-check-${registration.id}`} /> : null}
              </span>
              <span className={`tls-participant__name ${nameWrapClass(name)}`}><BreakableName>{name}</BreakableName></span>
              {registration.team ? (
                <span className="tls-participant__meta tls-type-small tls-wrap">
                  [{registration.team.tag || registration.team.name}]{Number(registration.team.member_count) > 0 ? ` · ${registration.team.member_count} Spieler` : ""}
                </span>
              ) : null}
              {meta.map((line) => (
                <span key={line.testId || line.text} className="tls-participant__meta tls-type-small tls-wrap" data-testid={line.testId}>{line.text}</span>
              ))}
              {/* Ecken-Klammern (#1316): deine Kachel mit Winkeln, Fläche und „Du“ - Cyan heißt „du“, Gold bleibt der Ehre. */}
              {mine ? <span className="tls-you-tag mt-1.5" data-testid={`${scope}-participant-me-${registration.id}`}>{youLabel(registration)}</span> : null}
              {deviation ? (
                <StatusChip
                  status={deviation.status}
                  kind={deviation.kind}
                  label={deviation.label}
                  own={mine}
                  className="tls-participant__chip"
                  testId={deviation.status ? `status-${deviation.status}` : `participant-missing-${registration.id}`}
                />
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default ParticipantGrid;

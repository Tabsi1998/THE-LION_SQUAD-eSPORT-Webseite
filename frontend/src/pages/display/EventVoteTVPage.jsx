import { useCallback, useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { DisplayStatusBanner } from "@/components/tls/DisplayStatusBanner";
import { TvScreen } from "@/components/tv/TvScreen";
import { TvFooter, TvHeader, TvKeyRefused, TvPill } from "@/components/tv/TvParts";
import { VOTE_ROWS_FULL, voteReloadDelay, voteRows, voteStatusText, voteWinner } from "@/lib/tvVote";

// TV der Live-Abstimmung am Event-Abend (#1670): die laufende Publikumsabstimmung mit Balken, am Ende der Gewinner. Nur mit
// dem Anzeige-Schlüssel des Events im Link; ohne gültigen Schlüssel „Dieser TV-Link gilt nicht mehr“. Ruhig-edel: Balken
// wachsen weich (scaleX), bei einem Führungswechsel gleitet die Reihe an ihren Platz (translateY), der Gewinner bekommt
// einen kurzen goldenen Moment - nur transform und opacity; „Bewegung reduzieren“ stellt alles ab (TvScreen, tv.css).
// Nur Zahlen je Antwort - wer wie gestimmt hat, kennt der TV nicht.

export default function EventVoteTVPage() {
  return (
    <TvScreen>
      <EventVoteTv />
    </TvScreen>
  );
}

function useVoteBoard(id, key) {
  const [board, setBoard] = useState(null);
  const [state, setState] = useState(key ? "loading" : "refused");
  const [loadError, setLoadError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(async () => {
    if (!key) return;
    try {
      const { data } = await api.get(`/events/${encodeURIComponent(id)}/display/abstimmung`, { params: { key } });
      setBoard(data);
      setState("ok");
      setLoadError(null);
      setLastUpdated(Date.now());
    } catch (error) {
      const status = error?.response?.status;
      if (status === 401 || status === 403) {
        setBoard(null);
        setState("refused");
      } else {
        setLoadError(error);
      }
    } finally {
      setAttempt((count) => count + 1);
    }
  }, [id, key]);

  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!attempt || state === "refused") return undefined;
    const timer = window.setTimeout(load, voteReloadDelay(board));
    return () => window.clearTimeout(timer);
  }, [attempt, state, board, load]);

  return { board, state, loadError, lastUpdated, load };
}

function VoteBars({ poll }) {
  const rows = voteRows(poll.result);
  const winner = voteWinner(poll);
  // Ab sieben Antworten eine Schriftstufe kleiner, damit alle Reihen auf den Schirm passen - umgebrochen, nie gekürzt.
  const many = rows.length > VOTE_ROWS_FULL;
  return (
    <ol className={`tv-vote__list${many ? " tv-vote__list--many" : ""}`} style={{ "--tv-vote-count": rows.length }} data-testid="tv-vote-list">
      {rows.map((row) => (
        // Fester Schlüssel je Antwort: die Reihe bleibt im DOM und gleitet über ihren Rang an den neuen Platz.
        <li key={row.code} className={`tv-vote__row${winner === row.code ? " tv-vote__row--winner" : ""}`}
          style={{ "--tv-vote-rank": row.rank, "--tv-vote-share": row.share }} data-rank={row.rank} data-testid={`tv-vote-row-${row.code}`}>
          <div className="tv-vote__bar" aria-hidden="true" />
          <span className={`tv-vote__label tls-wrap tls-wrap--title ${many ? "tv-t-info" : "tv-t-head"} font-heading font-black uppercase`} data-testid={`tv-vote-label-${row.code}`}>{row.label}</span>
          <span className="tv-vote__count tv-t-info" data-testid={`tv-vote-count-${row.code}`}>{row.count}</span>
          <span className="tv-vote__percent tv-t-meta tv-muted">{row.percent} %</span>
        </li>
      ))}
    </ol>
  );
}

function EventVoteTv() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { board, state, loadError, lastUpdated, load } = useVoteBoard(id, params.get("key") || "");

  if (state === "refused") return <TvKeyRefused />;
  if (!board) {
    return (
      <div className="tv-page">
        <DisplayStatusBanner error={loadError} label="Abstimmung" onRetry={load} />
        <div className="tv-main">
          <div className="tv-empty tv-t-head font-display">{loadError ? "Abstimmung konnte nicht geladen werden" : "Lade Abstimmung …"}</div>
        </div>
      </div>
    );
  }

  const poll = board.poll;
  const open = poll?.status === "open";
  const winner = poll ? voteWinner(poll) : "";
  const winnerLabel = winner ? poll.result?.winner_label || "" : "";
  const pill = board.cancelled ? <TvPill tone="red">Abgesagt</TvPill>
    : open ? <TvPill tone="green" live>Abstimmung läuft</TvPill>
      : poll ? <TvPill tone="muted">Beendet</TvPill>
        : <TvPill tone="muted">{board.waiting ? "Gleich geht es los" : "Keine Abstimmung"}</TvPill>;
  const page = `${window.location.origin}/events/${board.event?.slug || board.event?.id}`;
  return (
    <div className="tv-page" data-testid="event-vote-tv">
      <TvHeader kicker={`THE LION SQUAD - eSPORTS · ${poll?.audience_label ? poll.audience_label.toUpperCase() : "LIVE-ABSTIMMUNG"}`} live={open}
        title={poll?.question || "Live-Abstimmung"} subtitle={board.event?.name} aside={pill} />
      <DisplayStatusBanner error={loadError} lastUpdated={lastUpdated} label="Abstimmung" onRetry={load} />
      <main className="tv-main tv-vote" data-testid="tv-main">
        {board.cancelled ? (
          <div className="tv-empty tv-t-head font-display" data-testid="tv-vote-cancelled">Das Event ist abgesagt</div>
        ) : poll ? (
          <>
            <p className="tv-vote__status tv-t-info" data-testid="tv-vote-status">{voteStatusText(poll)}</p>
            <VoteBars poll={poll} />
            {winnerLabel ? (
              <div className="tv-vote__winner" role="status" data-testid="tv-vote-winner">
                <span className="tv-t-meta">Gewinner</span>
                <span className="tv-vote__winner-name tv-t-head font-display">{winnerLabel}</span>
              </div>
            ) : null}
          </>
        ) : (
          <div className="tv-empty tv-t-head font-display" data-testid="tv-vote-empty">
            {board.waiting ? "Gleich geht die Abstimmung los" : "Gerade läuft keine Abstimmung"}
          </div>
        )}
      </main>
      <TvFooter qrValue={page} kicker="Abstimmen" text="QR scannen, anmelden und am Handy abstimmen" sponsorMax={4} />
    </div>
  );
}

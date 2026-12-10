import { describeSlot, finderFor } from "@/lib/slotSource";
import { countdown, ringShare, stationFit } from "@/lib/tvCalls";
import { matchName } from "@/lib/tvLive";
import { matchRoundLabel } from "@/lib/tournamentLabels";
import { forecastText } from "@/lib/tvForecast";
import { formatClock } from "@/lib/datetime";
import { TvFace } from "./TvParts";
import { useTv } from "./TvScreen";
import { useServerTick } from "./TvTreeNode";

// Aufruf-Tafel (#1122), gestaltet wie in der TV-Vorschau: „Als Nächstes an PC 3“ groß, Turnier und Durchgang, die Namen
// mit Bild oder Kürzel, „Bitte jetzt zur Station“ und ein Countdown-Ring. Bis zu drei Aufrufe groß nebeneinander, mehr
// als Liste - nichts wird weggeblättert. Darunter klein, was danach kommt. Bei 0 steht „Jetzt geht es los“, nichts
// blinkt. „Bewegung reduzieren“: der Ring steht, die Zahl zählt. Ohne Aufrufe: „Gerade keine Aufrufe“ und die nächsten
// geplanten Spiele.

const MAX_BIG = 3;

function playersOf(match, matches, nameOf) {
  const findMatch = finderFor(matches)(match);
  return (match.slots || []).map((slot, index) => {
    const info = describeSlot(slot, nameOf, findMatch);
    return { key: slot.registration_id || `slot-${slot.slot ?? index}`, registrationId: slot.registration_id || null, name: info.label, kind: info.kind };
  }).filter((player) => player.name);
}

function whatOf(call, tournamentOf) {
  const match = call.match;
  const tournament = tournamentOf ? tournamentOf(match) : "";
  return [tournament, matchRoundLabel(match), matchName(match)].filter(Boolean).join(" · ");
}

/** Der Countdown: Ring und Zahl. Ohne geplante Zeit nur der Ring; bei 0 „Jetzt geht es los“. */
export function TvCallCountdown({ call, small = false }) {
  const { motionOn } = useTv();
  // Nach der Serverzeit (#1167): derselbe Countdown wie auf dem Handy des Spielers, auch wenn die TV-Uhr danebenliegt.
  const now = useServerTick();
  const left = countdown(call.dueAt, now);
  const share = motionOn ? ringShare(call, now) : 1;
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className={`tv-call__count ${small ? "tv-call__count--small" : ""}`} data-done={left.done ? "1" : undefined} data-testid={`tv-call-count-${call.matchId}`}>
      <div className="tv-call__ring">
        <svg viewBox="0 0 100 100" aria-hidden="true">
          <circle className="tv-call__ring-bg" cx="50" cy="50" r={radius} />
          <circle className="tv-call__ring-fg" cx="50" cy="50" r={radius} style={{ strokeDasharray: circumference, strokeDashoffset: circumference * (1 - share) }} />
        </svg>
        <b className="tls-type-num" data-testid={`tv-call-clock-${call.matchId}`}>{left.done ? "Los" : left.text || "Jetzt"}</b>
      </div>
      {!small && !left.done ? <span className="tv-call__count-label tv-t-meta">{call.dueAt === null ? "Bitte gleich kommen" : "bis zum Start"}</span> : null}
    </div>
  );
}

function CallCard({ call, matches, nameOf, avatarOf, tournamentOf, layout }) {
  const done = countdown(call.dueAt, useServerTick()).done;
  const players = playersOf(call.match, matches, nameOf);
  // Nie mitten im Wort trennen: die Schrift passt sich dem längsten Wort an (#1822).
  const station = stationFit(call.station);
  return (
    <article className={`tv-call tv-call--${layout}`} data-done={done ? "1" : undefined} data-testid={`tv-call-${call.matchId}`}>
      <div className="tv-call__left">
        <div className="tv-call__kicker tv-t-info">Als Nächstes an</div>
        <div className="tv-call__station font-heading" style={{ "--tv-station-chars": station.chars }} data-fit={station.long ? "long" : undefined} data-testid={`tv-call-station-${call.matchId}`}>{station.text}</div>
        <div className="tv-call__what tv-t-info">{whatOf(call, tournamentOf)}</div>
        <div className="tv-call__go tv-t-info">{done ? "Jetzt geht es los" : "Bitte jetzt zur Station"}</div>
      </div>
      <div className={`tv-call__names ${players.length <= 2 ? "tv-call__names--duel" : ""}`}>
        {players.map((player) => (
          <div key={player.key} className="tv-call__name">
            <TvFace name={player.registrationId ? player.name : ""} avatar={player.registrationId ? avatarOf(player.registrationId) : ""} className="tv-call__face" />
            <b data-tv-name="1">{player.name}</b>
          </div>
        ))}
      </div>
      <TvCallCountdown call={call} />
    </article>
  );
}

function CallRow({ call, matches, nameOf, tournamentOf }) {
  const players = playersOf(call.match, matches, nameOf).map((player) => player.name);
  const station = stationFit(call.station);
  return (
    <div className="tv-call-row" data-testid={`tv-call-${call.matchId}`}>
      <div className="tv-call-row__station font-heading" data-fit={station.long ? "long" : undefined} data-testid={`tv-call-station-${call.matchId}`}>{station.text}</div>
      <div className="tv-call-row__body">
        <div className="tv-t-meta tv-muted">{whatOf(call, tournamentOf)}</div>
        <div className="tv-t-name" data-tv-name="1">{players.join(" · ")}</div>
      </div>
      <TvCallCountdown call={call} small />
    </div>
  );
}

/** „ca. 16:40“ - mit Prognose (lib/tvForecast, #1564) die voraussichtliche Zeit, sonst die geplante. */
function plannedTime(entry) {
  if (entry.eta !== undefined) return forecastText({ ...entry, station: "" });
  return entry.at ? `ca. ${formatClock(entry.at)}` : "";
}

/** „Danach an PC 5“ - klein unter den Aufrufen (oder als Liste, wenn gerade niemand aufgerufen ist). */
function NextRow({ entry, matches, nameOf, tournamentOf }) {
  const players = playersOf(entry.match, matches, nameOf).map((player) => player.name);
  const what = [tournamentOf ? tournamentOf(entry.match) : "", matchRoundLabel(entry.match), matchName(entry.match)].filter(Boolean).join(" · ");
  return (
    <div className="tv-call-next" data-testid={`tv-call-next-${entry.match.id}`}>
      <div className="min-w-0">
        <div className="tv-kicker tv-t-meta tv-faint">{entry.station ? `Danach an ${entry.station}` : "Danach"}</div>
        <div className="tv-t-info tv-muted">{what}</div>
      </div>
      <div className="tv-t-name tv-call-next__who" data-tv-name="1">{players.join(" vs. ") || "Teilnehmer offen"}</div>
      <div className="tv-call-next__when">
        <div className="tv-t-num font-display tv-call-next__time">{plannedTime(entry)}</div>
        {entry.delayText ? <div className="tv-t-meta tv-call-next__delay">{entry.delayText}</div> : null}
      </div>
    </div>
  );
}

/**
 * Die Tafel: `calls` aus lib/tvCalls (callsOf), `upcoming` die nächsten geplanten Spiele (nextPlanned). `tournamentOf`
 * nennt bei Events mit mehreren Turnieren das Turnier eines Spiels.
 */
export function TvCallBoard({ calls = [], upcoming = [], matches = [], nameOf, avatarOf = () => "", tournamentOf = null }) {
  if (!calls.length) {
    return (
      <section className="tv-calls tv-calls--empty" data-testid="tv-call-board" data-count="0">
        <div className="tv-calls__quiet">
          <div className="tv-t-title font-heading font-black uppercase" data-testid="tv-calls-none">Gerade keine Aufrufe</div>
          <div className="tv-t-info tv-muted">Wer dran ist, steht hier groß – mit Station und Countdown.</div>
        </div>
        {upcoming.length ? (
          <div className="tv-calls__upcoming" data-testid="tv-calls-upcoming">
            <div className="tv-kicker tv-t-meta">Als Nächstes geplant</div>
            {upcoming.map((entry) => <NextRow key={entry.match.id} entry={entry} matches={matches} nameOf={nameOf} tournamentOf={tournamentOf} />)}
          </div>
        ) : null}
      </section>
    );
  }
  const big = calls.length <= MAX_BIG;
  const layout = calls.length === 1 ? "one" : "few";
  return (
    <section className={`tv-calls tv-calls--${big ? layout : "list"}`} data-testid="tv-call-board" data-count={calls.length}>
      {big ? (
        <div className="tv-calls__cards" style={{ "--calls": calls.length }}>
          {calls.map((call) => <CallCard key={call.matchId} call={call} matches={matches} nameOf={nameOf} avatarOf={avatarOf} tournamentOf={tournamentOf} layout={layout} />)}
        </div>
      ) : (
        <div className={`tv-calls__list ${calls.length > 6 ? "tv-calls__list--two" : ""}`}>
          {calls.map((call) => <CallRow key={call.matchId} call={call} matches={matches} nameOf={nameOf} tournamentOf={tournamentOf} />)}
        </div>
      )}
      {big && upcoming.length ? <NextRow entry={upcoming[0]} matches={matches} nameOf={nameOf} tournamentOf={tournamentOf} /> : null}
    </section>
  );
}

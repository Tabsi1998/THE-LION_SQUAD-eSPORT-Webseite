import { useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { LiveQueueStatus } from "@/components/tls/live/LiveQueueStatus";
import { StationNowNext } from "@/components/tls/live/StationNowNext";
import { queueGoneError, queueSummaryLine } from "@/lib/liveQueue";
import { useStaleExpired } from "@/hooks/useLiveQueue";
import { LiveStaleNote } from "@/components/tls/live/LiveStaleNote";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ChevronLeft, ChevronRight, MapPin } from "lucide-react";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { TournamentTabs } from "@/components/tls/tournament/TournamentTabs";
import { PrintLink } from "@/components/tls/print/PrintLink";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useLeagueTrail } from "@/hooks/useLeagueTrail";
import { tournamentCrumbs } from "@/lib/leagueTrail";
import { SkeletonCards, SkeletonDetailHeader } from "@/components/tls/Skeleton";
import { LiveClock } from "@/components/tls/bracket/BracketCards";
import { DurationContext } from "@/components/tls/bracket/context";
import { effectiveMatchDuration } from "@/lib/matchDuration";
import { api } from "@/lib/api";
import { describeResult, freshResults, matchResultSignature } from "@/lib/liveChanges";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { useChangedKeys } from "@/hooks/useLiveChanges";
import { useCanonicalSlugRedirect, useRequestSlug } from "@/hooks/useCanonicalSlugRedirect";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { matchScheduleStatusText } from "@/lib/tournamentLabels";
import { formatRange, formatWhen } from "@/lib/datetime";
import { seoTextPreview } from "@/lib/textPreview";
import { groupByRound, groupByStation, hasStations, onlyMine, scheduleEntries } from "@/lib/scheduleView";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { When as TimeOf } from "@/components/tls/When";

// Öffentlicher Spielplan (#1562) im Bild des neuen Turnierbaums (#1561): ruhige Karten, Sieger mit Cyan-Strich, laufende
// Spiele atmen in der Live-Farbe. Zwei Sichten - nach Runden und, vor Ort, je Station als einfache Liste nach Zeit -
// und „Nur meine Spiele“ für Angemeldete. Zeit, Station und „voraussichtlich“ kommen vom Server; hier wird nichts
// geplant. Ein Spiel antippen öffnet seine Spielseite.

// Ein Spieltag ist eine Woche. Die Kopfzeile nennt deshalb den Zeitraum, nicht
// nur die Nummer - "Spieltag 3" allein sagt niemandem, wann gespielt wird.
function formatWeekRange(startsAt, endsAt) {
  if (!startsAt || !endsAt) return "";
  return formatRange(startsAt, endsAt);
}

// Warum dieser Termin gilt. Ohne das steht da eine Uhrzeit, bei der unklar
// bleibt, ob sie vereinbart oder nur die Vorgabe ist.
const SCHEDULE_SOURCE_LABELS = {
  accepted: "vereinbart",
  home: "Heimrecht",
  default: "Standardzeit",
  manual: "von der Turnierleitung",
};

const VIEWS = [
  { key: "rounds", label: "Nach Runden" },
  { key: "stations", label: "Nach Stationen" },
];

export default function TournamentSchedulePage() {
  const { slug: routeSlug } = useParams();
  // Umbenannt (#2709): nach dem Tausch der Adresse lädt die Seite weiter mit dem angefragten Slug - kein zweites Laden.
  const slug = useRequestSlug(routeSlug);
  const [loadedFor, setLoadedFor] = useState(null);
  const [searchParams] = useSearchParams();
  const accessToken = searchParams.get("access") || "";
  const [data, setData] = useState(null);
  const [plan, setPlan] = useState(null);
  const [activeMatchday, setActiveMatchday] = useState(null);
  const [view, setView] = useState("rounds");
  const [mineOnly, setMineOnly] = useState(false);
  // Die Live-Warteschlange (#1556) mit dem Zeitpunkt des letzten guten Stands und ob das Nachladen gerade scheitert
  // (#2440): dann „Letzter Stand vor X s“; nach 3 Minuten ohne Erfolg fällt der alte Stand weg.
  // Je Turnier (`slug`, #2440): Nach einem Wechsel gilt der Stand des vorigen nicht - auch nicht, wenn der erste Abruf
  // des neuen scheitert. Eine späte Antwort zum vorigen Turnier wird verworfen.
  const [queueState, setQueueState] = useState({ slug: "", view: null, okAt: 0, failing: false });
  const slugRef = useRef(slug);
  useEffect(() => { slugRef.current = slug; }, [slug]);

  const load = useCallback(async () => {
    const accessConfig = { params: accessToken ? { access: accessToken } : undefined };
    const current = () => slugRef.current === slug;
    // Scheitert schon das Turnier oder der Baum (WLAN ohne Internet, Server), gilt der Stand der Warteschlange als alt:
    // „Letzter Stand vor X s“ und nach 3 Minuten weg - wie bei einem gescheiterten Abruf der Warteschlange (#2440).
    const markFailing = (err) => {
      if (!current() || queueGoneError(err)) return;
      setQueueState((prev) => (prev.slug === slug ? { ...prev, failing: true } : { slug, view: null, okAt: 0, failing: true }));
    };
    let tournament;
    let bracket;
    try {
      ({ data: tournament } = await api.get(`/tournaments/${slug}`, accessConfig));
      ({ data: bracket } = await api.get(`/tournaments/${tournament.id}/bracket`, accessConfig));
    } catch (err) {
      markFailing(err);
      return;
    }
    if (!current()) return;
    setData(bracket);
    setLoadedFor(slug);
    // Spielwochen gibt es nur bei Liga, Round Robin und Gruppen. Schlägt der
    // Aufruf fehl, bleibt die bisherige Gruppierung stehen statt einer leeren Seite.
    try {
      const { data: matchdayPlan } = await api.get(`/tournaments/${tournament.id}/matchdays`, accessConfig);
      if (current()) setPlan(matchdayPlan);
    } catch {
      if (current()) setPlan({ applies: false, matchdays: [] });
    }
    // Live-Warteschlange je Station (#1556): nur vor Ort; online gibt es sie nicht. Fehlt sie, bleibt der Plan. Scheitert
    // ein Abruf (Netz, Server), bleibt ihr letzter Stand - nur 404/403 heißt „gibt es nicht“ (#2440).
    if (tournament.event_mode === "online") return setQueueState({ slug, view: null, okAt: 0, failing: false });
    try {
      const { data: live } = await api.get(`/tournaments/${tournament.id}/live-queue`, accessConfig);
      if (current()) setQueueState({ slug, view: live?.applies ? live : null, okAt: Date.now(), failing: false });
    } catch (err) {
      if (!current()) return;
      if (queueGoneError(err)) setQueueState({ slug, view: null, okAt: Date.now(), failing: false });
      else markFailing(err);
    }
  }, [slug, accessToken]);

  useEffect(() => {
    load();
  }, [load]);
  const ownQueue = queueState.slug === slug ? queueState : null;
  const queueStaleSince = ownQueue?.failing && ownQueue.view ? ownQueue.okAt : 0;
  const queueExpired = useStaleExpired(queueStaleSince);
  const queue = queueExpired || !ownQueue ? null : ownQueue.view;
  // Nur Änderungen dieses Turniers und - wegen der geteilten Stationen - der anderen Turniere seines Events (#1801).
  useLiveRefresh(load, ["tournaments", "matches", "matches-v2", "stations"], {
    fallbackMs: 7000, tournamentId: data?.tournament?.id, eventId: data?.tournament?.event_id,
  });

  // Frisch eingetragene Ergebnisse tragen kurz „gerade eingetragen“, und unten steht ein
  // Hinweis mit dem Ergebnis - auch für Zuschauer (#225). Beim ersten Laden nichts davon.
  const allMatches = useMemo(() => [...(data?.matches_v2 || []), ...(data?.matches || [])], [data]);
  const changedMatches = useChangedKeys(allMatches, (match) => match.id, matchResultSignature);
  const previousMatches = useRef(null);
  useEffect(() => {
    const before = previousMatches.current;
    previousMatches.current = allMatches;
    if (!before || !data) return;
    const registrations = Object.fromEntries((data.registrations || []).map((r) => [r.id, r]));
    for (const match of freshResults(before, allMatches).slice(0, 3)) {
      toast(describeResult(match, registrations), { id: `result-${match.id}`, duration: 6000 });
    }
  }, [allMatches, data]);

  const entries = useMemo(() => scheduleEntries(data), [data]);
  const hasMine = entries.some((entry) => entry.mine);
  const filtered = useMemo(() => (mineOnly && hasMine ? onlyMine(entries) : entries), [entries, mineOnly, hasMine]);
  const stationsAvailable = hasStations(entries);
  const activeView = view === "stations" && stationsAvailable ? "stations" : "rounds";

  const weeks = useMemo(() => (plan?.applies ? (plan.matchdays || []) : []), [plan]);
  const suggestedMatchday = plan?.current ?? null;
  // Beim Öffnen die Woche zeigen, die gerade gespielt wird - nicht Spieltag 1
  // einer Liga, die im März angefangen hat. Beim Neuladen alle sieben Sekunden
  // bleibt die gewählte Woche stehen, damit einem nichts wegspringt.
  useEffect(() => {
    if (!weeks.length) return;
    setActiveMatchday((current) => (
      current != null && weeks.some((week) => week.number === current)
        ? current
        : (suggestedMatchday ?? weeks[0].number)
    ));
  }, [suggestedMatchday, weeks]);

  const resolvedByMatch = useMemo(() => {
    const map = {};
    for (const week of weeks) {
      for (const entry of week.matches || []) map[entry.match_id] = entry;
    }
    return map;
  }, [weeks]);

  const weekIndex = weeks.findIndex((week) => week.number === activeMatchday);
  const currentWeek = weekIndex >= 0 ? weeks[weekIndex] : null;
  const weekEntries = useMemo(() => {
    if (!currentWeek) return [];
    const wanted = new Set((currentWeek.matches || []).map((entry) => entry.match_id));
    return filtered.filter((entry) => wanted.has(entry.id));
  }, [currentWeek, filtered]);

  const tournament = data?.tournament || {};
  const trail = useLeagueTrail(data?.tournament);
  // Die Dauer-Kette (#1554) wie im Baum - für die Farbe der Spielzeit-Uhr (#1167) bei „Läuft“.
  const durationGame = data?.duration_game;
  const durationStages = data?.stages;
  const durationTournament = data?.tournament;
  const duration = useMemo(() => {
    const stageById = new Map((durationStages || []).map((stage) => [stage?.id, stage]));
    return (match) => effectiveMatchDuration(match, { stage: stageById.get(match?.stage_id), tournament: durationTournament, game: durationGame });
  }, [durationStages, durationTournament, durationGame]);
  const tournamentUrl = `/tournaments/${tournament.slug || tournament.id}${accessToken ? `?access=${encodeURIComponent(accessToken)}` : ""}`;
  const seoDescription = seoTextPreview(tournament.description, "Spielplan des eSports Turniers mit Runden, Heats, Zeiten und Matchseiten.");
  useDocumentTitle(`${tournament.title || "Turnier"} Spielplan`, seoDescription, {
    image: tournament.banner_url,
    canonical: tournament.slug ? `${window.location.origin}/tournaments/${tournament.slug}/matches` : undefined,
  });
  useCanonicalSlugRedirect(routeSlug, tournament.slug, "/tournaments", "/matches", { loadedFor, id: tournament.id });

  if (!data) {
    return (
      <PublicLayout>
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 space-y-8">
          <SkeletonDetailHeader label="Lade Spielplan" />
          <SkeletonCards count={6} columns={3} image={false} label="Lade Spielplan" />
        </section>
      </PublicLayout>
    );
  }

  const showViews = stationsAvailable && !currentWeek;

  return (
    <DurationContext.Provider value={duration}>
    <PublicLayout>
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        {/* Eine Brotkrumen-Kette (#2124): kein zusätzliches „← Zurück“ - die Reiter darunter führen weiter. */}
        <Breadcrumbs items={tournamentCrumbs(tournament, trail, { tournamentUrl, current: { label: "Spielplan" } })} className="mb-3" />
        <div className="mt-3 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="tls-type-title"><ShortCaps>Spielplan</ShortCaps></h1>
            <p className="mt-3 text-white/60 max-w-2xl">Alle Runden, Zeiten und Stationen. Ein Spiel antippen öffnet seine Spielseite mit Chat und Ergebnis.</p>
          </div>
          {/* Druckansicht (#1283): mit leeren Feldern für das Ergebnis zum Handschreiben. */}
          <PrintLink slug={tournament.slug || tournament.id} parts="spielplan" from="spielplan" accessToken={accessToken} testId="schedule-print-link" />
        </div>
        <TournamentTabs tournament={tournament} accessToken={accessToken} className="mt-5" />

        {/* Mein nächstes Spiel vor Ort (#1556): „Du bist als Nächstes an Station 2 · ca. 18:40“. */}
        {hasMine && queue ? <LiveQueueStatus tournamentId={tournament.id} eventId={tournament.event_id} className="mt-6" /> : null}

        {(hasMine || showViews) && (
          <div className="mt-8 flex flex-wrap items-center gap-2" data-testid="schedule-toolbar">
            {showViews && (
              <div role="group" aria-label="Ansicht" className="flex flex-wrap gap-1" data-testid="schedule-view">
                {VIEWS.map((option) => (
                  <button key={option.key} type="button" onClick={() => setView(option.key)} aria-pressed={activeView === option.key} data-testid={`schedule-view-${option.key}`} className={`tls-type-label tls-btn ${activeView === option.key ? "tls-btn--secondary" : "tls-btn--quiet"} px-3 py-1.5 rounded-sm`}>
                    {option.label}
                  </button>
                ))}
              </div>
            )}
            {hasMine && (
              <button type="button" onClick={() => setMineOnly((value) => !value)} aria-pressed={mineOnly} data-testid="schedule-only-mine" className={`tls-type-label tls-btn ${mineOnly ? "tls-btn--secondary" : "tls-btn--quiet"} px-3 py-1.5 rounded-sm sm:ml-auto`}>
                Nur meine Spiele
              </button>
            )}
          </div>
        )}

        {currentWeek ? (
          <div className="mt-8" data-testid="matchday-pager">
            <div className="flex items-center justify-between gap-3 border border-white/10 bg-[var(--tls-surface-1)] rounded-md px-3 py-3">
              <button
                type="button"
                onClick={() => setActiveMatchday(weeks[weekIndex - 1].number)}
                disabled={weekIndex <= 0}
                data-testid="matchday-prev"
                aria-label="Vorheriger Spieltag"
                className="p-2 rounded-sm border border-white/10 text-white/70 enabled:hover:border-[#29B6E8]/50 enabled:hover:text-white disabled:opacity-30"
              >
                <ChevronLeft className="w-5 h-5" />
              </button>
              <div className="text-center min-w-0">
                <div className="tls-type-section tls-wrap" data-testid="matchday-title">
                  Spieltag {currentWeek.number}
                </div>
                <div className="mt-0.5 tls-type-small text-white/55 tabular-nums" data-testid="matchday-range">
                  {formatWeekRange(currentWeek.starts_at, currentWeek.ends_at)}
                </div>
                <div className="mt-0.5 tls-type-label text-quiet">
                  {weekIndex + 1} von {weeks.length}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setActiveMatchday(weeks[weekIndex + 1].number)}
                disabled={weekIndex >= weeks.length - 1}
                data-testid="matchday-next"
                aria-label="Nächster Spieltag"
                className="p-2 rounded-sm border border-white/10 text-white/70 enabled:hover:border-[#29B6E8]/50 enabled:hover:text-white disabled:opacity-30"
              >
                <ChevronRight className="w-5 h-5" />
              </button>
            </div>

            <div className="mt-4 grid md:grid-cols-2 xl:grid-cols-3 gap-3" data-testid="matchday-matches">
              {weekEntries.map((entry) => (
                <ScheduleCard key={entry.id} entry={entry} resolved={resolvedByMatch[entry.id]} changed={changedMatches.has(entry.id)} />
              ))}
              {weekEntries.length === 0 && (
                <div className="md:col-span-2 xl:col-span-3 border border-dashed border-white/15 rounded-md p-8 text-center text-white/45">
                  {mineOnly && hasMine ? "An diesem Spieltag spielst du nicht." : "Für diesen Spieltag liegen keine Partien vor."}
                </div>
              )}
            </div>
          </div>
        ) : activeView === "stations" ? (
          <StationView entries={filtered} changedMatches={changedMatches} queue={queue} staleSince={queue ? queueStaleSince : 0} />
        ) : (
          <div className="mt-8 space-y-10">
            {groupByRound(filtered).map((group) => (
              <section key={group.key} aria-labelledby={`runde-${group.key}`}>
                <h2 id={`runde-${group.key}`} className="tls-type-section">{group.label}</h2>
                <div className="mt-4 grid md:grid-cols-2 xl:grid-cols-3 gap-3">
                  {group.entries.map((entry) => (
                    <ScheduleCard key={entry.id} entry={entry} resolved={resolvedByMatch[entry.id]} changed={changedMatches.has(entry.id)} />
                  ))}
                </div>
              </section>
            ))}
            {entries.length === 0 && <div className="border border-dashed border-white/15 rounded-md p-12 text-center text-white/45">Noch kein Spielplan generiert.</div>}
          </div>
        )}
      </section>
    </PublicLayout>
    </DurationContext.Provider>
  );
}

/** Wie es steht - nur ein laufendes Spiel trägt die Live-Farbe, mit Spielzeit seit dem Start. */
function StatusLabel({ entry, compact = false }) {
  const { match, tone } = entry;
  const duration = useContext(DurationContext)(match);
  const label = tone === "live" ? "Läuft" : matchScheduleStatusText(match);
  return (
    <span className="tls-sched-status" data-tone={tone} data-testid={`schedule-status-${match.id}`}>
      {tone === "live" && <span className="tls-sched-status__dot" aria-hidden="true" />}
      <span>{label}</span>
      {tone === "live" && entry.startedAt && !compact && <span className="tabular-nums opacity-80"><LiveClock startedAt={entry.startedAt} durationMinutes={duration} pausedAt={match.paused_at} pausedSeconds={match.paused_seconds} /></span>}
    </span>
  );
}

function When({ entry, resolved }) {
  const { match } = entry;
  // Der berechnete Termin geht vor: bei Spielwochen steht er auch dann fest,
  // wenn noch niemand etwas vereinbart hat, weil dann die Standardzeit gilt.
  // Seit #235 steht der geltende Termin samt Quelle auch in der Partie selbst.
  const scheduledAt = resolved?.scheduled_at || entry.scheduledAt;
  const source = SCHEDULE_SOURCE_LABELS[match.schedule_source === "manual" ? "manual" : resolved?.schedule_source || match.schedule_source];
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 min-w-0">
      <span className="tls-type-small text-white/70 tabular-nums" data-testid={`schedule-when-${match.id}`}><TimeOf value={scheduledAt} fallback="Termin offen" /></span>
      {entry.forecast && scheduledAt && <span className="tls-type-small text-white/45" data-testid={`schedule-forecast-${match.id}`}>voraussichtlich</span>}
      {source && !entry.forecast && (
        <span className="tls-type-label text-quiet" data-testid={`schedule-source-${match.id}`}>{source}</span>
      )}
    </span>
  );
}

function ScheduleCard({ entry, resolved, changed = false }) {
  const { match, sides, tone } = entry;
  const decided = sides.some((side) => side.winner);
  const head = [entry.groupLabel, entry.roundLabel, match.match_key].filter(Boolean).join(" · ");
  return (
    <Link
      to={`/matches/${match.id}`}
      data-testid={`schedule-match-${match.id}`}
      data-changed={changed ? "true" : undefined}
      data-tone={tone}
      data-mine={entry.mine ? "true" : undefined}
      className={`tls-bracket-node tls-sched-card flex flex-col rounded-md border border-white/10 ${tone === "live" ? "tls-bracket-live" : ""} ${entry.mine ? "is-mine tls-you" : ""} ${changed ? "tls-changed" : ""}`}
    >
      <div className="tls-bracket-head">
        <span className="tls-wrap tls-type-label text-white/50">{head}</span>
        <span className="flex shrink-0 items-center gap-2">
          {changed && <span className="tls-new-chip" data-testid={`schedule-fresh-${match.id}`}>gerade eingetragen</span>}
          <StatusLabel entry={entry} />
        </span>
      </div>
      <div className="py-1">
        {sides.map((side, index) => (
          <div
            // Plätze ohne Anmeldung haben keine eigene Kennung - ihre Stelle im Spiel ist der Schlüssel.
            key={side.id || `slot-${index}`}
            className={`tls-bracket-row ${side.winner ? "is-winner" : ""}`}
            data-out={decided && !side.winner ? "1" : undefined}
          >
            <span className={`tls-sched-name min-w-0 flex-1 ${side.known ? "text-white" : "text-white/45 italic"} ${side.winner ? "font-semibold" : ""}`}>{side.label}</span>
            {side.mine && <span className="tls-standing-me">{side.mineLabel || "Du"}</span>}
            {side.score != null && <span className={`tls-type-card tls-type-num ${side.winner ? "text-white" : "text-white/55"}`}>{side.score}</span>}
            {index < sides.length - 1 && <span className="sr-only">{entry.heat ? ", " : " gegen "}</span>}
          </div>
        ))}
      </div>
      {/* Gleiche Kartenhöhen in einer Reihe (#1314): bricht ein Name um, bleibt die Zeile mit Termin und Station unten. */}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-white/5 px-2.5 py-2">
        <When entry={entry} resolved={resolved} />
        {entry.stationLabel && (
          <span className="inline-flex items-center gap-1 tls-type-label text-[var(--tls-brand)]" data-testid={`schedule-station-${match.id}`}>
            <MapPin className="h-3 w-3" aria-hidden="true" />{entry.stationLabel}
          </span>
        )}
      </div>
    </Link>
  );
}

/** Je Station eine einfache Liste nach Zeit - keine Zeitleiste der Verwaltung. */
function StationView({ entries, changedMatches, queue = null, staleSince = 0 }) {
  const stations = groupByStation(entries);
  const live = Object.fromEntries((queue?.stations || []).map((row) => [row.id, row]));
  const summary = queueSummaryLine(queue?.summary);
  return (
    <>
    {summary ? <p className="mt-8 tls-type-body font-bold text-white" data-testid="schedule-live-summary">{summary}</p> : null}
    <LiveStaleNote since={staleSince} className="mt-3" testId="schedule-live-stale" />
    <div className="mt-8 grid gap-8 lg:grid-cols-2" data-testid="schedule-stations">
      {stations.map((station) => (
        <section key={station.key} className="min-w-0" aria-labelledby={`station-${station.key}`} data-testid={`schedule-station-group-${station.key}`}>
          <h2 id={`station-${station.key}`} className="flex items-baseline justify-between gap-3 tls-type-section">
            <span className="flex min-w-0 items-baseline gap-2">
              <span className="tls-wrap">{station.name}</span>
              {station.device && <span className="shrink-0 tls-type-small font-semibold text-white/50" data-testid={`schedule-station-device-${station.name}`}>{station.device}</span>}
            </span>
            <span className="shrink-0 tls-type-small font-semibold text-white/45">{station.entries.length} {station.entries.length === 1 ? "Spiel" : "Spiele"}</span>
          </h2>
          {/* Live-Warteschlange je Station (#1556): „Jetzt“ und „Als Nächstes“ aus dem Server. Die Liste darunter bleibt der Plan. */}
          <StationNowNext station={live[station.key]} stationKey={station.key} />
          <ol className="mt-3 rounded-md border border-white/10 bg-[var(--tls-surface-1)] divide-y divide-white/5">
            {station.entries.map((entry) => (
              <li key={entry.id}>
                <Link
                  to={`/matches/${entry.match.id}`}
                  data-testid={`schedule-line-${entry.match.id}`}
                  data-tone={entry.tone}
                  data-mine={entry.mine ? "true" : undefined}
                  className={`tls-sched-line ${changedMatches.has(entry.id) ? "tls-changed-row" : ""}${entry.mine ? " tls-you tls-you--inset" : ""}`}
                >
                  <span className="tls-sched-line__time tabular-nums">
                    {entry.scheduledAt ? formatWhen(entry.scheduledAt) : "offen"}
                    {entry.forecast && <span className="block tls-type-small font-normal text-quiet">voraussichtlich</span>}
                  </span>
                  <span className="min-w-0">
                    {entry.heat ? (
                      <>
                        <span className="block tls-type-small font-semibold text-white">{entry.heat.name} · {entry.heat.count}</span>
                        <span className="tls-sched-name block tls-type-small text-white/70">{entry.sides.map((side) => side.label).join(", ")}</span>
                      </>
                    ) : (
                      <span className="tls-sched-name block tls-type-small text-white">
                        {entry.sides.map((side) => side.label).join(" gegen ")}
                      </span>
                    )}
                    <span className="flex min-w-0 items-center gap-2 tls-type-small text-white/45">
                      {entry.mine ? <span className="tls-you-tag" data-testid={`schedule-you-${entry.match.id}`}>{entry.mineLabel || "Du"}</span> : null}
                      <span className="tls-wrap">{[entry.groupLabel, entry.roundLabel].filter(Boolean).join(" · ")}</span>
                    </span>
                  </span>
                  <StatusLabel entry={entry} compact />
                </Link>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
    </>
  );
}

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, Link, useSearchParams } from "react-router-dom";
import { API, api, formatRequestError, resolveMediaUrl } from "@/lib/api";
import { parseLapTime, plausibilityText, showLapTime } from "@/lib/laptime";
import { PersonPicker } from "@/components/tls/PersonPicker";
import { useAuth } from "@/context/AuthContext";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { PublicLoadingState } from "@/components/tls/PublicLoadingState";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { PhaseBadge } from "@/components/tls/PhaseBadge";
import { LapTime, introOnce } from "@/components/tls/LapTime";
import { PrizeList } from "@/components/tls/PrizeList";
import { StreamEmbed } from "@/components/tls/StreamEmbed";
import { AuthFormAlert } from "@/components/tls/AuthFormFields";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { useCanonicalSlugRedirect, useSlugAlias } from "@/hooks/useCanonicalSlugRedirect";
import { Award, Tv, Trophy, Flag, Calendar, Trash2, FileDown, ChevronDown } from "lucide-react";
import { renderMarkdownLite } from "@/lib/markdownLite";
import { stripHeadingEmoji } from "@/lib/headingEmoji";
import { safeHttpUrl } from "@/lib/safeLink";
import { seoTextPreview } from "@/lib/textPreview";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useSubmissionGuard } from "@/hooks/useSubmissionGuard";
import { useConfirm, usePrompt } from "@/components/tls/ConfirmDialog";
import { toast } from "sonner";
import { ShareButton } from "@/components/tls/ShareButton";
import { FriendsAtEvent } from "@/components/tls/FriendsAtEvent";
import { tournamentIsOver } from "@/lib/afterEnd";
import { attemptsCell, participantKey } from "@/lib/fastLapEvent";
import { deltaText } from "@/lib/tvFastLap";
import { MOTION } from "@/lib/motion";
import { useLapBoardMotion } from "@/hooks/useLapBoardMotion";
import { PlatformSummary } from "@/components/tls/Crossplay";
import { platformLine, platformsOf } from "@/lib/platforms";
import { pageTitleClass } from "@/lib/longTitle";
import { nameWrapClass } from "@/lib/headName";
import { BreakableName } from "@/components/tls/BreakableName";

const PUBLIC_RESULT_STATUSES = new Set(["completed", "results_published", "archived"]);
// Nach „Ergebnisse veröffentlicht“ (#1584) ändert nur die Turnierleitung Zeiten - mit Begründung.
const LOCKED_STATUSES = new Set(["results_published", "archived"]);

function f1ResultQuery(values = {}) {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value) params.set(key, value);
  });
  const query = params.toString();
  return query ? `?${query}` : "";
}

export default function F1DetailPage() {
  const { slug } = useParams();
  const [searchParams] = useSearchParams();
  const accessToken = searchParams.get("access") || "";
  // Urkunde jetzt drucken (#1585): die Turnierleitung auch, solange die Challenge läuft.
  const { user, isTournamentLead } = useAuth();
  const [challenge, setChallenge] = useState(null);
  const [activeTrack, setActiveTrack] = useState(null);
  const [board, setBoard] = useState(null);
  const [championship, setChampionship] = useState(null);
  const [tab, setTab] = useState("track"); // track | championship
  const seoDescription = seoTextPreview(challenge?.description || challenge?.rules, "F1 Fast-Lap-Challenge von THE LION SQUAD mit Rangliste, Strecken und Gesamtwertung.");
  useDocumentTitle(challenge?.title || "Fast Lap", seoDescription, {
    image: challenge?.banner_url,
    canonical: challenge?.slug ? `${window.location.origin}/fastlap/${challenge.slug}` : undefined,
  });
  // Umbenannt (#2709): nach dem Tausch der Adresse lädt die Seite weiter mit dem angefragten Slug - kein zweites Laden.
  const { requestSlug, accepts } = useSlugAlias(slug);
  // Überholte Antworten (schon auf eine andere Challenge gewechselt) bleiben liegen.
  const latestRequest = useRef(requestSlug);
  useEffect(() => { latestRequest.current = requestSlug; }, [requestSlug]);
  const [loadedFor, setLoadedFor] = useState(null);
  useCanonicalSlugRedirect(slug, challenge?.slug, "/fastlap", "", { loadedFor, id: challenge?.id });

  const loadChallenge = useCallback(async () => {
    const accessConfig = { params: accessToken ? { access: accessToken } : undefined };
    const { data } = await api.get(`/f1/challenges/${requestSlug}`, accessConfig);
    // Der Alias lieferte eine andere Challenge (alter Slug neu vergeben): verwerfen, die Seite lädt über die Adresse.
    if (latestRequest.current !== requestSlug || !accepts(data)) return;
    setChallenge(data);
    setLoadedFor(requestSlug);
    setActiveTrack((current) => {
      if (current && data.tracks?.some((tr) => tr.id === current)) return current;
      return data.tracks?.[0]?.id || null;
    });
    if (data.is_championship) {
      const { data: cs } = await api.get(`/f1/challenges/${data.id}/championship`, accessConfig);
      setChampionship(cs);
    } else {
      setChampionship(null);
    }
  }, [requestSlug, accepts, accessToken]);

  useEffect(() => {
    loadChallenge();
  }, [loadChallenge]);

  useApiInvalidation(loadChallenge, ["f1"]);

  const loadBoard = useCallback(async () => {
    if (!challenge?.id || !activeTrack) return;
    const { data } = await api.get(`/f1/challenges/${challenge.id}/leaderboard`, {
      params: { track_id: activeTrack, ...(accessToken ? { access: accessToken } : {}) },
    });
    setBoard(data);
  }, [challenge?.id, activeTrack, accessToken]);

  useEffect(() => {
    loadBoard();
  }, [loadBoard]);

  useLiveRefresh(loadBoard, ["f1"], { fallbackMs: 10000 });

  // Bewegung bei neuen Zeiten (#1585): Zeile gleitet an ihren Platz, Zeit läuft kurz, Platz 1 leuchtet ruhig.
  const boardRef = useRef(null);
  const marks = useLapBoardMotion(board, boardRef);

  if (!challenge) return <PublicLayout><PublicLoadingState label="Lade Fast Lap" /></PublicLayout>;

  const showResultPdf = PUBLIC_RESULT_STATUSES.has(challenge.status);
  // Knöpfe nur, wo sie gebraucht werden (#1277): TV/Beamer und alle Urkunden nur für die Leitung der Fast Lap
  // (Zuteilung mit Zeit-Recht) und Konten mit dem Bereich Turniere; alle anderen bekommen „Downloads“.
  const isLead = Boolean(isTournamentLead || challenge.can_manage_times);
  const showCertificates = isLead && (showResultPdf || isTournamentLead);
  const maxAttempts = board?.max_attempts ?? null;
  const largestGap = Math.max(0, ...(board?.entries || []).map((entry) => Number(entry.gap_ms) || 0));

  return (
    <PublicLayout>
      <div className="relative border-b border-white/10 overflow-hidden bg-grid-dense">
        {challenge.banner_url && <img src={resolveMediaUrl(challenge.banner_url)} className="absolute inset-0 w-full h-full object-cover opacity-25" alt="" />}
        <div className="absolute inset-0 bg-gradient-to-b from-[#0A0A0A]/70 to-[#0A0A0A]" />
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14">
          <Breadcrumbs items={[{ label: "Start", to: "/" }, { label: "eSports", to: "/esports" }, { label: "Fast Lap", to: "/fastlap" }, { label: challenge.title }]} className="mb-3" />
          <Link to="/fastlap" className="tls-type-label text-[#29B6E8] hover:text-white">← Fast Lap Challenges</Link>
          <div className="mt-2 flex flex-wrap items-center gap-3 mb-3">
            <PhaseBadge phase={challenge.public_phase} status={challenge.status} size="lg" />
            {challenge.is_championship && <span className="tls-type-label text-honor border border-honor/40 px-2 py-1 rounded-sm">Meisterschaft</span>}
          </div>
          <div className="flex items-start justify-between gap-3">
            {/* Umbruch nur an Wortgrenzen, ein langer Titel eine Stufe kleiner - nie mitten im Wort (#1314). */}
            <h1 data-testid="f1-challenge-title" className={`tls-type-title leading-tight ${pageTitleClass(challenge.title)}`}>{challenge.title}</h1>
            {/* Teilen (#1154): oben rechts neben dem Titel, am Handy nur das Symbol. */}
            <ShareButton kind="fastlap" id={challenge.slug || challenge.id} title={challenge.title} detail="Fast Lap" start={challenge.start_date} end={challenge.end_date} compact className="shrink-0 mt-1" />
          </div>
          {challenge.description && <div className="mt-3 prose-cms" dangerouslySetInnerHTML={{ __html: renderMarkdownLite(stripHeadingEmoji(challenge.description)) }} />}
          {challenge.event && (
            <Link to={`/events/${challenge.event.slug || challenge.event.id}`} className="tls-btn tls-btn--secondary mt-4 inline-flex items-center gap-2 px-3 py-2 rounded-sm tls-type-label">
              <Calendar className="w-3.5 h-3.5" /> Teil von {challenge.event.name}
            </Link>
          )}
          {/* Aus dem Kasten wird ein Satz (#1277) - nur, wenn Mitglieder hier wirklich außer Wertung fahren. */}
          {challenge.block_club_member_results && challenge.allow_club_reference_times !== false && (
            <p data-testid="f1-reference-note" className="mt-4 tls-type-small text-white/60">Vereinsmitglieder fahren außer Wertung mit.</p>
          )}
          {isLead && (
            <div className="mt-6 flex flex-wrap gap-3" data-testid="f1-lead-tools">
              <Link to={`/display/f1/${challenge.id}${activeTrack ? `?track=${activeTrack}` : ""}`} target="_blank" data-testid="f1-tv-link" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-5 py-2.5 font-bold uppercase tracking-wider rounded-sm">
                <Tv className="w-4 h-4" /> TV / Beamer
              </Link>
              {showCertificates && (
                <a
                  href={`${API}/exports/f1/${challenge.slug || challenge.id}/certificates.pdf${f1ResultQuery({ track_id: activeTrack, access: accessToken })}`}
                  target="_blank"
                  rel="noreferrer"
                  data-testid="f1-certificates"
                  className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-5 py-2.5 font-bold uppercase tracking-wider rounded-sm"
                >
                  <Award className="w-4 h-4" /> {showResultPdf ? "Urkunden" : "Urkunden jetzt drucken"}
                </a>
              )}
              {showResultPdf && challenge.is_championship && (
                <a
                  href={`${API}/exports/f1/${challenge.slug || challenge.id}/championship-certificates.pdf${f1ResultQuery({ access: accessToken })}`}
                  target="_blank"
                  rel="noreferrer"
                  data-testid="f1-championship-certificates"
                  className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-5 py-2.5 font-bold uppercase tracking-wider rounded-sm"
                >
                  <Award className="w-4 h-4" /> Gesamtwertungs-Urkunden
                </a>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
        {/* Freunde bei der Fast Lap (#1188 Teil 2): „dabei“ heißt hier eine gültige Zeit - eine eigene Anmeldung gibt es nicht. */}
        <FriendsAtEvent user={user} path={`/f1/challenges/${challenge.slug || challenge.id}/friends`} scope="fastlap" over={tournamentIsOver(challenge)} accessToken={accessToken} />
        <FastLapConditions challenge={challenge} />
        {(challenge.has_live_stream || (challenge.twitch_enabled && challenge.twitch_channel)) && (
          <section data-testid="f1-stream"><StreamEmbed source={challenge} /></section>
        )}
        {(challenge.prize_places?.length > 0) && (
          <section>
            <h2 className="tls-type-section mb-3 flex items-center gap-2"><Trophy className="w-4 h-4 text-honor" /> Preise</h2>
            <PrizeList prizePlaces={challenge.prize_places} />
          </section>
        )}
        {challenge.is_championship && (
          <div className="flex gap-2 mb-6">
            <button
              data-testid="f1-tab-track"
              onClick={() => setTab("track")}
              className={`px-4 py-2 tls-type-label rounded-sm border transition ${tab === "track" ? "bg-[#29B6E8] text-black border-[#29B6E8]" : "text-white/70 border-white/10 hover:border-[#29B6E8]/40"}`}
            >
              Strecken-Rangliste
            </button>
            <button
              data-testid="f1-tab-championship"
              onClick={() => setTab("championship")}
              className={`px-4 py-2 tls-type-label rounded-sm border transition ${tab === "championship" ? "bg-[#29B6E8] text-black border-[#29B6E8]" : "text-white/70 border-white/10 hover:border-[#29B6E8]/40"}`}
            >
              Gesamtwertung
            </button>
          </div>
        )}

        {tab === "track" && (
          <div className="grid lg:grid-cols-4 gap-6">
            <aside>
              <div className="tls-type-label text-white/50 mb-3">Strecken</div>
              <div className="space-y-2">
                {challenge.tracks?.map((tr) => (
                  <button
                    key={tr.id}
                    data-testid={`f1-track-${tr.id}`}
                    onClick={() => setActiveTrack(tr.id)}
                    className={`w-full text-left p-3 border rounded-sm transition flex items-center gap-3 ${
                      activeTrack === tr.id ? "border-[#29B6E8] bg-[#29B6E8]/10" : "border-white/10 hover:border-[#29B6E8]/40"
                    }`}
                  >
                    {/* Das Streckenbild behält seine Breite, wenn ein langer Name umbricht (#1314). */}
                    {tr.image_url ? (
                      <img src={resolveMediaUrl(tr.image_url)} alt="" className="w-20 h-12 shrink-0 object-contain rounded-sm bg-black/40 border border-white/5" />
                    ) : (
                      <div className="w-20 h-12 shrink-0 rounded-sm bg-[#0A0A0A] border border-white/5" />
                    )}
                    <div className="min-w-0">
                      <div className="font-bold tls-wrap">{tr.name}</div>
                      <div className="tls-type-label text-white/50">{tr.country}</div>
                    </div>
                  </button>
                ))}
              </div>
            </aside>
            <div className="lg:col-span-3">
              {board?.track?.image_url ? (
                <div className="mb-5 rounded-sm overflow-hidden border border-white/10 bg-[#050505] aspect-[21/9] flex items-center justify-center">
                  <img src={resolveMediaUrl(board.track.image_url)} alt={board.track.name} className="w-full h-full object-contain" />
                </div>
              ) : null}
              {challenge.can_manage_times && activeTrack && (
                <InlineFastLapTimeEntry
                  challenge={challenge}
                  trackId={activeTrack}
                  currentUser={user}
                  onSaved={loadBoard}
                />
              )}
              <div className="border border-white/10 rounded-sm bg-[#121212] overflow-hidden relative">
                <div className="p-4 border-b border-white/10 flex items-center justify-between gap-3">
                  <h3 className="tls-type-card tls-wrap">{board?.track?.name || "—"}</h3>
                  <span className="shrink-0 tls-type-label text-white/50"><span className="tls-type-num">{board?.entries?.length || 0}</span> Fahrer</span>
                </div>
                {marks.best && (
                  <div key={marks.bestKey} className="tls-best-flash" role="status" data-testid="f1-best-flash">
                    <span className="tls-best-flash__kicker">Neue Bestzeit!</span>
                    {/* Am Handy steht der Name in einer eigenen Zeile unter „Neue Bestzeit!“ und der Zeit (#1314) -
                        sonst bliebe ihm ein Streifen von 84 px und er risse über fünf Zeilen. */}
                    <span className="order-last basis-full sm:order-none sm:basis-auto min-w-0 tls-wrap tls-wrap--name font-bold" data-testid="f1-best-flash-name">{marks.best.entry.display_name}</span>
                    <span className="tls-type-num text-honor">{showLapTime(marks.best.entry.time_str)}</span>
                    {marks.best.gapMs !== null && <span className="tls-type-num text-white/70">{deltaText(marks.best.gapMs)}</span>}
                  </div>
                )}
                <div className="tls-swipe pb-0">
                {/* Timing-Board (#1077): beim ersten Erscheinen zählen die Zeiten einmal hoch, Platz 1 bis 3 tragen einen
                    Strich in Gold, Silber und Bronze, beim Drüberfahren läuft ein Lichtstreif durch die Zeile. */}
                <table ref={boardRef} className="tls-lap-board w-full tls-type-small" data-intro={introOnce(board?.track?.id ? `fastlap:${challenge.id}:${board.track.id}` : "") ? "1" : undefined} data-testid="f1-board">
                  <thead className="bg-[#0A0A0A] tls-type-label text-white/50">
                    <tr>
                      <th className="text-left px-4 py-3 w-12">#</th>
                      <th className="text-left px-4 py-3">Fahrer</th>
                      <th className="text-right px-4 py-3 whitespace-nowrap">Beste Zeit</th>
                      <th className="hidden sm:table-cell text-right px-4 py-3">Abstand</th>
                      <th className="hidden sm:table-cell text-right px-4 py-3">Versuche</th>
                      {showCertificates && <th className="hidden sm:table-cell text-right px-4 py-3">Urkunde</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {board?.entries?.map((e) => {
                      const key = participantKey(e);
                      const chip = marks.chips.get(key);
                      const fresh = marks.fresh.has(key);
                      const record = fresh && marks.best?.userId === key;
                      const from = marks.fromMs.get(key);
                      // Ecken-Klammern (#1316): deine Zeit trägt Winkel, Fläche und „Du“.
                      const own = Boolean(user?.id) && (e.user_id === user.id || key === user.id);
                      return (
                      <tr key={key} data-flip-key={key} data-testid={`f1-row-${e.rank}`} data-mine={own ? "true" : undefined} className={`tls-lap-row ${e.rank <= 3 ? `tls-lap-row--p${e.rank} bg-[#29B6E8]/5` : ""} ${record ? "tls-lap-row--record" : fresh ? "tls-lap-row--fresh" : ""}${own ? " tls-you tls-you--inset" : ""}`}>
                        <td className={`px-4 py-3 tls-type-num ${e.rank === 1 ? "text-honor" : e.rank === 2 ? "text-white/80" : e.rank === 3 ? "text-[#CD7F32]" : "text-[#29B6E8]"}`}><span data-rank-digit className="inline-block">{e.rank}</span></td>
                        <td className="px-3 sm:px-4 py-3">
                          {/* Lange Namen (break-ui, #1314): der Name nimmt die ganze Spalte und bricht an Wortgrenzen um;
                              „Du“ und „Gast“ rutschen bei wenig Platz unter den Namen - nie mitten im Wort, nie „…“. */}
                          <span className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                            <span className={nameWrapClass(e.display_name)}><BreakableName>{e.display_name}</BreakableName></span>
                            {own && <span className="tls-you-tag" data-testid={`f1-you-${e.rank}`}>Du</span>}
                            {e.is_guest && <span className="shrink-0 tls-type-label text-quiet border border-white/20 rounded-sm px-1" title="Gast ohne Konto - nicht in Jahreswertung, Erfolgen und Gewinnen">Gast</span>}
                          </span>
                          {/* Am Handy stehen die Versuche unter dem Namen - Abstand, Versuche und Urkunde haben dort keine Spalte. */}
                          <span className="sm:hidden block tls-type-small tls-type-num text-white/45">{attemptsCell(e.attempts, maxAttempts)} Versuche</span>
                          {chip && <span className={`tls-lap-chip-web ${chip.kind === "best" ? "tls-lap-chip-web--best" : ""}`} data-testid={`f1-chip-${key}`}>{chip.text}</span>}
                        </td>
                        <td className="px-4 py-3 text-right tls-type-card tls-type-num text-white">
                          <span className="inline-flex items-center gap-1.5">
                            <LapTime key={`${key}:${e.time_str}`} value={e.time_str} play={from !== undefined || introOnce(board?.track?.id ? `fastlap:${challenge.id}:${board.track.id}` : "")} from={from} duration={from !== undefined ? MOTION.slow * 2 : undefined} data-testid={`f1-time-${e.rank}`} />
                            {e.penalty_seconds > 0 && (
                              <span
                                title={`+${e.penalty_seconds}s Strafzeit · ${e.penalty_note || "ohne Begründung"}`}
                                data-testid={`f1-penalty-${key}`}
                                className="inline-flex items-center gap-1 tls-type-small font-bold text-warn bg-warn/10 px-1.5 py-0.5 rounded-sm"
                              >
                                +{e.penalty_seconds}s ⓘ
                              </span>
                            )}
                          </span>
                          {e.penalty_note && (
                            <div className="tls-type-small font-normal text-warn/80 italic mt-0.5 text-right max-w-[260px] ml-auto">
                              „{e.penalty_note}"
                            </div>
                          )}
                        </td>
                        <td className="hidden sm:table-cell px-4 py-3 text-right text-white/60 tabular-nums whitespace-nowrap">
                          {showLapTime(e.gap_str) || "—"}
                          {/* Abstand als Balken (#1349): wächst beim ersten Auftritt, passt sich bei neuer Bestzeit weich an. */}
                          {largestGap > 0 && e.rank > 1 && (
                            <span className="tls-gap-track" aria-hidden="true"><span className="tls-gap-bar" style={{ transform: `scaleX(${Math.max(0.02, (Number(e.gap_ms) || 0) / largestGap)})` }} /></span>
                          )}
                        </td>
                        <td className="hidden sm:table-cell px-4 py-3 text-right text-white/50 tabular-nums whitespace-nowrap" data-testid={`f1-attempts-${e.rank}`}>{attemptsCell(e.attempts, maxAttempts)}</td>
                        {showCertificates && (
                          <td className="hidden sm:table-cell px-4 py-3 text-right">
                            {e.rank <= 4 ? (
                              <a href={`${API}/exports/f1/${challenge.slug || challenge.id}/certificates/${encodeURIComponent(key)}.pdf${f1ResultQuery({ track_id: activeTrack, access: accessToken })}`} target="_blank" rel="noreferrer" data-testid={`f1-certificate-${e.rank}`} className="inline-flex items-center gap-1.5 tls-type-label text-honor hover:text-white">
                                <Award className="w-3 h-3" /> {showResultPdf ? "PDF" : "Drucken"}
                              </a>
                            ) : <span className="text-white/25">—</span>}
                          </td>
                        )}
                      </tr>
                      );
                    })}
                    {(!board || board.entries?.length === 0) && <tr><td colSpan={showCertificates ? 6 : 5} className="text-center py-10 text-white/40">Noch keine Zeiten</td></tr>}
                  </tbody>
                </table>
                </div>
              </div>
              <ClubReferenceTimes entries={board?.club_reference_entries || []} />
            </div>
          </div>
        )}

        {tab === "championship" && championship && (
          <div className="border border-white/10 rounded-sm bg-[#121212] overflow-hidden">
            <div className="p-4 border-b border-white/10 flex items-center gap-2">
              <Trophy className="w-4 h-4 text-honor" />
              <h3 className="tls-type-card">Gesamtwertung der Meisterschaft</h3>
            </div>
            <table className="w-full tls-type-small">
              <thead className="bg-[#0A0A0A] tls-type-label text-white/50">
                <tr>
                  <th className="text-left px-4 py-3 w-12">#</th>
                  <th className="text-left px-4 py-3">Fahrer</th>
                  <th className="text-right px-4 py-3">Siege</th>
                  <th className="text-right px-4 py-3">Rennen</th>
                  <th className="text-right px-4 py-3 tls-type-num">Punkte</th>
                  {showResultPdf && isLead && <th className="text-right px-4 py-3">Urkunde</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {championship.standings.map((s) => (
                  <tr key={s.user_id} data-testid={`f1-championship-row-${s.user_id}`} data-mine={user?.id && s.user_id === user.id ? "true" : undefined} className={`${s.rank <= 3 ? "bg-honor/5" : ""}${user?.id && s.user_id === user.id ? " tls-you tls-you--inset" : ""}`}>
                    <td className={`px-4 py-3 tls-type-num ${s.rank === 1 ? "text-honor" : s.rank === 2 ? "text-white/80" : s.rank === 3 ? "text-[#CD7F32]" : "text-[#29B6E8]"}`}>{s.rank}</td>
                    <td className="px-4 py-3 text-white">
                      <span className="flex items-center gap-2 min-w-0">
                        <span className="min-w-0 break-words">{s.display_name}</span>
                        {user?.id && s.user_id === user.id ? <span className="tls-you-tag">Du</span> : null}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">{s.wins}</td>
                    <td className="px-4 py-3 text-right">{s.races}</td>
                    <td className="px-4 py-3 text-right tls-type-card tls-type-num text-[#29B6E8]">{s.points}</td>
                    {showResultPdf && isLead && (
                      <td className="px-4 py-3 text-right">
                        {s.rank <= 4 ? (
                          <a href={`${API}/exports/f1/${challenge.slug || challenge.id}/championship-certificates/${s.user_id}.pdf${f1ResultQuery({ access: accessToken })}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 tls-type-label text-honor hover:text-white">
                            <Award className="w-3 h-3" /> PDF
                          </a>
                        ) : <span className="text-white/25">—</span>}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {showResultPdf && (
          <FastLapDownloads
            challenge={challenge}
            activeTrack={activeTrack}
            accessToken={accessToken}
            user={user}
            board={board}
            championship={championship}
          />
        )}
      </div>
    </PublicLayout>
  );
}

// Bedingungen (#2130): was die Turnierleitung für vergleichbare Zeiten festgelegt hat - nur, was ausgefüllt ist.
const CONDITION_FIELDS = [["vehicle", "Fahrzeug"], ["weather", "Wetter"], ["assists_allowed", "Fahrhilfen"], ["controller_type", "Controller"], ["platform", "Plattform"]];

function FastLapConditions({ challenge }) {
  // Plattformen (#2679): mehrere kurz („PC · PS5 · Xbox Series“), dazu das Schild „Crossplay“.
  const platforms = platformsOf(challenge);
  const rows = CONDITION_FIELDS
    .map(([key, label]) => [key, label, key === "platform" ? platformLine(platforms) : String(challenge[key] || "").trim()])
    .filter(([, , value]) => value);
  if (!rows.length) return null;
  return (
    <section data-testid="f1-conditions" className="border border-white/10 rounded-sm bg-[#121212] p-4 sm:p-5">
      <h2 className="tls-type-section mb-3 flex items-center gap-2"><Flag className="w-4 h-4 text-[#29B6E8]" /> Bedingungen</h2>
      <dl className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-x-4 gap-y-3">
        {rows.map(([key, label, value]) => (
          <div key={key} className="min-w-0">
            <dt className="tls-type-label text-white/45">{label}</dt>
            <dd className="mt-0.5 tls-type-small text-white break-words" data-testid={`f1-condition-${key}`}>
              {key === "platform" ? <PlatformSummary platforms={platforms} testId="f1-platform" /> : value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

const DOWNLOAD_LINK = "tls-btn tls-btn--secondary inline-flex items-center gap-2 px-3 py-2 tls-type-label rounded-sm";

/**
 * „Downloads“ (#1277): für alle erst mit Ergebnissen - Ergebnis-PDF, bei einer Meisterschaft die Gesamtwertung, angemeldet
 * die eigene Urkunde (Urkunden gibt es für die ersten vier Plätze). Am Handy eine aufklappbare Zeile, ab sm offen.
 */
function FastLapDownloads({ challenge, activeTrack, accessToken, user, board, championship }) {
  const [open, setOpen] = useState(false);
  const base = `${API}/exports/f1/${challenge.slug || challenge.id}`;
  const ownKey = user?.id || "";
  const ownEntry = ownKey ? (board?.entries || []).find((entry) => participantKey(entry) === ownKey && entry.rank <= 4) : null;
  const ownStanding = ownKey && challenge.is_championship
    ? (championship?.standings || []).find((row) => row.user_id === ownKey && row.rank <= 4)
    : null;
  return (
    <section data-testid="f1-downloads" className="border border-white/10 rounded-sm bg-[#121212]">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls="f1-downloads-list"
        data-testid="f1-downloads-toggle"
        className="sm:hidden w-full flex items-center justify-between gap-3 px-4 py-3 tls-type-label text-white/70"
      >
        Downloads
        <ChevronDown className={`w-4 h-4 transition-transform duration-fast ${open ? "rotate-180" : ""}`} aria-hidden="true" />
      </button>
      <div className="hidden sm:block px-4 pt-3 tls-type-label text-white/50">Downloads</div>
      <div id="f1-downloads-list" className={`${open ? "flex" : "hidden"} sm:flex flex-wrap gap-2 px-4 pb-4 pt-1 sm:pt-3`}>
        <a href={`${base}/leaderboard.pdf${f1ResultQuery({ track_id: activeTrack, access: accessToken })}`} target="_blank" rel="noreferrer" data-testid="f1-result-pdf" className={DOWNLOAD_LINK}>
          <FileDown className="w-3.5 h-3.5" /> Ergebnis-PDF
        </a>
        {ownEntry && (
          <a href={`${base}/certificates/${encodeURIComponent(ownKey)}.pdf${f1ResultQuery({ track_id: activeTrack, access: accessToken })}`} target="_blank" rel="noreferrer" data-testid="f1-own-certificate" className={DOWNLOAD_LINK}>
            <Award className="w-3.5 h-3.5" /> Meine Urkunde
          </a>
        )}
        {challenge.is_championship && (
          <a href={`${base}/championship.pdf${f1ResultQuery({ access: accessToken })}`} target="_blank" rel="noreferrer" data-testid="f1-championship-pdf" className={DOWNLOAD_LINK}>
            <Trophy className="w-3.5 h-3.5" /> Gesamtwertung-PDF
          </a>
        )}
        {ownStanding && (
          <a href={`${base}/championship-certificates/${encodeURIComponent(ownKey)}.pdf${f1ResultQuery({ access: accessToken })}`} target="_blank" rel="noreferrer" data-testid="f1-own-championship-certificate" className={DOWNLOAD_LINK}>
            <Award className="w-3.5 h-3.5" /> Meine Gesamtwertungs-Urkunde
          </a>
        )}
      </div>
    </section>
  );
}

function InlineFastLapTimeEntry({ challenge, trackId, currentUser, onSaved }) {
  const confirm = useConfirm();
  const prompt = usePrompt();
  const { isTournamentLead } = useAuth();
  // Fahrer aus der Personensuche (#1584) - nicht mehr die ganze Kontoliste.
  const [driver, setDriver] = useState(null);
  const [times, setTimes] = useState([]);
  const [form, setForm] = useState({ time_str: "", penalty_seconds: 0, proof_url: "", admin_note: "", score_scope: "official" });
  const { submitting: saving, submitOnce } = useSubmissionGuard();
  const [actionError, setActionError] = useState("");
  const set = (key, value) => { setForm((current) => ({ ...current, [key]: value })); setActionError(""); };

  const failAction = (message) => {
    setActionError(message);
    toast.error(message);
  };

  const loadTimes = useCallback(async () => {
    if (!challenge?.id || !trackId) return;
    try {
      const { data } = await api.get(`/f1/challenges/${challenge.id}/times?track_id=${trackId}`);
      setTimes((data || []).slice(0, 25));
    } catch {
      setTimes([]);
    }
  }, [challenge?.id, trackId]);

  useEffect(() => {
    loadTimes();
  }, [loadTimes]);

  useApiInvalidation(loadTimes, ["f1"]);

  const forceReferenceScope = !!challenge?.block_club_member_results && !!driver?.is_club_member;
  const locked = LOCKED_STATUSES.has(challenge?.status);
  const track = (challenge?.tracks || []).find((item) => item.id === trackId) || null;

  // Nach der Veröffentlichung (#1584): ohne Begründung keine Änderung. null heißt abgebrochen.
  const changeReason = async (what) => {
    if (!locked) return {};
    const reason = await prompt({
      title: "Begründung nötig",
      description: `Die Ergebnisse sind veröffentlicht. ${what} geht nur mit Begründung (mind. 10 Zeichen) - sie steht im Protokoll.`,
      placeholder: "z. B. Zeitnahme-Fehler laut Video",
      confirmLabel: "Mit Begründung speichern",
      required: true,
    });
    const text = typeof reason === "string" ? reason.trim() : "";
    return text ? { change_reason: text } : null;
  };

  useEffect(() => {
    if (forceReferenceScope && form.score_scope !== "club_reference") {
      setForm((current) => ({ ...current, score_scope: "club_reference" }));
    }
  }, [forceReferenceScope, form.score_scope]);

  const submit = async (event) => {
    event.preventDefault();
    if (!driver) {
      failAction("Bitte zuerst den Fahrer suchen und wählen.");
      return;
    }
    const ms = parseLapTime(form.time_str);
    if (!ms) {
      failAction("Ungültiges Zeitformat. Beispiel: 1:24.587 oder 1:24,587");
      return;
    }
    const penalty = Number(form.penalty_seconds) || 0;
    if (penalty > 0 && (form.admin_note || "").trim().length < 5) {
      failAction("Bei Strafzeit ist eine Begründung Pflicht.");
      return;
    }
    setActionError("");
    // Unplausible Zeit (#1584): erst fragen, dann mit Bestätigung schicken.
    const question = plausibilityText(ms, track);
    if (question && !await confirm({ title: "Zeit prüfen", description: question, confirmLabel: "Trotzdem speichern", tone: "info" })) return;
    const reason = await changeReason("Eine Zeit nachtragen");
    if (!reason) return;
    const attempt = await submitOnce(async () => {
      const { data: saved } = await api.post(`/f1/challenges/${challenge.id}/times`, {
        ...(question ? { confirm_implausible: true } : {}),
        ...reason,
        user_id: driver.id,
        track_id: trackId,
        time_ms: ms,
        penalty_seconds: penalty,
        proof_url: form.proof_url || null,
        admin_note: form.admin_note?.trim() || null,
        score_scope: form.score_scope || "official",
      });
      toast.success("Zeit eingetragen.");
      if (saved?.resync_warning) toast.warning(saved.resync_warning);
      setForm((current) => ({ ...current, time_str: "", penalty_seconds: 0, proof_url: "", admin_note: "" }));
      await loadTimes();
      onSaved();
    });
    if (attempt.started && attempt.error) {
      failAction(formatRequestError(attempt.error, "Zeit konnte nicht eingetragen werden."));
    }
  };

  const deleteTime = async (time) => {
    setActionError("");
    const attempt = await submitOnce(async () => {
      if (locked) {
        const reason = await changeReason("Eine Zeit löschen");
        if (!reason) return;
        const { data } = await api.delete(`/f1/times/${time.id}`, { data: reason });
        if (data?.resync_warning) toast.warning(data.resync_warning);
      } else {
        const ok = await confirm({
          title: "Zeit löschen?",
          description: `${time.user?.display_name || time.user?.username || "Fahrer"} - ${time.time_str} wird aus der Challenge entfernt.`,
          confirmLabel: "Zeit löschen",
          tone: "danger",
        });
        if (!ok) return;
        await api.delete(`/f1/times/${time.id}`);
      }
      toast.success("Zeit gelöscht.");
      await loadTimes();
      onSaved();
    });
    if (attempt.started && attempt.error) {
      failAction(formatRequestError(attempt.error, "Zeit konnte nicht gelöscht werden."));
    }
  };

  if (locked && !isTournamentLead) {
    return (
      <div data-testid="fastlap-locked" className="mb-5 border border-warn/30 bg-warn/5 rounded-sm p-4 tls-type-small text-white/75">
        Die Ergebnisse sind veröffentlicht. Zeiten ändert jetzt nur noch die Turnierleitung, mit Begründung.
      </div>
    );
  }

  return (
    <div className="mb-5 border border-[#29B6E8]/25 bg-[#29B6E8]/5 rounded-sm p-4">
      <form onSubmit={submit}>
        <div className="flex items-center justify-between gap-3 mb-3">
          <div>
            <div className="tls-type-label text-[#29B6E8]">Zeit erfassen</div>
            <div className="tls-type-small text-white/45 mt-1">Direkt für Zeitnehmer, Schiedsrichter und Organisation.</div>
          </div>
          {/* Am Simulator (#1585): Ziffernblock, Gäste und „Am Start / Als Nächstes“ stehen in der Verwaltung. */}
          <div className="flex items-center gap-3 shrink-0">
            {currentUser && <div className="hidden sm:block tls-type-small text-quiet">{currentUser.display_name || currentUser.username}</div>}
            <Link to={`/admin/f1/${challenge.id}#vor-ort`} data-testid="fastlap-quick-link" className="tls-btn tls-btn--quiet px-3 py-1.5 rounded-sm tls-type-label">Schnelleingabe</Link>
          </div>
        </div>
        <div className="grid md:grid-cols-[minmax(12rem,1fr)_9rem_11rem_8rem_auto] gap-2 items-end">
          <PersonPicker purpose="fastlap" contextId={challenge.id} value={driver} onChange={(person) => { setDriver(person); setActionError(""); }} label="Fahrer" placeholder="Fahrer suchen …" testId="fastlap-user" />
          <label className="block">
            <span className="block tls-type-label text-white/60 mb-1">Zeit</span>
            <input value={form.time_str} onChange={(e) => set("time_str", e.target.value)} required placeholder="1:24.587" inputMode="decimal" data-testid="fastlap-time" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm font-display tabular-nums" />
          </label>
          <label className="block">
            <span className="block tls-type-label text-white/60 mb-1">Wertung</span>
            <select value={form.score_scope} onChange={(e) => set("score_scope", e.target.value)} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm">
              <option value="official" disabled={forceReferenceScope}>Offiziell</option>
              <option value="club_reference">Referenz</option>
            </select>
          </label>
          <label className="block">
            <span className="block tls-type-label text-white/60 mb-1">Strafe</span>
            <input type="number" step="0.1" value={form.penalty_seconds} onChange={(e) => set("penalty_seconds", e.target.value)} data-testid="fastlap-penalty" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm" />
          </label>
          <button disabled={saving} data-testid="fastlap-submit" className="tls-btn tls-btn--primary px-4 py-2 font-bold uppercase tracking-wider rounded-sm tls-type-small disabled:opacity-50">Speichern</button>
        </div>
        <div className="mt-2 grid md:grid-cols-2 gap-2">
          <input value={form.proof_url} onChange={(e) => set("proof_url", e.target.value)} placeholder="Nachweis-Link (optional)" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" />
          <input value={form.admin_note} onChange={(e) => set("admin_note", e.target.value)} placeholder={Number(form.penalty_seconds) > 0 ? "Begründung für Strafe" : "Notiz optional"} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" />
        </div>
        {forceReferenceScope && <div className="mt-2 tls-type-small text-honor">Vereinsmitglied: nur Referenzzeit möglich.</div>}
        {actionError && <div className="mt-3"><AuthFormAlert id="fastlap-action-error">{actionError}</AuthFormAlert></div>}
      </form>

      <div className="mt-4 border-t border-white/10 pt-3">
        <div className="mb-2 flex items-center justify-between gap-3">
          <div className="tls-type-label text-white/55">Letzte Zeiten</div>
          <div className="tls-type-label text-quiet">{times.length} Einträge</div>
        </div>
        <div className="grid md:grid-cols-2 gap-2">
          {times.slice(0, 8).map((time) => (
            <div key={time.id} className={`border rounded-sm px-3 py-2 flex items-center justify-between gap-3 ${time.is_invalid ? "border-warn/35 bg-warn/5" : "border-white/10 bg-[#0A0A0A]/70"}`}>
              <div className="min-w-0">
                <div className="font-bold tls-type-small tls-wrap tls-wrap--name">{time.user?.display_name || time.user?.username || "Unbekannt"}</div>
                <div className="mt-0.5 flex flex-wrap items-center gap-2 tls-type-label text-quiet">
                  <span>#{time.attempt_number || "-"}</span>
                  {(time.score_scope || "official") === "club_reference" && <span className="text-honor">Referenz</span>}
                  {time.penalty_seconds > 0 && <span className="text-warn">+{time.penalty_seconds}s</span>}
                  {safeHttpUrl(time.proof_url) && <a href={safeHttpUrl(time.proof_url)} target="_blank" rel="noreferrer" className="text-[#29B6E8] hover:underline">Nachweis</a>}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className={`tls-type-num ${time.is_invalid ? "line-through text-white/40" : "text-white"}`}>{showLapTime(time.time_str)}</span>
                <button
                  type="button"
                  onClick={() => deleteTime(time)}
                  disabled={saving}
                  className="p-1.5 text-white/45 hover:text-live disabled:opacity-40"
                  title="Zeit löschen"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
          {times.length === 0 && <div className="md:col-span-2 text-center py-5 tls-type-small text-quiet border border-dashed border-white/10 rounded-sm">Noch keine Zeiten auf dieser Strecke.</div>}
        </div>
      </div>
    </div>
  );
}

function ClubReferenceTimes({ entries }) {
  if (!entries?.length) return null;
  return (
    <div className="mt-4 border border-honor/20 bg-honor/5 rounded-sm p-4">
      <div className="flex items-center justify-between gap-3 mb-3">
        <div>
          <div className="tls-type-label text-honor">Vereins-Referenz</div>
          <div className="tls-type-small text-white/50 mt-0.5">Top 3 außer Wertung als Zielzeit zum Schlagen.</div>
        </div>
        <Flag className="w-4 h-4 text-honor" />
      </div>
      <div className="grid sm:grid-cols-3 gap-2">
        {entries.map((entry) => (
          <div key={participantKey(entry)} className="border border-white/10 bg-[#0A0A0A]/60 rounded-sm px-3 py-2">
            <div className="flex items-center justify-between gap-2">
              <span className="tls-type-small tls-type-num text-honor">#{entry.rank}</span>
              <span className="tls-type-num text-white">{showLapTime(entry.time_str)}</span>
            </div>
            <div className={`mt-1 tls-type-small font-bold ${nameWrapClass(entry.display_name)}`}><BreakableName>{entry.display_name}</BreakableName></div>
            <div className="tls-type-label text-quiet">{entry.attempts} Versuche</div>
          </div>
        ))}
      </div>
    </div>
  );
}

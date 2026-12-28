import { useEffect, useMemo, useRef, useState } from "react";
import { X } from "lucide-react";
import { toast } from "sonner";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { api, formatApiError } from "@/lib/api";
import { HEAT_MODES, HEAT_MODE_KEY, initialState, inputKind, resultSentence, resultsFor, tapGame } from "@/lib/resultEntry";
import { BestOfInput, OrderInput, PointsInput, ScoreInput, WinnerInput } from "@/components/tls/results/ResultInputs";
import { GameEditor, ParticipantsPicker } from "@/components/tls/league/LeagueReportForm";
import { sidesInSlotOrder } from "@/components/tls/league/leagueGames";
import { autoLineup, changeStaffGame, isSeries, rememberGames, seriesSentence, settleStaffGames, staffListsStart, staffPayload, staffProblem, staffStart } from "@/components/tls/league/leagueGames";
import { leagueTerms } from "@/lib/leagueParticipants";

// Das eine Ergebnis-Fenster (#1156, #1370): Turnierleitung am Handy, Matchplan, Stationen und Matchseite öffnen es -
// dieselben Felder, dieselben Wörter („Nicht erschienen“, „Aufgegeben“), derselbe Satz vor dem Speichern und danach
// dasselbe „Rückgängig“. Am Handy und Tablet ein Blatt von unten, am PC ein Fenster in der Mitte.
//
// Gespeichert wird immer über POST /matches/{id}/result mit `hold: true`: der Server hält das Ergebnis 10 Sekunden
// zurück. Ein fertiges Ergebnis zu ändern ist eine Korrektur - mit Grund, der im Protokoll steht.

function readHeatMode() {
  try {
    return window.localStorage.getItem(HEAT_MODE_KEY) === "points" ? "points" : "order";
  } catch {
    return "order";
  }
}

function rememberHeatMode(mode) {
  try {
    window.localStorage.setItem(HEAT_MODE_KEY, mode);
  } catch {
    // Ohne Speicher gilt beim nächsten Mal wieder „Reihenfolge“.
  }
}

export function ResultWindow({ entry, league = null, onClose, onSaved, testId = "result-window", decisionReason = "" }) {
  // Liga-Verfahren (#1619, E.2): Das Ergebnis entscheidet ein offenes Verfahren mit - die Begründung der Entscheidung kommt von der
  // Karte des Verfahrens und geht als Grund mit, auch wenn noch kein Ergebnis feststand.
  const deciding = Boolean(decisionReason);
  // Inzwischen eingetragen (#2124, TP9): kam jemand zuvor, bietet das Fenster an, als Korrektur zu speichern.
  const [forceCorrection, setForceCorrection] = useState(false);
  const [offerCorrection, setOfferCorrection] = useState(false);
  const correcting = Boolean(entry?.has_result) || forceCorrection;
  const [heatMode, setHeatMode] = useState(readHeatMode);
  const [state, setState] = useState(() => initialState(entry));
  // Liga (#1650): je Map Modus, Map, Sieger, Punkte und die Aufstellungen beider Seiten statt Plus/Minus.
  const mapsPossible = Boolean(league?.sides?.length === 2 && league?.pool);
  // „Ohne Maps“: nicht erschienen, aufgegeben oder ein Stand ohne gespielte Maps - die gewohnten Eingaben (#1650).
  const [skipMaps, setSkipMaps] = useState(false);
  const withMaps = mapsPossible && !skipMaps;
  const [mapGames, setMapGames] = useState(() => (mapsPossible ? staffStart(league) : []));
  // Teilnehmerlisten (#2204): einmal je Spiel statt je Map, je Seite freiwillig.
  const [mapLists, setMapLists] = useState(() => staffListsStart(league));
  const [reason, setReason] = useState(decisionReason);
  // Befangen (#2203): Der Superadmin darf als Notausnahme, mit Grund im Protokoll. Der Server prüft das selbst.
  const [conflictReason, setConflictReason] = useState("");
  // Ergebnisregel übergehen (C.3, #1617): die Liga-Leitung mit „Ergebnisse“, mit Grund im Protokoll - nie Best of, Pool oder
  // Aufstellung. Im eigenen Spiel entscheidet eine zweite Person (Befangenheit wie oben).
  const [ruleOverride, setRuleOverride] = useState("");
  const overriding = Boolean(league?.can_override_rules) && ruleOverride.trim().length >= 5;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // Tastatur (#2412): Fokus aufs Fenster, Tab bleibt darin, Escape schließt, die Seite dahinter ist gesperrt.
  const panelRef = useModalBehavior(Boolean(entry), () => onClose?.(), { focusContainer: true });
  // Gedächtnis je Map (#2334): Ein Zwischenstand beim Tippen der Punkte kann die Serie kurz entscheiden - die Maps danach
  // kommen mit ihren Angaben zurück, sobald sie wieder offen ist. Je Spiel neu.
  const mapMemory = useRef({ entryId: entry?.id, games: {} });
  const changeMap = (position, next) => {
    if (mapMemory.current.entryId !== entry?.id) mapMemory.current = { entryId: entry?.id, games: {} };
    // Auch gemerkte, gerade ausgeblendete Maps ziehen bei einer Aufstellung mit - sonst kämen sie mit der alten zurück.
    const all = Object.values(rememberGames(mapMemory.current.games, mapGames)).sort((a, b) => a.position - b.position);
    const changedAll = changeStaffGame(all, position, next);
    mapMemory.current.games = rememberGames({}, changedAll);
    const changed = changedAll.filter((row) => mapGames.some((shown) => shown.position === row.position));
    setMapGames(settleStaffGames(changed, league, mapMemory.current.games));
  };
  const kind = withMaps ? "maps" : inputKind(entry, heatMode);
  const outcome = useMemo(() => {
    if (!withMaps) return resultsFor(entry, kind, state);
    const problem = staffProblem(mapGames, league, mapLists, { skipRules: overriding });
    return problem ? { error: problem } : staffPayload(mapGames, league, mapLists);
  }, [entry, kind, state, withMaps, mapGames, mapLists, league, overriding]);
  const sentence = withMaps ? (outcome.results ? seriesSentence(mapGames, league) : "")
    : outcome.results ? resultSentence(entry, outcome.results) : "";

  // Ein anderes Spiel beginnt leer. Abgeleitet beim Rendern statt in einem Effekt: der Effekt lief auch beim ersten
  // Aufbau und konnte, wenn er spät kam, die ersten Tipps auf Plus und Minus wieder wegwischen (aus 3:1 wurde 2:1).
  const [seenEntryId, setSeenEntryId] = useState(entry?.id);
  if (seenEntryId !== entry?.id) {
    setSeenEntryId(entry?.id);
    setState(initialState(entry));
    setMapGames(mapsPossible ? staffStart(league) : []);
    setMapLists(staffListsStart(league));
    setSkipMaps(false);
    setReason("");
    setError("");
    setForceCorrection(false);
    setOfferCorrection(false);
  }

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, []);

  if (!entry) return null;

  const chooseHeatMode = (mode) => {
    setHeatMode(mode);
    rememberHeatMode(mode);
  };

  const save = async () => {
    if (outcome.error) {
      setError(outcome.error);
      return;
    }
    if (deciding && reason.trim().length < 10) {
      setError("Bitte die Entscheidung in mindestens zehn Zeichen begründen.");
      return;
    }
    if (correcting && reason.trim().length < 5) {
      setError("Bitte kurz den Grund der Korrektur angeben (mindestens 5 Zeichen).");
      return;
    }
    if (entry.conflict_override && conflictReason.trim().length < 5) {
      setError("Du bist an diesem Spiel selbst beteiligt: Bitte den Grund der Notausnahme angeben (mindestens 5 Zeichen).");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post(`/matches/${entry.id}/result${correcting ? "?force=true" : ""}`, {
        ...(entry.conflict_override ? { conflict_reason: conflictReason.trim() } : {}),
        results: outcome.results,
        ...(withMaps ? { games: outcome.games } : {}),
        ...(withMaps && overriding ? { rule_override_reason: ruleOverride.trim() } : {}),
        hold: true,
        reason: correcting || deciding ? reason.trim() : null,
      });
      onSaved?.({ matchId: entry.id, hold: data?.hold || null, sentence, ...(entry.conflict_override ? { conflictReason: conflictReason.trim() } : {}) });
      // Hinweis des Servers zur Korrektur, etwa „Runde 3 ist schon gepaart – nach dem alten Ergebnis“ (#1559).
      if (data?.notice) toast.warning(data.notice, { duration: 12000 });
      onClose?.();
    } catch (err) {
      if (!correcting && err.response?.status === 409 && await resultArrived(entry.id)) {
        setOfferCorrection(true);
        return;
      }
      setError(formatApiError(err.response?.data?.detail) || "Ergebnis konnte nicht gespeichert werden.");
    } finally {
      setBusy(false);
    }
  };

  const meta = [entry.label, entry.station_text, entry.kind === "duel" && Number(entry.best_of) > 1 ? `Best of ${entry.best_of}` : null].filter(Boolean).join(" · ");

  return (
    <div
      role="presentation"
      className="fixed inset-0 z-50 flex items-end xl:items-center justify-center bg-black/70 backdrop-blur-sm"
      onMouseDown={(event) => { if (event.target === event.currentTarget) onClose?.(); }}
      data-testid={`${testId}-backdrop`}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={correcting ? "Ergebnis korrigieren" : "Ergebnis eintragen"}
        data-testid={testId}
        data-kind={kind}
        className="w-full xl:max-w-xl max-h-[92vh] overflow-y-auto rounded-t-xl xl:rounded-xl border border-white/10 bg-[#0F0F10] shadow-2xl shadow-black/60 outline-none"
      >
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-white/10 bg-[#0F0F10] px-4 py-3">
          <div className="min-w-0">
            <div className="tls-type-label text-brand tls-wrap" data-testid="result-window-meta">{meta}</div>
            <h2 className="tls-type-section">{correcting ? "Ergebnis korrigieren" : "Ergebnis eintragen"}</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Schließen" className="shrink-0 p-2 text-white/50 hover:text-white" data-testid={`${testId}-close`}>
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="space-y-4 px-4 py-4">
          {entry.kind !== "duel" && entry.ranking_mode !== "time" ? (
            <div className="grid grid-cols-2 gap-1 rounded-sm border border-white/10 bg-white/5 p-1" role="group" aria-label="Eingabe bei Läufen" data-testid="result-heat-mode">
              {HEAT_MODES.map(([mode, label]) => (
                <button key={mode} type="button" aria-pressed={heatMode === mode} onClick={() => chooseHeatMode(mode)} className={`min-h-[40px] rounded-sm tls-type-label ${heatMode === mode ? "bg-brand text-black" : "text-white/60"}`} data-testid={`result-heat-mode-${mode}`}>
                  {mode === "order" ? "Reihenfolge antippen" : `${label} eintragen`}
                </button>
              ))}
            </div>
          ) : null}

          {mapsPossible ? (
            <div className="grid grid-cols-2 gap-1 rounded-sm border border-white/10 bg-white/5 p-1" role="group" aria-label="Eingabe bei Liga-Spielen" data-testid="result-maps-mode">
              {[[false, "Mit Maps"], [true, "Ohne Maps"]].map(([skip, label]) => (
                <button key={label} type="button" aria-pressed={skipMaps === skip} onClick={() => { setSkipMaps(skip); setError(""); }}
                  className={`min-h-[40px] rounded-sm tls-type-label ${skipMaps === skip ? "bg-brand text-black" : "text-white/60"}`}
                  data-testid={`result-maps-${skip ? "off" : "on"}`}>
                  {label}
                </button>
              ))}
            </div>
          ) : null}
          {mapsPossible && skipMaps ? (
            <p className="tls-type-small text-white/55" data-testid="result-maps-off-hint">Für „Nicht erschienen“, „Aufgegeben“ oder einen Stand ohne gespielte Maps. Vorhandene Maps fallen weg, wenn der Stand nicht mehr zu ihnen passt.</p>
          ) : null}
          {withMaps && mapGames.map((game, index) => (
            <GameEditor key={game.position} staff index={index} game={game} games={mapGames} league={league}
              onChange={(next) => changeMap(game.position, next)} />
          ))}
          {/* Solo-Liga (#1629, P3): Die Listen sind die Personen selbst - der Server trägt sie ein. */}
          {withMaps && isSeries(league) && !autoLineup(league) ? league.sides.map((side) => (
            <ParticipantsPicker key={side.registration_id} roster={league.rosters?.[side.registration_id] || []} value={mapLists[side.registration_id] || []} league={league}
              onChange={(list) => setMapLists((current) => ({ ...current, [side.registration_id]: list }))}
              label={`Wer hat gespielt? ${side.name}`} testId={`league-staff-participants-${side.registration_id}`} />
          )) : null}
          {kind === "score" && <ScoreInput entry={entry} state={state} onChange={setState} />}
          {kind === "bestof" && (
            <BestOfInput
              entry={entry}
              state={state}
              onChange={setState}
              onTap={(index, winner) => setState((current) => ({ ...current, games: tapGame(current.games, index, winner, { sides: current.sides, bestOf: entry.best_of }) }))}
            />
          )}
          {kind === "winner" && <WinnerInput entry={entry} state={state} onChange={setState} />}
          {kind === "order" && <OrderInput entry={entry} state={state} onChange={setState} />}
          {kind === "points" && <PointsInput entry={entry} state={state} onChange={setState} />}

          {correcting || deciding ? (
            <label className="block">
              <span className="block tls-type-label text-white/60 mb-1.5">{deciding ? "Begründung der Entscheidung (geht an beide Seiten)" : "Grund der Korrektur (steht im Protokoll)"}</span>
              <input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={deciding ? 2000 : 500} className="input" placeholder="z. B. Stand falsch abgelesen" data-testid="result-reason" />
            </label>
          ) : null}

          {withMaps && league?.can_override_rules ? (
            <label className="block rounded-sm border border-white/10 bg-white/5 px-3 py-2" data-testid="result-rule-override">
              <span className="block tls-type-small font-bold text-white">Ergebnisregel übergehen (Liga-Leitung, mit Grund)</span>
              <span className="mt-0.5 mb-2 block tls-type-small text-white/70">Nur wenn ein Endstand wirklich so war und nicht zur Regel passt. Best of, Pool und Aufstellung gelten trotzdem; der Grund steht im Protokoll.</span>
              <input value={ruleOverride} onChange={(event) => setRuleOverride(event.target.value)} maxLength={500} className="input" placeholder="Grund, mindestens 5 Zeichen" aria-label="Grund für das Übergehen der Ergebnisregel" data-testid="result-rule-override-reason" />
            </label>
          ) : null}

          {entry.conflict_override ? (
            <label className="block rounded-sm border border-warn/40 bg-warn/10 px-3 py-2" data-testid="result-conflict">
              <span className="block tls-type-small font-bold text-white">Du bist an diesem Spiel selbst beteiligt.</span>
              <span className="mt-0.5 mb-2 block tls-type-small text-white/70">Das entscheidet sonst eine zweite Person. Als Superadmin geht es nur als Notausnahme, der Grund steht im Protokoll.</span>
              <input value={conflictReason} onChange={(event) => setConflictReason(event.target.value)} maxLength={500} className="input" placeholder="Grund der Notausnahme" aria-label="Grund der Notausnahme" data-testid="result-conflict-reason" />
            </label>
          ) : null}

          <p className={`rounded-sm border px-3 py-2 tls-type-small font-bold ${sentence ? "border-brand/35 bg-brand/10 text-[#B5E2F5]" : "border-white/10 bg-white/5 text-white/45"}`} data-testid="result-sentence" aria-live="polite">
            {sentence ? `${correcting ? "Neu: " : ""}${sentence}` : outcome.error || "Noch kein Ergebnis gewählt."}
          </p>
          {offerCorrection ? (
            <div className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="result-correction-offer">
              <p className="font-bold">Inzwischen ist ein Ergebnis eingetragen – als Korrektur speichern?</p>
              <button type="button" onClick={() => { setForceCorrection(true); setOfferCorrection(false); }} className="tls-btn tls-btn--secondary mt-2 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="result-correction-accept">
                Als Korrektur speichern
              </button>
            </div>
          ) : null}
          {error ? <p className="tls-type-small text-warn" role="alert" data-testid="result-error">{error}</p> : null}
        </div>

        <div className="sticky bottom-0 flex flex-wrap items-center gap-3 border-t border-white/10 bg-[#0F0F10] px-4 py-3">
          <button type="button" onClick={save} disabled={busy} className="tls-btn tls-btn--primary flex-1 min-h-[48px] px-4 py-3 rounded-sm tls-type-small uppercase tracking-wider font-bold disabled:opacity-50" data-testid="result-save">
            {busy ? "Speichert …" : correcting ? "Korrektur speichern" : "Ergebnis speichern"}
          </button>
          {/* Liga-Wörter (Paket D, #2262): Ein Liga-Spiel hat keinen Baum - es zählt in der Tabelle, Bescheid bekommen die Teams. */}
          <p className="w-full tls-type-small text-white/45" data-testid="result-undo-note">{league
            ? `Danach 10 Sekunden „Rückgängig“ – erst dann zählt das Ergebnis in der Tabelle und die ${leagueTerms(league).side.many} bekommen Bescheid.`
            : "Danach 10 Sekunden „Rückgängig“ – erst dann rückt der Baum weiter und die Spieler bekommen Bescheid."}</p>
        </div>
      </div>
    </div>
  );
}

/** Hat das Spiel inzwischen ein Ergebnis (jemand anderes war schneller)? Fragt die Matchseite neu. */
async function resultArrived(matchId) {
  try {
    const { data } = await api.get(`/matches/${matchId}/page`);
    return Boolean(data?.result_entry?.has_result);
  } catch {
    return false;
  }
}

/**
 * Das Ergebnis-Fenster für Stellen, die nur die Kennung des Spiels kennen (Matchplan, Stationen, #1370): die
 * Beschreibung kommt von der Matchseite (`result_entry`, nur mit Ergebnis-Recht) - so sind Felder, Wörter und Satz
 * überall dieselben.
 */
export function ResultWindowLoader({ matchId, onClose, onSaved, testId = "result-window" }) {
  const [entry, setEntry] = useState(null);
  const [league, setLeague] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    setEntry(null);
    setError("");
    api.get(`/matches/${matchId}/page`)
      .then(({ data }) => {
        if (!alive) return;
        setLeague(sidesInSlotOrder(data?.league || null, data?.match));
        if (data?.result_entry) setEntry(data.result_entry);
        else setError("Für dieses Spiel kannst du kein Ergebnis eintragen.");
      })
      .catch((err) => { if (alive) setError(formatApiError(err.response?.data?.detail) || "Spiel konnte nicht geladen werden."); });
    return () => { alive = false; };
  }, [matchId]);

  if (entry) return <ResultWindow entry={entry} league={league} onClose={onClose} onSaved={onSaved} testId={testId} />;
  return (
    <div role="presentation" className="fixed inset-0 z-50 flex items-end xl:items-center justify-center bg-black/70" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose?.(); }} data-testid={`${testId}-loading`}>
      <div className="w-full xl:max-w-xl rounded-t-xl xl:rounded-xl border border-white/10 bg-[#0F0F10] p-6 text-center tls-type-small text-white/60">
        {error ? <span className="text-warn" role="alert">{error}</span> : "Wird geladen …"}
        <div className="mt-4"><button type="button" onClick={onClose} className="tls-btn tls-btn--quiet px-4 py-2 rounded-sm tls-type-label">Schließen</button></div>
      </div>
    </div>
  );
}

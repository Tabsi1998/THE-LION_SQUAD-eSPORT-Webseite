// Übungsmodus für Helfer (#1685): /turniertag/uebung - ein Übungsturnier je Konto mit Testspielern. Geübt wird, was am
// Turniertag zählt: Aufrufen, Starten, Ergebnis eintragen, Fast-Lap-Zeit und Auslosung. Alles liegt nur beim eigenen Konto
// (Server: routes/practice_routes.py) - keine Meldungen, keine Wertung, nichts im TV der Halle. „Auf Anfang“ setzt zurück.
// Die Tour blendet ihre Hinweise ruhig ein (nur opacity/transform, „Bewegung reduzieren“ beachtet) und hebt das gemeinte
// Element mit einem Rahmen hervor.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { api, formatApiError } from "@/lib/api";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { motionAllowed } from "@/lib/motion";
import { formatLap, stepDone, tourStep, tourTargetMatch } from "@/lib/practiceTour";

const HIGHLIGHT = "ring-2 ring-brand ring-offset-2 ring-offset-black";
const STATUS_WORDS = { next: "Als Nächstes", called: "Aufgerufen", running: "Läuft", done: "Fertig" };

export default function PracticeDrillPage() {
  const [view, setView] = useState(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [tourOpen, setTourOpen] = useState(true);
  const [driverId, setDriverId] = useState("d1");
  const [lapText, setLapText] = useState("");
  useDocumentTitle("Übungsturnier", "Übungsmodus für Helfer: Turniertag üben ohne echte Daten.", { robots: "noindex, nofollow" });

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/practice");
      setView(data);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const send = useCallback(async (url, body = {}) => {
    if (!view) return false;
    setBusy(true);
    try {
      const { data } = await api.post(url, { version: view.version, ...body });
      setView(data);
      return true;
    } catch (err) {
      if (err.response?.status === 409) await load();
      toast.error(formatApiError(err.response?.data?.detail) || "Das hat nicht geklappt.");
      return false;
    } finally {
      setBusy(false);
    }
  }, [view, load]);

  const reset = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/practice/reset");
      setView(data);
      setStepIndex(0);
      setTourOpen(true);
      setLapText("");
      toast.success("Die Übung steht wieder am Anfang.");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Zurücksetzen hat nicht geklappt.");
    } finally {
      setBusy(false);
    }
  };

  const step = tourStep(stepIndex);
  const target = tourOpen ? step.target : "";
  const targetMatch = tourTargetMatch(view, target);
  const names = useMemo(() => Object.fromEntries((view?.players || []).map((p) => [p.id, p.name])), [view]);
  const drivers = useMemo(() => Object.fromEntries((view?.drivers || []).map((d) => [d.id, d.name])), [view]);
  const lit = (key, matchId = "") => (target === key && (!matchId || matchId === targetMatch) ? HIGHLIGHT : "");

  // Das gemeinte Element rückt ins Bild - ohne Gleiten bei „Bewegung reduzieren“.
  const pageRef = useRef(null);
  useEffect(() => {
    if (!target || !pageRef.current) return;
    const selector = targetMatch ? `[data-tour="${target}"][data-match="${targetMatch}"]` : `[data-tour="${target}"]`;
    const element = pageRef.current.querySelector(selector);
    element?.scrollIntoView?.({ block: "center", behavior: motionAllowed() ? "smooth" : "auto" });
  }, [target, targetMatch]);

  const lapCount = (view?.laps || []).filter((lap) => lap.driver_id === driverId).length;
  const submitLap = async (event) => {
    event.preventDefault();
    if (!(await send("/practice/fastlap", { driver_id: driverId, time: lapText }))) return;
    setLapText("");
    // Wie an der Station: nach dem Eintragen ist der nächste Testfahrer dran.
    const drivers = view?.drivers || [];
    const index = drivers.findIndex((driver) => driver.id === driverId);
    if (drivers.length) setDriverId(drivers[(index + 1) % drivers.length].id);
  };

  const matchesAt = (stationId) => (view?.matches || []).filter((m) => m.station_id === stationId && m.status !== "done");
  const firstRound = (view?.matches || []).filter((m) => m.round === 1);
  const firstDone = firstRound.filter((m) => m.status === "done").length;
  const doneMatches = (view?.matches || []).filter((m) => m.status === "done");

  return (
    <PublicLayout>
      <div ref={pageRef} className="tls-container tls-section" data-testid="practice-page">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="tls-type-label text-brand">Übungsmodus</span>
            <h1 className="tls-type-title mt-1"><ShortCaps>Übungsturnier</ShortCaps></h1>
            <p className="mt-2 max-w-2xl tls-type-small text-white/70">
              Testspieler, keine echten Daten: Nichts davon erscheint öffentlich, als Meldung, in einer Wertung oder im TV der Halle.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {!tourOpen && (
              <button type="button" onClick={() => setTourOpen(true)} data-testid="practice-tour-open"
                className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Tour zeigen</button>
            )}
            <button type="button" onClick={reset} disabled={busy} data-tour="reset" data-testid="practice-reset"
              className={`tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label disabled:opacity-40 ${lit("reset")}`}>
              Auf Anfang
            </button>
          </div>
        </div>

        {failed && !view && (
          <p className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 tls-type-small text-white/70" data-testid="practice-error">
            Das Übungsturnier konnte nicht geladen werden. Versuch es gleich noch einmal.
          </p>
        )}
        {!view && !failed && <p className="tls-type-small text-white/60" data-testid="practice-loading">Lade das Übungsturnier …</p>}

        {view && (
          <div className="grid gap-6 lg:grid-cols-2">
            <section aria-labelledby="practice-stations" className="space-y-4">
              <h2 id="practice-stations" className="tls-type-section">Stationen</h2>
              {view.stations.map((station) => {
                const open = matchesAt(station.id);
                const occupied = open.some((m) => m.status === "called" || m.status === "running");
                return (
                  <div key={station.id} className="rounded-sm border border-white/10 bg-white/[0.02] p-4" data-testid={`practice-station-${station.id}`}>
                    <h3 className="tls-type-label text-white">{station.name}</h3>
                    {!open.length && <p className="mt-2 tls-type-small text-white/60">Frei – gerade wartet niemand.</p>}
                    <ul className="mt-2 space-y-3">
                      {open.map((match) => (
                        <li key={match.id} className="rounded-sm border border-white/10 px-3 py-3" data-testid={`practice-match-${match.id}`}>
                          <p className="tls-type-small text-white/60">Runde {match.round} · {STATUS_WORDS[match.status]}</p>
                          <p className="mt-1 text-white">{names[match.players[0]]} gegen {names[match.players[1]]}</p>
                          <div className="mt-3 flex flex-wrap gap-2">
                            {match.status === "next" && (occupied
                              ? <span className="tls-type-small text-white/60">Aufrufen nach dem laufenden Spiel</span>
                              : (
                                <button type="button" disabled={busy} data-tour="call" data-match={match.id} data-testid={`practice-call-${match.id}`}
                                  onClick={() => send(`/practice/matches/${match.id}/call`)}
                                  className={`tls-btn tls-btn--primary inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label disabled:opacity-40 ${lit("call", match.id)}`}>
                                  Aufrufen
                                </button>
                              ))}
                            {match.status === "called" && (
                              <>
                                <button type="button" disabled={busy} data-tour="start" data-match={match.id} data-testid={`practice-start-${match.id}`}
                                  onClick={() => send(`/practice/matches/${match.id}/start`)}
                                  className={`tls-btn tls-btn--primary inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label disabled:opacity-40 ${lit("start", match.id)}`}>
                                  Starten
                                </button>
                                <button type="button" disabled={busy} data-testid={`practice-release-${match.id}`}
                                  onClick={() => send(`/practice/matches/${match.id}/release`)}
                                  className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label disabled:opacity-40">
                                  Freigeben
                                </button>
                              </>
                            )}
                            {match.status === "running" && (
                              <div data-tour="result" data-match={match.id} className={`flex flex-wrap items-center gap-2 rounded-sm ${lit("result", match.id)}`}>
                                <span className="tls-type-small text-white/70">Sieger:</span>
                                {match.players.map((playerId) => (
                                  <button key={playerId} type="button" disabled={busy} data-testid={`practice-winner-${match.id}-${playerId}`}
                                    onClick={() => send(`/practice/matches/${match.id}/result`, { winner_id: playerId })}
                                    className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center rounded-sm px-3 tls-type-label disabled:opacity-40">
                                    {names[playerId]}
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </section>

            <div className="space-y-6">
              <section aria-labelledby="practice-draw" data-tour="draw" data-testid="practice-draw"
                className={`rounded-sm border border-white/10 bg-white/[0.02] p-4 ${lit("draw")}`}>
                <h2 id="practice-draw" className="tls-type-section">Auslosung</h2>
                {view.draw_ready && (
                  <>
                    <p className="mt-2 text-white">Auslosung bereit · {view.pot.length} Namen</p>
                    <p className="mt-1 tls-type-small text-white/70">{view.pot.map((id) => names[id]).join(", ")}</p>
                    <button type="button" disabled={busy} onClick={() => send("/practice/draw")} data-testid="practice-draw-now"
                      className="tls-btn tls-btn--primary mt-3 inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label disabled:opacity-40">
                      Jetzt auslosen
                    </button>
                  </>
                )}
                {!view.draw_ready && !view.drawn && (
                  <p className="mt-2 tls-type-small text-white/70">Noch nicht bereit: {firstDone} von {firstRound.length} Spielen der Runde 1 fertig.</p>
                )}
                {view.drawn && <p className="mt-2 tls-type-small text-white/70">Ausgelost – Runde 2 steht an den Stationen.</p>}
                {view.finished && <p className="mt-2 text-white" data-testid="practice-finished">Alle Übungsspiele sind fertig.</p>}
              </section>

              <section aria-labelledby="practice-fastlap" data-tour="fastlap" data-testid="practice-fastlap"
                className={`rounded-sm border border-white/10 bg-white/[0.02] p-4 ${lit("fastlap")}`}>
                <h2 id="practice-fastlap" className="tls-type-section">Fast Lap: Schnelleingabe</h2>
                <form onSubmit={submitLap} className="mt-3 grid gap-3 sm:grid-cols-[1fr_auto]">
                  <label className="tls-type-small text-white/70">
                    Fahrer
                    <select value={driverId} onChange={(e) => setDriverId(e.target.value)} data-testid="practice-driver"
                      className="mt-1 block min-h-11 w-full rounded-sm border border-white/15 bg-black px-3 text-white">
                      {view.drivers.map((driver) => <option key={driver.id} value={driver.id}>{driver.name}</option>)}
                    </select>
                  </label>
                  <label className="tls-type-small text-white/70">
                    Zeit · Versuch {lapCount + 1}
                    <input value={lapText} onChange={(e) => setLapText(e.target.value)} inputMode="decimal" placeholder="1:24,587"
                      data-testid="practice-lap-time" aria-describedby="practice-lap-help"
                      className="mt-1 block min-h-11 w-full rounded-sm border border-white/15 bg-black px-3 text-white sm:w-40" />
                  </label>
                  <p id="practice-lap-help" className="tls-type-small text-white/60 sm:col-span-2">Minuten:Sekunden,Tausendstel</p>
                  <button type="submit" disabled={busy || !lapText.trim()} data-testid="practice-lap-submit"
                    className="tls-btn tls-btn--primary inline-flex min-h-11 items-center justify-center rounded-sm px-4 tls-type-label disabled:opacity-40 sm:col-span-2">
                    Eintragen & nächster Fahrer
                  </button>
                </form>
                {view.fastlap_board.length > 0 && (
                  <ol className="mt-4 space-y-1" data-testid="practice-lap-board">
                    {view.fastlap_board.map((row, index) => (
                      <li key={row.driver_id} className="flex justify-between gap-3 tls-type-small text-white/80">
                        <span>{index + 1}. {drivers[row.driver_id]} · {row.attempts} {row.attempts === 1 ? "Versuch" : "Versuche"}</span>
                        <span className="tabular-nums text-white">{formatLap(row.best_ms)}</span>
                      </li>
                    ))}
                  </ol>
                )}
              </section>

              {doneMatches.length > 0 && (
                <section aria-labelledby="practice-done">
                  <h2 id="practice-done" className="tls-type-section">Zuletzt eingetragen</h2>
                  <ul className="mt-2 space-y-1">
                    {doneMatches.map((match) => (
                      <li key={match.id} className="tls-type-small text-white/70">
                        Runde {match.round}: {names[match.winner_id]} gewinnt gegen {names[match.players.find((id) => id !== match.winner_id)]}
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
          </div>
        )}

        {/* Unten angeheftet: Am Handy bleibt der Hinweis sichtbar, während das gemeinte Element ins Bild rückt. */}
        {view && tourOpen && (
          <TourHint key={step.index} step={step} done={stepDone(stepIndex, view)} onBack={() => setStepIndex(stepIndex - 1)}
            onNext={() => setStepIndex(stepIndex + 1)} onClose={() => setTourOpen(false)} />
        )}
        <p className="mt-8 tls-type-small text-white/60">
          Mehr dazu in der <Link to="/faq/helferdienste" className="underline hover:text-white">Helfer-Anleitung</Link>.
        </p>
      </div>
    </PublicLayout>
  );
}

// Der Hinweis der Tour: blendet je Schritt sanft ein (opacity und ein kleiner Weg nach oben, über die Bewegungs-Regeln -
// mit „Bewegung reduzieren“ sofort da und ohne Weg).
function TourHint({ step, done, onBack, onNext, onClose }) {
  // Je Schritt neu (key): erst unsichtbar, im nächsten Bild sichtbar - so blendet der Hinweis ein.
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const frame = window.requestAnimationFrame(() => setShown(true));
    return () => window.cancelAnimationFrame(frame);
  }, []);
  const last = step.index === step.total - 1;
  return (
    <aside aria-live="polite" aria-label="Tour durch das Übungsturnier" data-testid="practice-tour" data-step={step.key}
      className={`sticky bottom-3 z-20 mt-6 rounded-sm border border-brand/40 bg-black/95 p-4 transition-[opacity,transform] duration-mid ease-tls motion-reduce:translate-y-0 ${shown ? "translate-y-0 opacity-100" : "translate-y-1 opacity-0"}`}>
      <p className="tls-type-label text-brand">Schritt {step.index + 1} von {step.total}{done && step.target && step.key !== "end" ? " · geschafft" : ""}</p>
      <h2 className="mt-1 tls-type-section text-white">{step.title}</h2>
      <p className="mt-1 max-w-2xl tls-type-small text-white/80">{step.hint}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {step.index > 0 && (
          <button type="button" onClick={onBack} data-testid="practice-tour-back"
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Zurück</button>
        )}
        {!last && (
          <button type="button" onClick={onNext} data-testid="practice-tour-next"
            className={`tls-btn ${done ? "tls-btn--primary" : "tls-btn--secondary"} inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label`}>
            {done ? "Weiter" : "Überspringen"}
          </button>
        )}
        <button type="button" onClick={onClose} data-testid="practice-tour-close"
          className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Tour ausblenden</button>
      </div>
    </aside>
  );
}


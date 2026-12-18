import { useState } from "react";
import { AlertTriangle, ChevronDown, IdCard, Trophy } from "lucide-react";
import { LazyImg } from "@/components/tls/LazyImg";
import { ModeIcon } from "@/components/tls/ModeIcon";
import { formatWhen } from "@/lib/datetime";
import { LineupPicker, ParticipantsPicker } from "./LeagueReportForm";
import { autoLineup, followLineups, gamesProblem, isSeries, lineupAmendClosed, participantsProblem, personIds } from "./leagueGames";
import { notPlayedText } from "./leagueResultRules";
import { nameWrapClass } from "@/lib/headName";
import { BreakableName } from "@/components/tls/BreakableName";
import { leagueTerms } from "@/lib/leagueParticipants";

// Die gespielten Maps eines Liga-Spiels (docs/LIGA.md, #1650): je Map Bild, Name, Modus, Sieger, Punkte und die
// Aufstellungen beider Seiten - fehlt eine noch, steht es da. Wer darf, trägt die eigene Aufstellung hier nach.

function until(value) {
  try {
    return value ? formatWhen(value) : "";
  } catch {
    return "";
  }
}

export function LeagueGamesView({ league }) {
  const games = league?.games || [];
  if (!games.length) return null;
  const missing = new Set(league.lineups_missing || []);
  const series = isSeries(league);
  return (
    <div className="mt-5 space-y-3" data-testid="league-games">
      <h3 className="tls-type-label text-brand">Maps</h3>
      <ol className="grid gap-3 md:grid-cols-2">
        {games.map((game) => (
          <li key={game.position} className="min-w-0 overflow-hidden rounded-sm border border-white/10 bg-[#0A0A0A]" data-testid={`league-games-${game.position}`}>
            <div className="relative h-20">
              {game.map_image_url ? (
                <LazyImg src={game.map_image_url} alt="" sizes="(min-width: 768px) 360px, 92vw" className="h-full w-full object-cover opacity-60" />
              ) : <span className="block h-full bg-white/5" />}
              <div className="absolute inset-0 flex flex-col justify-end bg-gradient-to-t from-black/85 to-transparent px-3 py-2">
                <span className="flex min-w-0 items-center gap-1.5 tls-type-label text-white/65">
                  {/* Modus-Symbol (#2266): Schnappschuss am Spiel, ohne Bild das neutrale Symbol. */}
                  {game.mode ? <ModeIcon src={game.mode_icon_url} size="xs" testId={`league-games-${game.position}-mode`} /> : null}
                  <span className="tls-wrap">Map {game.position}{game.mode_label ? ` · ${game.mode_label}` : ""}</span>
                </span>
                {/* Map und Modus stehen ganz da (#1314) - zwei Zeilen passen in das Bild. */}
                <span className="tls-wrap tls-wrap--title tls-type-card leading-tight text-white">{game.map_name || "Map"}</span>
              </div>
            </div>
            <div className="space-y-2 p-3">
              {league.sides.map((side) => {
                const won = game.winner_registration_id === side.registration_id;
                const score = game.scores?.[side.registration_id];
                const lineup = game.lineups?.[side.registration_id] || [];
                return (
                  <div key={side.registration_id} className="min-w-0">
                    <div className="flex min-w-0 items-center justify-between gap-2 tls-type-small">
                      <span className={`inline-flex min-w-0 items-center gap-1.5 font-bold ${won ? "text-honor" : "text-white/70"}`}>
                        {won && <Trophy className="h-3.5 w-3.5 shrink-0" aria-label="Sieger" />}<span className={nameWrapClass(side.name)}><BreakableName>{side.name}</BreakableName></span>
                      </span>
                      {score !== undefined && score !== null && <span className="shrink-0 tls-type-num text-white/80">{score}</span>}
                    </div>
                    {series && !lineup.length ? null : (
                      <p className="tls-type-small text-white/50 [overflow-wrap:anywhere]">
                        {lineup.length ? lineup.map((person) => person.name).join(", ")
                          : missing.has(side.registration_id) ? <span className="text-warn">Aufstellung fehlt noch</span> : "–"}
                      </p>
                    )}
                  </div>
                );
              })}
              {/* Zusatzfelder (C.3, #1617): wiederholt - den Grund bekommen nur die beiden Teams und die Leitung (#2268) -, zugesprochen. */}
              {game.status === "replayed" ? (
                <p className="tls-type-small text-white/60 [overflow-wrap:anywhere]" data-testid={`league-games-${game.position}-replayed`}>{game.replay_reason ? `Wiederholt: ${game.replay_reason}` : "Map wiederholt"}</p>
              ) : null}
              {game.decision === "awarded" ? (
                <p className="tls-type-small text-warn" data-testid={`league-games-${game.position}-awarded`}>Zugesprochen von der Liga-Leitung</p>
              ) : null}
            </div>
          </li>
        ))}
      </ol>
      {(league.not_played || []).length ? (
        <p className="tls-type-small text-white/50" data-testid="league-games-not-played">{notPlayedText(league.not_played)}</p>
      ) : null}
      {series ? <ParticipantsView league={league} missing={missing} /> : null}
    </div>
  );
}

/** Wer gespielt hat (#2204): einmal je Spiel - nur für Beteiligte und Leitung, der Server schickt es sonst nicht mit. */
function ParticipantsView({ league, missing }) {
  const lists = league.participants || {};
  if (!league.own_registration_id && !Object.keys(lists).length) return null;
  return (
    <div className="rounded-sm border border-white/10 bg-[#0A0A0A] p-3" data-testid="league-participants-view">
      <h4 className="tls-type-label text-white/60">Wer hat gespielt?</h4>
      <div className="mt-2 grid gap-3 sm:grid-cols-2">
        {league.sides.map((side) => {
          const people = lists[side.registration_id] || [];
          return (
            <div key={side.registration_id} className="min-w-0" data-testid={`league-participants-${side.registration_id}`}>
              <p className={`${nameWrapClass(side.name)} tls-type-small font-bold text-white`}><BreakableName>{side.name}</BreakableName></p>
              <p className="tls-type-small text-white/60 [overflow-wrap:anywhere]">
                {people.length ? people.map((person) => person.name).join(", ")
                  : missing.has(side.registration_id) ? <span className="text-warn">Teilnehmerliste fehlt noch</span> : "–"}
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Spiel-IDs beider Seiten für die Lobby (#2108): die ID, die in der Season gilt - nur für die Beteiligten des Spiels und
 * die Turnierleitung (der Server schickt sie sonst nicht mit). Ein Tipp auf die ID markiert sie zum Kopieren. */
export function LeagueLobbyIds({ league }) {
  const sides = league?.lobby_ids || [];
  if (!sides.length) return null;
  const label = league.id_label || "Spiel-ID";
  return (
    <details className="group mt-5 rounded-sm border border-white/10 bg-[#0A0A0A]" data-testid="league-lobby-ids">
      <summary className="tls-hit flex min-h-[44px] cursor-pointer list-none items-center gap-2 px-4 py-2 tls-type-label text-brand [&::-webkit-details-marker]:hidden">
        <IdCard className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="min-w-0 flex-1">{label} für die Lobby</span>
        <ChevronDown className="h-4 w-4 shrink-0 transition-transform duration-fast ease-tls group-open:rotate-180" aria-hidden="true" />
      </summary>
      <div className="grid gap-4 border-t border-white/10 px-4 py-3 sm:grid-cols-2">
        {sides.map((side) => (
          <div key={side.registration_id} className="min-w-0" data-testid={`league-lobby-ids-${side.registration_id}`}>
            <p className={`${nameWrapClass(side.name)} tls-type-small font-bold text-white`}><BreakableName>{side.name}</BreakableName></p>
            <ul className="mt-1 space-y-1">
              {side.players.map((player) => (
                <li key={player.id} className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-3 tls-type-small">
                  <span className={`${nameWrapClass(player.name)} text-white/70`}><BreakableName>{player.name}</BreakableName></span>
                  {player.text ? (
                    <span className="min-w-0 select-all font-mono text-white [overflow-wrap:anywhere]">{player.text}</span>
                  ) : (
                    <span className="tls-type-small text-warn">{player.reason || `${label} fehlt`}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="border-t border-white/10 px-4 py-2 tls-type-small text-white/45">{leagueTerms(league).say("Es gilt die für die Season gemeldete ID – nur ihr, euer Gegner und die Turnierleitung seht sie.",
        "Es gilt die für die Season gemeldete ID – nur du, dein Gegner und die Turnierleitung sehen sie.")}</p>
    </details>
  );
}

/** Nach der Frist (#2110, L-D9): statt eines verschwundenen Formulars der Weg über die Turnierleitung. */
export function LineupAmendClosed({ league, onAskStaff = null }) {
  if (!lineupAmendClosed(league)) return null;
  if (isSeries(league)) {
    return (
      <div className="mt-5 flex items-start gap-3 rounded-sm border border-warn/40 bg-warn/5 px-4 py-3" role="status" data-testid="league-lineup-closed">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
        <div className="min-w-0">
          <p className="tls-type-small font-bold text-white">Eure Teilnehmerliste fehlt noch – die Frist zum Nachtragen ist vorbei.</p>
          <p className="mt-0.5 tls-type-small text-white/60">
            {league.amend_until ? `Nachtragen ging bis ${until(league.amend_until)}. ` : ""}
            Das Ergebnis bleibt gültig. Der Fall liegt jetzt bei der Liga-Leitung{onAskStaff ? " – schreib ihr im Matchchat mit @leitung, wer gespielt hat." : "."}
          </p>
          {onAskStaff ? (
            <button type="button" onClick={onAskStaff} className="tls-btn tls-btn--secondary mt-2 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="league-lineup-closed-ask">
              @leitung im Matchchat
            </button>
          ) : null}
        </div>
      </div>
    );
  }
  return (
    <div className="mt-5 flex items-start gap-3 rounded-sm border border-warn/40 bg-warn/5 px-4 py-3" role="status" data-testid="league-lineup-closed">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
      <div className="min-w-0">
        <p className="tls-type-small font-bold text-white">Eure Aufstellung fehlt noch – die Frist zum Nachtragen ist vorbei.</p>
        <p className="mt-0.5 tls-type-small text-white/60">
          {league.amend_until ? `Nachtragen ging bis ${until(league.amend_until)}. ` : ""}
          {/* Den Matchchat schreiben Captain, Vertreter und Teamleitung - der übrige Kader bekommt keinen Verweis darauf. */}
          {onAskStaff
            ? "Jetzt trägt sie nur noch die Turnierleitung nach – schreib ihr im Matchchat mit @leitung, wer je Map gespielt hat."
            : "Jetzt trägt sie nur noch die Turnierleitung nach – das klären Captain oder Vertreter eures Teams mit ihr."}
        </p>
        {onAskStaff ? (
          <button type="button" onClick={onAskStaff} className="tls-btn tls-btn--secondary mt-2 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="league-lineup-closed-ask">
            @leitung im Matchchat
          </button>
        ) : null}
      </div>
    </div>
  );
}

/** Aufstellung oder Teilnehmerliste nachtragen - je nach Season. */
export function LineupAmendForm(props) {
  // Solo-Liga (#1629, P3): Aufgestellt ist die Person selbst - es gibt nichts nachzutragen.
  if (autoLineup(props.league)) return null;
  return isSeries(props.league) ? <ParticipantsAmendForm {...props} /> : <MapLineupAmendForm {...props} />;
}

/** Teilnehmerliste nachtragen (#2204): Captain oder Vertreter, nur die eigene Seite, bis zur Frist. Das Ergebnis gilt schon. */
function ParticipantsAmendForm({ league, busy = false, onSave, onAskStaff = null }) {
  const own = league?.own_registration_id;
  const [list, setList] = useState(() => personIds(league?.participants?.[own]));
  const [error, setError] = useState("");
  if (!league?.can_amend_lineup || !own || !(league?.games || []).length) return <LineupAmendClosed league={league} onAskStaff={onAskStaff} />;
  const missing = (league.lineups_missing || []).includes(own);
  const save = async (event) => {
    event.preventDefault();
    const problem = participantsProblem(list, league);
    setError(problem || "");
    if (!problem) await onSave({ lineup: list });
  };
  return (
    <form onSubmit={save} className={`mt-5 space-y-3 rounded-sm border px-4 py-3 ${missing ? "border-warn/40 bg-warn/5" : "border-white/10 bg-white/[0.02]"}`} data-testid="league-lineup-amend" noValidate>
      <p className="flex items-start gap-2 tls-type-small font-bold text-white">
        {missing && <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" />}
        {missing ? "Das Ergebnis gilt. Bitte noch eintragen, wer bei euch gespielt hat." : "Teilnehmerliste ändern"}
      </p>
      {league.amend_until && <p className="tls-type-small text-white/50">Möglich bis {until(league.amend_until)}, danach entscheidet die Liga-Leitung.</p>}
      <ParticipantsPicker roster={league.roster} value={list} league={league} onChange={setList} testId="league-amend-participants" />
      {error && <p className="tls-type-small text-warn" role="alert" data-testid="league-amend-error">{error}</p>}
      <button disabled={busy} className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm tls-type-label disabled:opacity-50" data-testid="league-amend-save">
        Liste speichern
      </button>
    </form>
  );
}

/** Aufstellung nachtragen oder ändern - je Map die eigene Seite, bis zur Frist. */
function MapLineupAmendForm({ league, busy = false, onSave, onAskStaff = null }) {
  const own = league?.own_registration_id;
  const games = league?.games || [];
  const [lineups, setLineups] = useState(() => Object.fromEntries(
    games.map((game) => [game.position, (game.lineups?.[own] || []).map((person) => person.id)])));
  const [error, setError] = useState("");
  if (!league?.can_amend_lineup || !own || !games.length) return <LineupAmendClosed league={league} onAskStaff={onAskStaff} />;
  const missing = (league.lineups_missing || []).includes(own);
  const save = async (event) => {
    event.preventDefault();
    const problem = gamesProblem(games.map((game) => ({ position: game.position, lineup: lineups[game.position] || [] })), league, { needMaps: false });
    if (problem) {
      setError(problem);
      return;
    }
    setError("");
    await onSave({ games: games.map((game) => ({ position: game.position, lineup: lineups[game.position] || [] })) });
  };
  return (
    <form onSubmit={save} className={`mt-5 space-y-3 rounded-sm border px-4 py-3 ${missing ? "border-warn/40 bg-warn/5" : "border-white/10 bg-white/[0.02]"}`} data-testid="league-lineup-amend" noValidate>
      <p className="flex items-start gap-2 tls-type-small font-bold text-white">
        {missing && <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" />}
        {missing ? "Eure Aufstellung fehlt noch – bitte je Map nachtragen." : "Aufstellung ändern"}
      </p>
      {league.amend_until && <p className="tls-type-small text-white/50">Möglich bis {until(league.amend_until)}, danach nur über die Turnierleitung.</p>}
      {games.map((game) => (
        <LineupPicker key={game.position} roster={league.roster} value={lineups[game.position] || []} size={league.team_size}
          label={`Map ${game.position} · ${game.map_name || "Map"}`} testId={`league-amend-lineup-${game.position}`}
          onChange={(lineup) => setLineups((current) => followLineups(current, game.position, lineup))} />
      ))}
      {error && <p className="tls-type-small text-warn" role="alert" data-testid="league-amend-error">{error}</p>}
      <button disabled={busy} className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm tls-type-label disabled:opacity-50" data-testid="league-amend-save">
        Aufstellung speichern
      </button>
    </form>
  );
}

function sideLineups(games, side) {
  return Object.fromEntries(games.map((game) => [game.position, (game.lineups?.[side] || []).map((person) => person.id)]));
}

/** Die Leitung trägt nach - je nach Season. */
export function StaffLineupAmend(props) {
  if (autoLineup(props.league)) return null;
  return isSeries(props.league) ? <StaffParticipantsAmend {...props} /> : <MapStaffLineupAmend {...props} />;
}

/** Liga-Leitung (#2204): die Teilnehmerliste einer Seite nachtragen oder ändern - mit Grund fürs Protokoll. */
function StaffParticipantsAmend({ league, busy = false, onSave }) {
  const sides = league?.sides || [];
  const firstMissing = (league?.lineups_missing || [])[0];
  const [open, setOpen] = useState(false);
  const [side, setSide] = useState(firstMissing || sides[0]?.registration_id || "");
  const [list, setList] = useState(() => personIds(league?.participants?.[firstMissing || sides[0]?.registration_id]));
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  if (!(league?.games || []).length || !Object.keys(league?.rosters || {}).length) return null;
  const pick = (next) => {
    setSide(next);
    setList(personIds(league.participants?.[next]));
    setError("");
  };
  const save = async (event) => {
    event.preventDefault();
    const problem = participantsProblem(list, league) || (reason.trim().length < 5 ? "Bitte kurz den Grund angeben (mindestens 5 Zeichen) – er steht im Protokoll." : "");
    setError(problem || "");
    if (problem) return;
    const done = await onSave({ lineup: list, registration_id: side, reason: reason.trim() });
    if (done !== false) setOpen(false);
  };
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="mt-4 tls-type-small font-bold text-white/60 underline underline-offset-2 hover:text-white" data-testid="league-staff-amend-open">
        {firstMissing ? "Fehlende Teilnehmerliste nachtragen (Liga-Leitung)" : "Teilnehmerliste ändern (Liga-Leitung)"}
      </button>
    );
  }
  return (
    <form onSubmit={save} className="mt-5 space-y-3 rounded-sm border border-white/10 bg-white/[0.02] px-4 py-3" data-testid="league-staff-amend" noValidate>
      <p className="tls-type-small font-bold text-white">Teilnehmerliste nachtragen (Liga-Leitung)</p>
      {league.lineup_overdue ? <p className="tls-type-small text-warn" data-testid="league-staff-amend-overdue">Die Frist ist vorbei, die Seite hat nicht nachgetragen. Das Ergebnis bleibt gültig.</p> : null}
      <div role="group" aria-label="Seite" className="grid grid-cols-2 gap-2">
        {sides.map((row) => (
          <button key={row.registration_id} type="button" aria-pressed={side === row.registration_id} onClick={() => pick(row.registration_id)}
            className={`min-h-[44px] min-w-0 rounded-sm border px-3 py-2 tls-type-small font-bold ${side === row.registration_id ? "border-brand bg-brand/15 text-white" : "border-white/15 text-white/70"}`}
            data-testid={`league-staff-amend-side-${row.registration_id}`}>
            <span className={`block ${nameWrapClass(row.name)}`}><BreakableName>{row.name}</BreakableName>{(league.lineups_missing || []).includes(row.registration_id) ? " · fehlt" : ""}</span>
          </button>
        ))}
      </div>
      <ParticipantsPicker key={side} roster={league.rosters[side] || []} value={list} league={league} onChange={setList} testId="league-staff-amend-participants" />
      <label className="block">
        <span className="mb-1.5 block tls-type-label text-white/60">Grund (steht im Protokoll)</span>
        <input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} className="input" placeholder="z. B. Screenshot aus dem Matchchat" data-testid="league-staff-amend-reason" />
      </label>
      {error && <p className="tls-type-small text-warn" role="alert" data-testid="league-staff-amend-error">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button disabled={busy} className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm tls-type-label disabled:opacity-50" data-testid="league-staff-amend-save">
          Liste speichern
        </button>
        <button type="button" onClick={() => setOpen(false)} className="tls-btn tls-btn--quiet min-h-[44px] px-4 py-2 rounded-sm tls-type-label">
          Abbrechen
        </button>
      </div>
    </form>
  );
}

/** Turnierleitung (#1650): die Aufstellung einer Seite jederzeit nachtragen oder ändern - mit Grund fürs Protokoll. */
function MapStaffLineupAmend({ league, busy = false, onSave }) {
  const games = league?.games || [];
  const sides = league?.sides || [];
  const firstMissing = (league?.lineups_missing || [])[0];
  const [open, setOpen] = useState(false);
  const [side, setSide] = useState(firstMissing || sides[0]?.registration_id || "");
  const [lineups, setLineups] = useState(() => sideLineups(games, firstMissing || sides[0]?.registration_id));
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  if (!games.length || !Object.keys(league?.rosters || {}).length) return null;
  const pick = (next) => {
    setSide(next);
    setLineups(sideLineups(games, next));
    setError("");
  };
  const save = async (event) => {
    event.preventDefault();
    const rows = games.map((game) => ({ position: game.position, lineup: lineups[game.position] || [] }));
    const problem = gamesProblem(rows, league, { needMaps: false });
    if (problem) {
      setError(problem);
      return;
    }
    if (reason.trim().length < 5) {
      setError("Bitte kurz den Grund angeben (mindestens 5 Zeichen) – er steht im Protokoll.");
      return;
    }
    setError("");
    const done = await onSave({ games: rows, registration_id: side, reason: reason.trim() });
    if (done !== false) setOpen(false);
  };
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="mt-4 tls-type-small font-bold text-white/60 underline underline-offset-2 hover:text-white" data-testid="league-staff-amend-open">
        {firstMissing ? "Fehlende Aufstellung nachtragen (Turnierleitung)" : "Aufstellung ändern (Turnierleitung)"}
      </button>
    );
  }
  return (
    <form onSubmit={save} className="mt-5 space-y-3 rounded-sm border border-white/10 bg-white/[0.02] px-4 py-3" data-testid="league-staff-amend" noValidate>
      <p className="tls-type-small font-bold text-white">Aufstellung nachtragen (Turnierleitung)</p>
      <div role="group" aria-label="Seite" className="grid grid-cols-2 gap-2">
        {sides.map((row) => (
          <button key={row.registration_id} type="button" aria-pressed={side === row.registration_id} onClick={() => pick(row.registration_id)}
            className={`min-h-[44px] min-w-0 rounded-sm border px-3 py-2 tls-type-small font-bold ${side === row.registration_id ? "border-brand bg-brand/15 text-white" : "border-white/15 text-white/70"}`}
            data-testid={`league-staff-amend-side-${row.registration_id}`}>
            <span className={`block ${nameWrapClass(row.name)}`}><BreakableName>{row.name}</BreakableName>{(league.lineups_missing || []).includes(row.registration_id) ? " · fehlt" : ""}</span>
          </button>
        ))}
      </div>
      {games.map((game) => (
        <LineupPicker key={`${side}-${game.position}`} roster={league.rosters[side] || []} value={lineups[game.position] || []} size={league.team_size}
          label={`Map ${game.position} · ${game.map_name || "Map"}`} testId={`league-staff-amend-lineup-${game.position}`}
          onChange={(lineup) => setLineups((current) => followLineups(current, game.position, lineup))} />
      ))}
      <label className="block">
        <span className="mb-1.5 block tls-type-label text-white/60">Grund (steht im Protokoll)</span>
        <input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} className="input" placeholder="z. B. per Discord nachgereicht" data-testid="league-staff-amend-reason" />
      </label>
      {error && <p className="tls-type-small text-warn" role="alert" data-testid="league-staff-amend-error">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button disabled={busy} className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm tls-type-label disabled:opacity-50" data-testid="league-staff-amend-save">
          Aufstellung speichern
        </button>
        <button type="button" onClick={() => setOpen(false)} className="tls-btn tls-btn--quiet min-h-[44px] px-4 py-2 rounded-sm tls-type-label">
          Abbrechen
        </button>
      </div>
    </form>
  );
}
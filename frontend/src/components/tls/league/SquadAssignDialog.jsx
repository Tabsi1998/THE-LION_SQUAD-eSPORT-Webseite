import { useCallback, useEffect, useId, useState } from "react";
import { AlertTriangle, Check, Users } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { missingIdsLine } from "@/lib/leagueIds";
import { personName } from "./squadRoles";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { nameWrapClass } from "@/lib/headName";
import { BreakableName } from "@/components/tls/BreakableName";

// „Co-Team zuteilen“ (docs/LIGA.md, #1649, Teil von #1623): die Turnierleitung wählt erst das Hauptteam, dann eines
// seiner Co-Teams. Der Server prüft alles (gehört zum Team, aktiv, Spiel, Kader, Staffel voll, zwei Co-Teams desselben
// Teams) und schickt die Gründe vorab mit - ein Co-Team, das nicht geht, steht mit dem Grund da und ist nicht wählbar.

// Mindestlänge des Grunds wie im Eingang (``REASON_MIN`` im Server).
const DEVIATION_MIN = 5;

export function canAssignSquads(tournament) {
  if (!tournament || (tournament.team_mode || "solo") === "solo") return false;
  return tournament.format === "league" || Boolean(tournament.league_context);
}

function seatsText(data) {
  if (!data) return "";
  const parts = [`Mindestkader ${data.min_squad_size}`];
  if (data.max_participants) parts.push(`${data.seats_taken} von ${data.max_participants} Plätzen belegt`);
  return parts.join(" · ");
}

function rolesLine(squad) {
  const parts = [];
  if (squad.captain) parts.push(`Captain ${personName(squad.captain)}`);
  if (squad.vice_captain) parts.push(`Vertreter ${personName(squad.vice_captain)}`);
  return parts.length ? parts.join(" · ") : "ohne Captain – die Teamleitung handelt";
}

/** Spiel-ID je Spieler (#2108): wer sie hat, wem sie fehlt - eine fehlende ID warnt, hält das Zuteilen aber nicht auf. */
function SquadIds({ players = [], label, squadId }) {
  if (!players.length) return null;
  const warning = missingIdsLine(players, label || "Spiel-ID");
  return (
    <span className="mt-1.5 block" data-testid={`squad-assign-ids-${squadId}`}>
      <span className="flex flex-wrap gap-1">
        {players.map((player) => (
          <span key={player.id} className={`inline-flex max-w-full items-center gap-1 rounded-sm border px-1.5 py-0.5 tls-type-small ${player.ok ? "border-white/10 text-white/70" : "border-warn/40 text-warn"}`}
            data-state={player.state}>
            {player.ok ? <Check className="h-3 w-3 shrink-0 text-ok" aria-hidden="true" /> : <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />}
            <span className={nameWrapClass(player.name)}><BreakableName>{player.name}</BreakableName></span>
            <span className="min-w-0 font-mono text-white/45 [overflow-wrap:anywhere]">{player.ok ? player.text : "keine ID"}</span>
          </span>
        ))}
      </span>
      {warning ? <span className="mt-1 block tls-type-small text-warn break-words [overflow-wrap:anywhere]" data-testid={`squad-assign-ids-warning-${squadId}`}>{warning}</span> : null}
    </span>
  );
}

// ``triggerClassName``: Aussehen des Knopfs „Co-Team zuteilen“ - die Staffel-Seite der Liga-Verwaltung (#2262) stellt ihn breit
// und mit 44 px Tippfläche hin.
export function SquadAssignDialog({ tournament, onAssigned, triggerClassName = "" }) {
  const titleId = useId();
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [teamId, setTeamId] = useState("");
  const [squadId, setSquadId] = useState("");
  const [query, setQuery] = useState("");
  const [deviation, setDeviation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoadError("");
    try {
      const { data: rows } = await api.get(`/tournaments/${tournament.id}/squad-candidates`);
      setData(rows);
    } catch (err) {
      setData(null);
      setLoadError(formatRequestError(err, "Co-Teams lassen sich gerade nicht laden."));
    }
  }, [tournament.id]);

  useEffect(() => {
    if (open) load();
  }, [open, load]);

  // Beim Öffnen steht der Fokus im Dialog - Tastatur und Vorleser beginnen dort, nicht auf der Seite dahinter. Tab
  // bleibt darin, die Seite ist gesperrt, Escape schließt (nicht während des Speicherns) und gibt den Fokus zurück (#2412).
  const dialogRef = useModalBehavior(open, () => { if (!busy) setOpen(false); }, { focusContainer: true });

  const start = () => {
    setTeamId("");
    setSquadId("");
    setQuery("");
    setDeviation("");
    setError("");
    setOpen(true);
  };

  const teams = data?.teams || [];
  const needle = query.trim().toLowerCase();
  const shownTeams = needle
    ? teams.filter((team) => `${team.name || ""} ${team.tag || ""}`.toLowerCase().includes(needle))
    : teams;
  const team = teams.find((row) => row.id === teamId) || null;
  const squad = team?.squads.find((row) => row.id === squadId) || null;
  // Liga-Regeln (#2539, Nr. 226): Darf das Co-Team nur mit Grund in diese Staffel, sagt der Server den Satz vorab - „Zuteilen“ erst mit Grund.
  const reasonText = deviation.trim().replace(/\s+/g, " ");
  const reasonMissing = Boolean(squad?.reason_needed) && reasonText.length < DEVIATION_MIN;

  const pickTeam = (id) => {
    setTeamId(id);
    setSquadId("");
    setDeviation("");
    setError("");
  };

  const submit = async () => {
    if (!team || !squad || reasonMissing) return;
    setBusy(true);
    setError("");
    try {
      const payload = { team_id: team.id, squad_id: squad.id, ...(squad.reason_needed ? { deviation_reason: reasonText } : {}) };
      const { data: done } = await api.post(`/tournaments/${tournament.id}/squad-registrations`, payload);
      toast.success(`${squad.display_name} ist in der Staffel.`);
      const missing = done?.ids_missing || [];
      if (missing.length) {
        toast.warning(`${data?.id_label || "Spiel-ID"} fehlt: ${missing.join(", ")} – sie und die Teamleitung haben einen Hinweis bekommen.`, { duration: 9000 });
      }
      setOpen(false);
      onAssigned?.();
    } catch (err) {
      setError(formatRequestError(err, "Das Co-Team konnte nicht zugeteilt werden."));
      load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button type="button" onClick={start} data-testid="squad-assign-open" className={triggerClassName || "tls-btn tls-btn--secondary inline-flex items-center gap-2 rounded-sm px-4 py-2 tls-type-label"}>
        <Users className="h-4 w-4" /> Co-Team zuteilen
      </button>
      {open ? (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 p-4 sm:items-center">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            data-testid="squad-assign-dialog"
            ref={dialogRef}
            tabIndex={-1}
            className="outline-none flex max-h-[90vh] w-full max-w-lg min-w-0 flex-col rounded-sm border border-white/10 bg-[#121212] shadow-xl"
          >
            <div className="shrink-0 border-b border-white/10 p-4">
              <h2 id={titleId} className="tls-type-section text-white">Co-Team zuteilen</h2>
              <p className="mt-1 tls-type-small text-white/60">
                {team ? "Schritt 2 von 2: Welches Co-Team spielt in dieser Staffel?" : "Schritt 1 von 2: Zu welchem Team gehört das Co-Team?"}
              </p>
              {data ? <p className="mt-1 tls-type-small text-white/45" data-testid="squad-assign-seats">{seatsText(data)}</p> : null}
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto p-4 tls-type-small text-white/85">
              {loadError ? (
                <div className="space-y-3">
                  <p role="alert" className="text-warn">{loadError}</p>
                  <button type="button" onClick={load} data-testid="squad-assign-reload" className="tls-btn tls-btn--secondary min-h-[44px] rounded-sm px-4 py-2 tls-type-label">
                    Erneut laden
                  </button>
                </div>
              ) : null}
              {!data && !loadError ? <p className="text-white/50">Lade Co-Teams …</p> : null}

              {data && !team ? (
                <fieldset className="min-w-0 space-y-2">
                  <legend className="sr-only">Team wählen</legend>
                  {teams.length > 6 ? (
                    <input
                      value={query}
                      onChange={(event) => setQuery(event.target.value)}
                      aria-label="Team suchen"
                      placeholder="Team suchen"
                      data-testid="squad-assign-search"
                      className="mb-1 w-full rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 text-sm text-white placeholder:text-white/35 focus:border-[#29B6E8]/60 focus:outline-none"
                    />
                  ) : null}
                  {shownTeams.map((row) => {
                    const free = row.squads.filter((entry) => entry.problems.length === 0).length;
                    return (
                      <label key={row.id} aria-label={row.name} className="flex min-w-0 cursor-pointer items-center gap-3 rounded-sm border border-white/10 bg-[#0A0A0A] p-3 hover:border-white/25">
                        <input type="radio" name="squad-assign-team" value={row.id} checked={teamId === row.id} onChange={() => pickTeam(row.id)} className="accent-[#29B6E8]" data-testid={`squad-assign-team-${row.id}`} />
                        <span className="min-w-0 flex-1">
                          <span className={`block ${nameWrapClass(row.name)} font-bold text-white`}><BreakableName>{row.name}</BreakableName>{row.tag ? <span className="ml-2 tls-type-small text-[#29B6E8]">[{row.tag}]</span> : null}</span>
                          <span className="block tls-type-small text-white/50">
                            {row.in_staffel ? "hat schon ein Co-Team in dieser Staffel" : `${row.squads.length} ${row.squads.length === 1 ? "Co-Team" : "Co-Teams"}, ${free} zuteilbar`}
                          </span>
                        </span>
                      </label>
                    );
                  })}
                  {shownTeams.length === 0 ? (
                    <p className="text-white/50">{teams.length === 0 ? "Noch kein Team hat ein aktives Co-Team. Co-Teams legt die Teamleitung im Profil unter „Teams“ an." : "Kein Team passt zur Suche."}</p>
                  ) : null}
                </fieldset>
              ) : null}

              {team ? (
                <fieldset className="min-w-0 space-y-2">
                  <legend className="mb-2 tls-type-small font-bold text-white/60 break-words">{team.name}</legend>
                  {team.squads.map((row) => {
                    const blocked = row.problems.length > 0;
                    return (
                      <label key={row.id} className={`flex min-w-0 items-start gap-3 rounded-sm border bg-[#0A0A0A] p-3 ${blocked ? "border-white/5 opacity-70" : "cursor-pointer border-white/10 hover:border-white/25"}`}>
                        <input type="radio" name="squad-assign-squad" value={row.id} disabled={blocked} checked={squadId === row.id} onChange={() => { setSquadId(row.id); setDeviation(""); setError(""); }} className="mt-1 accent-[#29B6E8]" data-testid={`squad-assign-squad-${row.id}`} />
                        <span className="min-w-0 flex-1">
                          <span className="block font-bold text-white break-words [overflow-wrap:anywhere]">{row.display_name}</span>
                          <span className="block tls-type-small text-white/55">{row.member_count} im Kader · {rolesLine(row)}</span>
                          <SquadIds players={row.players} label={data.id_label} squadId={row.id} />
                          {row.problems.map((text) => (
                            <span key={text} className="mt-1 block tls-type-small text-warn break-words [overflow-wrap:anywhere]">{text}</span>
                          ))}
                          {/* Alter und Plattform (#2270, #2313): wer hier nicht spielen darf - ein Hinweis, das Zuteilen geht trotzdem. */}
                          {!blocked && row.shortfall ? (
                            <span className="mt-1 block tls-type-small text-warn break-words [overflow-wrap:anywhere]" data-testid={`squad-assign-shortfall-${row.id}`}>{row.shortfall}</span>
                          ) : null}
                          {!blocked && row.notes?.length ? (
                            <span className="mt-1 block tls-type-small text-warn" data-testid={`squad-assign-notes-${row.id}`}>
                              {row.notes.map((text) => <span key={text} className="block break-words [overflow-wrap:anywhere]">{text}</span>)}
                            </span>
                          ) : null}
                          {/* Liga-Regeln (#2539): in diese Staffel nur mit Grund - wie im Eingang. */}
                          {!blocked && row.reason_needed ? (
                            <span className="mt-1 block tls-type-small text-white/60 break-words [overflow-wrap:anywhere]" id={`squad-assign-rule-${row.id}`} data-testid={`squad-assign-rule-${row.id}`}>{row.reason_needed}</span>
                          ) : null}
                        </span>
                      </label>
                    );
                  })}
                </fieldset>
              ) : null}
              {squad?.reason_needed ? (
                <label className="mt-3 block min-w-0">
                  <span className="mb-1 block tls-type-small font-bold text-white/70">Grund für diese Liga</span>
                  <textarea value={deviation} onChange={(event) => setDeviation(event.target.value)} rows={2} maxLength={500}
                    placeholder="z. B. Absprache mit dem Team, Liga 1 ist voll" data-testid="squad-assign-deviation"
                    aria-describedby={`squad-assign-rule-${squad.id}`}
                    className="w-full rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 text-sm text-white placeholder:text-white/35 focus:border-[#29B6E8]/60 focus:outline-none" />
                  <span className="mt-1 block tls-type-small text-white/45">Mindestens {DEVIATION_MIN} Zeichen. Der Grund steht an der Zuteilung und im Protokoll.</span>
                </label>
              ) : null}
              {error ? <p role="alert" data-testid="squad-assign-error" className="mt-3 tls-type-small text-warn break-words">{error}</p> : null}
            </div>

            <div className="flex shrink-0 flex-wrap justify-end gap-2 border-t border-white/10 p-4">
              {team ? (
                <button type="button" onClick={() => pickTeam("")} disabled={busy} className="tls-btn tls-btn--quiet mr-auto min-h-[44px] rounded-sm px-4 py-2 tls-type-label">
                  Anderes Team
                </button>
              ) : null}
              <button type="button" onClick={() => setOpen(false)} disabled={busy} className="tls-btn tls-btn--quiet min-h-[44px] rounded-sm px-4 py-2 tls-type-label">
                Abbrechen
              </button>
              <button type="button" onClick={submit} disabled={busy || !squad || reasonMissing} data-testid="squad-assign-confirm" className="tls-btn tls-btn--primary min-h-[44px] rounded-sm px-4 py-2 tls-type-label disabled:opacity-50">
                {busy ? "Teile zu …" : "Zuteilen"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}

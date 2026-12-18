import { useCallback, useEffect, useState } from "react";
import { api, formatRequestError, resolveMediaUrl } from "@/lib/api";
import { loadOk, toastLoadFailed } from "@/lib/loadProblem";
import { gameOptionLabel, selectableGames } from "@/lib/gameLabels";
import { shortageAfter, shortageWarning } from "@/lib/squadShortage";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { HelpLink } from "@/components/tls/HelpLink";
import { TourButton } from "@/components/tls/TourButton";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { toast } from "sonner";
import { Link, useSearchParams } from "react-router-dom";
import { Check, Pencil, Plus, Trash2, UserPlus, Users, X } from "lucide-react";
import { useOptionalAuth } from "@/context/AuthContext";
import { TEAM_ROLE_LABELS } from "./constants";
import { DissolvedTeamRow } from "@/pages/public/team/DissolvedTeams";
import { SQUAD_ROLES, isLocked, roleChoices, roleOf, rolesSummary, squadGameLabel, squadStatusLabel } from "@/components/tls/league/squadRoles";
import { SquadEligibilityPanel } from "@/components/tls/league/SquadEligibilityPanel";
import { SquadApplicationStatus } from "@/components/tls/league/application/SquadApplicationStatus";
import { requirementHint } from "@/lib/leagueEligibility";
import { nameWrapClass } from "@/lib/headName";

const emptySquad = {
  name: "",
  description: "",
  game_id: "",
  member_ids: [],
  status: "active",
  captain_id: "",
  vice_captain_id: "",
};
import { Field, Input, Row } from "./fields";
import { BreakableName } from "@/components/tls/BreakableName";

export function TeamsPanel() {
  const [teams, setTeams] = useState([]);
  const [invites, setInvites] = useState([]);
  const [dissolved, setDissolved] = useState([]);
  const [activeId, setActiveId] = useState("");
  const [squads, setSquads] = useState([]);
  const [games, setGames] = useState([]);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [applications, setApplications] = useState([]);
  const [startRights, setStartRights] = useState([]);
  const confirm = useConfirm();
  const myId = useOptionalAuth()?.user?.id || "";
  // „Co-Teams verwalten“ auf der Teamseite (#2110) öffnet hier genau dieses Team (?team=<id>).
  const [searchParams] = useSearchParams();
  const wantedTeam = searchParams.get("team") || "";

  const activeTeam = teams.find((t) => t.id === activeId);
  // Co-Teams pflegen auch, wer nur die Freigabe „Turnierleitung“ hat (#2202).
  const canEditSquads = Boolean(activeTeam?.can_manage || activeTeam?.can_edit_team);

  const loadTeams = useCallback(async () => {
    const { data } = await api.get("/teams/my");
    setTeams(data || []);
    const wanted = (data || []).some((team) => team.id === wantedTeam) ? wantedTeam : "";
    setActiveId((cur) => cur || wanted || data?.[0]?.id || "");
  }, [wantedTeam]);

  const loadInvites = useCallback(async () => {
    const { data } = await api.get("/teams/invites/my");
    setInvites(data || []);
  }, []);

  // Aufgelöste Teams (#2128, TM8): nur für die frühere Teamleitung, bis die Frist vorbei ist.
  const loadDissolved = useCallback(() => {
    api.get("/teams/dissolved/mine").then(({ data }) => { setDissolved(Array.isArray(data) ? data : []); loadOk("Aufgelöste Teams konnten nicht geladen werden."); }).catch(toastLoadFailed("Aufgelöste Teams konnten nicht geladen werden."));
  }, []);

  // Stand der Liga-Anmeldungen (#2205): nur die eigenen Co-Teams, kein Fehler, wenn er nicht kommt.
  const loadApplications = useCallback(() => {
    const keep = (answer) => {
      setApplications(answer?.data?.items || []);
      // Startrechte (#1627, F.2a): Prognose bzw. bestätigtes Startrecht, solange es die Folge-Season noch nicht gibt.
      setStartRights(answer?.data?.start_rights || []);
    };
    // Bewusst still: der Stand der Liga-Anmeldungen ist eine Zugabe; ohne ihn steht die Teamliste wie bisher.
    Promise.resolve(api.get("/me/league-applications")).then(keep).catch(() => {});
  }, []);

  const loadMeta = useCallback(() => {
    api.get("/games").then(({ data }) => { setGames(Array.isArray(data) ? data : []); loadOk("Die Spiele für die Auswahl konnten nicht geladen werden."); }).catch(toastLoadFailed("Die Spiele für die Auswahl konnten nicht geladen werden."));
  }, []);

  useEffect(() => {
    loadTeams().catch(() => toast.error("Teams konnten nicht geladen werden."));
    loadInvites().then(() => loadOk("Deine Team-Einladungen konnten nicht geladen werden.")).catch(toastLoadFailed("Deine Team-Einladungen konnten nicht geladen werden."));
    loadDissolved();
    loadMeta();
    loadApplications();
  }, [loadApplications, loadDissolved, loadInvites, loadMeta, loadTeams]);
  useApiInvalidation(() => {
    loadTeams();
    loadInvites();
    loadDissolved();
    loadMeta();
  }, ["teams", "games", "admin/notifications"]);

  const loadSquads = useCallback(() => {
    if (!activeId) {
      setSquads([]);
      return;
    }
    return api.get(`/teams/${activeId}/squads`)
      .then(({ data }) => setSquads(data || []))
      .catch(() => setSquads([]));
  }, [activeId]);

  useEffect(() => { loadSquads(); }, [loadSquads]);
  useApiInvalidation(loadSquads, ["teams"]);

  const saveSquad = async (e) => {
    e.preventDefault();
    if (!canEditSquads) return;
    setSaving(true);
    try {
      const payload = {
        ...editing,
        description: editing.description || null,
        game_id: editing.game_id || null,
        member_ids: editing.member_ids || [],
      };
      delete payload.members;
      // Altfelder alter Co-Teams (#2128, TM3): bleiben gespeichert, das Formular schickt sie nicht mit.
      delete payload.tournament_id;
      delete payload.season_id;
      delete payload.game;
      // Captain und Vertreter (#1649): nur geänderte Rollen mitschicken - sonst überschriebe ein alter Stand eine
      // Neuvergabe, die jemand anderes inzwischen gespeichert hat. Leer heißt „niemand“ (dann handelt die Teamleitung).
      const original = editing.id ? squads.find((squad) => squad.id === editing.id) : null;
      for (const role of SQUAD_ROLES) {
        const next = editing[role.field] || null;
        if (next === (original?.[role.field] || null)) delete payload[role.field];
        else payload[role.field] = next;
      }
      // Kader unter Mindestgröße (#2202): Das Speichern bleibt möglich, die Rückfrage sagt vorher, was es bewirkt.
      const shortage = original ? shortageAfter(original, payload.member_ids) : null;
      if (shortage && !await confirm({
        title: "Kader wird zu klein",
        description: shortageWarning([shortage]),
        confirmLabel: "Trotzdem speichern",
      })) return;
      if (editing.id) await api.patch(`/teams/${activeTeam.id}/squads/${editing.id}`, payload);
      else await api.post(`/teams/${activeTeam.id}/squads`, payload);
      toast.success("Co-Team gespeichert.");
      setEditing(null);
      loadSquads();
      loadTeams();
    } catch (err) {
      toast.error(formatRequestError(err, "Co-Team konnte nicht gespeichert werden.", { name: editing.name }));
    } finally {
      setSaving(false);
    }
  };

  const deleteSquad = async (squad) => {
    if (!await confirm({
      title: "Co-Team löschen?",
      description: `Co-Team „${squad.name}“ wirklich löschen?`,
      confirmLabel: "Löschen",
    })) return;
    try {
      await api.delete(`/teams/${activeTeam.id}/squads/${squad.id}`);
      toast.success("Co-Team gelöscht.");
      setSquads((rows) => rows.filter((s) => s.id !== squad.id));
      loadTeams();
    } catch (err) {
      toast.error(formatRequestError(err, "Co-Team konnte nicht gelöscht werden."));
    }
  };

  // Rolle abgeben (#2110): Captain oder Vertreter geben die eigene Rolle selbst ab; die Teamleitung vergibt neu.
  const resignRole = async (squad, role) => {
    if (!await confirm({
      title: `${role.label} abgeben?`,
      description: `Du bist danach nicht mehr ${role.label} von „${squad.name}“. Die Teamleitung bekommt Bescheid und vergibt die Rolle neu – bis dahin handelt ${role.field === "captain_id" ? "der Vertreter" : "der Captain"} oder, ohne beide, die Teamleitung.`,
      confirmLabel: "Rolle abgeben",
    })) return;
    try {
      await api.put(`/teams/${activeTeam.id}/squads/${squad.id}/roles`, { [role.field]: null });
      toast.success(`Du bist nicht mehr ${role.label} von „${squad.name}“.`);
      loadSquads();
    } catch (err) {
      toast.error(formatRequestError(err, "Rolle konnte nicht abgegeben werden."));
    }
  };

  const toggleMember = (uid) => {
    setEditing((f) => {
      // Wer Captain oder Vertreter ist, bleibt im Kader, bis die Rolle neu vergeben ist (#1649).
      if (f.member_ids?.includes(uid) && isLocked(f, uid)) return f;
      return {
        ...f,
        member_ids: f.member_ids?.includes(uid)
          ? f.member_ids.filter((x) => x !== uid)
          : [...(f.member_ids || []), uid],
      };
    });
  };

  const actOnInvite = async (invite, action) => {
    try {
      await api.post(`/teams/invites/${invite.id}/${action}`);
      toast.success(action === "accept" ? "Team-Einladung angenommen." : "Team-Einladung abgelehnt.");
      setInvites((rows) => rows.filter((row) => row.id !== invite.id));
      loadTeams();
    } catch (err) {
      toast.error(formatRequestError(err, "Einladung konnte nicht verarbeitet werden."));
    }
  };

  return (
    <div className="space-y-6" data-testid="profile-teams-tab">
      <div className="border border-white/10 bg-[#121212] rounded-sm p-5 flex items-center justify-between gap-4 flex-wrap">
        <div>
          <div className="tls-type-label text-brand">Team-Verwaltung</div>
          <h2 className="tls-type-section mt-1">Meine Teams</h2>
          <p className="tls-type-small text-white/55 mt-1">Teams sind deine Organisation, Co-Teams die feste Aufstellung für ein Spiel.</p>
        </div>
        <Link to="/teams" className="inline-flex items-center gap-2 px-4 py-2 border border-brand/40 text-brand tls-type-label rounded-sm hover:bg-brand/10">
          <Plus className="w-3.5 h-3.5" /> Team erstellen
        </Link>
      </div>

      {invites.length > 0 && (
        <div className="border border-brand/25 bg-brand/5 rounded-sm p-5">
          <div className="flex items-center gap-2 tls-type-label text-brand">
            <UserPlus className="w-4 h-4" /> Offene Team-Einladungen
          </div>
          <div className="mt-4 grid md:grid-cols-2 gap-3">
            {invites.map((invite) => (
              <div key={invite.id} className="border border-white/10 bg-[#121212] rounded-sm p-4">
                <div className="tls-type-small text-white/45">Einladung von {invite.inviter?.display_name || invite.inviter?.username || "Teamleitung"}</div>
                <div className="mt-1 font-black">{invite.team?.name || "Team"}</div>
                {invite.team?.tag && <div className="tls-type-small text-brand font-bold">[{invite.team.tag}]</div>}
                <div className="mt-4 flex flex-wrap gap-2">
                  <button type="button" onClick={() => actOnInvite(invite, "accept")} className="tls-btn tls-btn--primary inline-flex items-center gap-1.5 px-3 py-2 rounded-sm tls-type-label">
                    <Check className="w-3.5 h-3.5" /> Annehmen
                  </button>
                  <button type="button" onClick={() => actOnInvite(invite, "decline")} className="inline-flex items-center gap-1.5 px-3 py-2 border border-white/15 text-white/60 rounded-sm tls-type-label hover:text-white">
                    <X className="w-3.5 h-3.5" /> Ablehnen
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Solo-Ligen (#1629, P4, S9): die eigenen Anmeldungen und Startrechte als Spieler - ohne Co-Team, darum über der Teamliste. Auch
          wer kein Team hat, sagt hier zu oder meldet sich ab (die neue Season ist oft noch nicht veröffentlicht). */}
      {applications.some((row) => !row.squad_id) || startRights.some((row) => !row.squad_id) ? (
        <div className="border border-white/10 bg-[#121212] rounded-sm p-5" data-testid="profile-solo-leagues">
          <div className="tls-type-label text-brand">Als Spieler</div>
          <p className="mt-1 tls-type-small text-white/55">Solo-Ligen: Hier spielst du für dich selbst – ohne Team und Co-Team.</p>
          <SquadApplicationStatus solo items={applications.filter((row) => !row.squad_id)}
            outlook={startRights.filter((row) => !row.squad_id)} onChanged={loadApplications} />
        </div>
      ) : null}

      {dissolved.length > 0 && (
        <div className="border border-white/10 bg-[#121212] rounded-sm p-5" data-testid="dissolved-teams">
          <div className="tls-type-label text-white/55">Aufgelöste Teams</div>
          <p className="mt-1 tls-type-body text-white/55">Als frühere Teamleitung kannst du sie zurückholen – mit allen, die dabei waren, und einem neuen Beitrittscode.</p>
          <div className="mt-3 space-y-2">
            {dissolved.map((team) => <DissolvedTeamRow key={team.id} team={team} onRestored={() => { loadDissolved(); loadTeams(); }} />)}
          </div>
        </div>
      )}

      {teams.length === 0 ? (
        <div className="border border-dashed border-white/15 rounded-sm p-12 text-center text-white/45">
          <Users className="w-10 h-10 mx-auto opacity-40 mb-3" />
          <div className="tls-type-card">Noch kein Team</div>
          <Link to="/teams" className="tls-btn tls-btn--primary mt-4 inline-flex px-4 py-2 tls-type-label rounded-sm">Team erstellen oder beitreten</Link>
        </div>
      ) : (
        <div className="grid lg:grid-cols-[300px_1fr] gap-5">
          <div className="space-y-2">
            {teams.map((team) => (
              <button
                key={team.id}
                type="button"
                onClick={() => setActiveId(team.id)}
                aria-pressed={activeId === team.id}
                className={`w-full text-left border rounded-sm p-3 bg-[#121212] flex items-center gap-3 ${activeId === team.id ? "border-brand" : "border-white/10 hover:border-white/25"}`}
                data-testid={`profile-team-${team.id}`}
              >
                <div className="w-12 h-12 bg-[#0A0A0A] border border-white/10 rounded-sm overflow-hidden flex items-center justify-center shrink-0">
                  {team.logo_url ? <img src={resolveMediaUrl(team.logo_url)} alt="" className="w-full h-full object-cover" /> : <span className="font-black text-brand">{team.tag}</span>}
                </div>
                <div className="min-w-0">
                  <div className={`font-bold ${nameWrapClass(team.name)}`}><BreakableName>{team.name}</BreakableName></div>
                  <div className="tls-type-label text-white/45">{TEAM_ROLE_LABELS[team.my_role] || team.my_role}{team.squad_count ? ` · ${team.squad_count} ${team.squad_count === 1 ? "Co-Team" : "Co-Teams"}` : ""}</div>
                </div>
              </button>
            ))}
          </div>

          <div className="border border-white/10 bg-[#121212] rounded-sm p-5">
            {activeTeam && (
              <>
                {activeTeam.banner_url && (
                  <div className="relative -mx-5 -mt-5 mb-5 h-32 overflow-hidden border-b border-white/10">
                    <img src={resolveMediaUrl(activeTeam.banner_url)} alt="" className="w-full h-full object-cover opacity-80" />
                    <div className="absolute inset-0 bg-linear-to-t from-[#121212] to-transparent" />
                  </div>
                )}
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div>
                    <div className="tls-type-label text-brand">[{activeTeam.tag}]</div>
                    <h3 className="tls-type-section">{activeTeam.name}</h3>
                    <div className="tls-type-small text-white/50 mt-1">{activeTeam.members?.length || 0} Mitglieder · Deine Rolle: {TEAM_ROLE_LABELS[activeTeam.my_role] || activeTeam.my_role}</div>
                    {canEditSquads && <div className="mt-2 tls-type-small text-brand">Du kannst für dieses Team Co-Teams erstellen und bearbeiten.</div>}
                  </div>
                  <div className="flex items-center gap-2">
                    <HelpLink thema="team-und-co-team" schritt="co-team-anlegen" />
                    {canEditSquads ? <TourButton id="co-team" /> : null}
                    <Link to={`/teams/${activeTeam.id}`} className="px-3 py-2 border border-white/15 text-white/70 hover:text-white rounded-sm tls-type-label">Teamseite</Link>
                    {canEditSquads && (
                      <button type="button" onClick={() => setEditing({ ...emptySquad, member_ids: activeTeam.member_ids || [] })} data-testid="squad-create-open" className="tls-btn tls-btn--primary px-3 py-2 rounded-sm tls-type-label inline-flex items-center gap-1">
                        <Plus className="w-3.5 h-3.5" /> Co-Team
                      </button>
                    )}
                  </div>
                </div>

                <div className="mt-5 grid sm:grid-cols-2 gap-3">
                  {squads.map((squad) => (
                    <div key={squad.id} className="border border-white/10 bg-[#0A0A0A] rounded-sm p-4">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="tls-type-label text-brand">{squadStatusLabel(squad.status)}</div>
                          <h4 className="tls-type-card">{squad.name}</h4>
                        </div>
                        {canEditSquads && squad.can_edit !== false && (
                          <div className="flex gap-1">
                            <button type="button" onClick={() => setEditing({ ...emptySquad, ...squad })} className="p-1 text-white/45 hover:text-brand"><Pencil className="w-3.5 h-3.5" /></button>
                            <button type="button" onClick={() => deleteSquad(squad)} className="p-1 text-white/45 hover:text-live"><Trash2 className="w-3.5 h-3.5" /></button>
                          </div>
                        )}
                      </div>
                      <p className="tls-type-small text-white/55 mt-1" data-testid={`team-squad-game-${squad.id}`}>{squadGameLabel(squad)}</p>
                      {canEditSquads && squad.can_edit === false ? (
                        <p className="tls-type-small text-white/55 mt-1" data-testid={`team-squad-locked-${squad.id}`}>Spielt in einer laufenden Staffel: Kader und Rollen ändern jetzt nur die Teamleitung und die Liga-Leitung.</p>
                      ) : null}
                      {squad.description && <p className="tls-type-body text-white/55 mt-2">{squad.description}</p>}
                      <p className="tls-type-small text-white/55 mt-2 wrap-break-word" data-testid={`team-squad-roles-${squad.id}`}>{rolesSummary(squad, squad.members)}</p>
                      {roleOf(squad, myId) ? (
                        <button type="button" onClick={() => resignRole(squad, roleOf(squad, myId))} data-testid={`team-squad-resign-${squad.id}`}
                          className="tls-btn tls-btn--quiet mt-2 min-h-[44px] px-3 py-2 rounded-sm tls-type-label">
                          Rolle abgeben ({roleOf(squad, myId).label})
                        </button>
                      ) : null}
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {(squad.members || []).map((m) => {
                          const role = roleOf(squad, m.id);
                          return (
                            <span key={m.id} className={`px-2 py-1 border rounded-sm tls-type-small max-w-full ${nameWrapClass(m.display_name || m.username)} ${role ? "border-brand/40 text-brand" : "border-white/10 text-white/70"}`}>
                              {role && <abbr title={role.label} className="no-underline font-bold mr-1">{role.short}</abbr>}
                              <BreakableName>{m.display_name || m.username}</BreakableName>
                            </span>
                          );
                        })}
                      </div>
                      <SquadApplicationStatus items={applications.filter((row) => row.squad_id === squad.id)}
                        outlook={startRights.filter((row) => row.squad_id === squad.id)} onChanged={loadApplications} />
                      {squad.league_requirement ? <SquadEligibilityPanel teamId={activeId} squad={squad} /> : null}
                    </div>
                  ))}
                  {squads.length === 0 && <div className="sm:col-span-2 text-center py-10 text-white/35 border border-dashed border-white/10 rounded-sm">Noch keine Co-Teams für dieses Team.</div>}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {editing && activeTeam && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-xs p-4 overflow-y-auto">
          <form onSubmit={saveSquad} className="bg-[#121212] border border-white/10 rounded-sm w-full max-w-2xl mx-auto my-8">
            <div className="p-5 border-b border-white/10">
              <h3 className="tls-type-section">{editing.id ? "Co-Team bearbeiten" : "Co-Team erstellen"}</h3>
            </div>
            <div className="p-5 space-y-4">
              <Field label="Name"><Input value={editing.name} onChange={(v) => setEditing({ ...editing, name: v })} required testId="team-squad-name" /></Field>
              <Field label="Beschreibung"><textarea value={editing.description || ""} onChange={(e) => setEditing({ ...editing, description: e.target.value })} rows={3} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-white" /></Field>
              {/* Das Spiel zählt für die Discord-Rollen und die Liga (ein Co-Team mit anderem Spiel lässt sich nicht zuteilen). */}
              <Field label="Spiel">
                <select value={editing.game_id || ""} onChange={(e) => setEditing({ ...editing, game_id: e.target.value })} data-testid="team-squad-game" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm">
                  <option value="">Kein bestimmtes Spiel</option>
                  {/* Ein alter Freitext bleibt wählbar, bis jemand ein Spiel aus der Liste nimmt. */}
                  {editing.game_id && !games.some((game) => game.id === editing.game_id) ? <option value={editing.game_id}>{editing.game || `${editing.game_id} (nicht in der Liste)`}</option> : null}
                  {selectableGames(games, editing.game_id).map((game) => <option key={game.id} value={game.id}>{gameOptionLabel(game)}</option>)}
                </select>
                <span className="block mt-1 tls-type-small text-white/45" data-testid="team-squad-game-hint">Hauptspiel oder Version: In der Liga zählen beide als dasselbe Spiel.</span>
              </Field>
              <Field label="Kader" group>
                {/* Spielberechtigung (#2204): sagt vorab, was die Season verlangt - der Server prüft es beim Speichern. */}
                {requirementHint(editing.league_requirement) ? <p className="mb-2 tls-type-small text-white/55" data-testid="team-squad-requirement">{requirementHint(editing.league_requirement)}</p> : null}
                <div className="grid sm:grid-cols-2 gap-2">
                  {(activeTeam.members || []).map((m) => {
                    const checked = (editing.member_ids || []).includes(m.id);
                    const role = checked ? roleOf(editing, m.id) : null;
                    return (
                      <label key={m.id} className="flex items-center gap-2 border border-white/10 bg-[#0A0A0A] rounded-sm p-2 tls-type-small min-w-0">
                        <input type="checkbox" checked={checked} disabled={Boolean(role)} onChange={() => toggleMember(m.id)} className="accent-brand" data-testid={`team-squad-member-${m.id}`} />
                        <span className={nameWrapClass(m.display_name || m.username)}><BreakableName>{m.display_name || m.username}</BreakableName></span>
                        {role && <span className="ml-auto shrink-0 tls-type-label text-brand">{role.label}</span>}
                      </label>
                    );
                  })}
                </div>
              </Field>
              {/* Liga (#1649): Captain und Vertreter handeln für das Co-Team - Termin, Ergebnis, Einspruch. */}
              <div className="space-y-2">
                <Row>
                  {SQUAD_ROLES.map((role) => (
                    <Field key={role.field} label={role.label}>
                      <select
                        value={editing[role.field] || ""}
                        onChange={(e) => setEditing({ ...editing, [role.field]: e.target.value })}
                        data-testid={`team-squad-${role.field}`}
                        className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm"
                      >
                        <option value="">Niemand</option>
                        {roleChoices(editing.member_ids, activeTeam.members, role.field, editing).map((person) => (
                          <option key={person.id} value={person.id}>{person.name}</option>
                        ))}
                      </select>
                    </Field>
                  ))}
                </Row>
                <p className="tls-type-small text-white/45">
                  Captain und Vertreter vereinbaren in der Liga Termine, melden und bestätigen Ergebnisse. Ohne beide macht das die Teamleitung.
                  Wer eine Rolle hat, bleibt im Kader, bis du die Rolle jemand anderem gibst.
                </p>
              </div>
              <Field label="Status">
                <select value={editing.status || "active"} onChange={(e) => setEditing({ ...editing, status: e.target.value })} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm">
                  <option value="active">Aktiv</option>
                  <option value="archived">Archiviert</option>
                </select>
              </Field>
            </div>
            <div className="flex justify-end gap-2 p-5 border-t border-white/10">
              <button type="button" onClick={() => setEditing(null)} className="px-4 py-2 border border-white/10 text-white/60 rounded-sm tls-type-label">Abbrechen</button>
              <button disabled={saving} className="tls-btn tls-btn--primary px-5 py-2 rounded-sm tls-type-label disabled:opacity-50">{saving ? "Speichere…" : "Speichern"}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}


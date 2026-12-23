import { useCallback, useEffect, useState } from "react";
import { useParams, Link, Navigate, useSearchParams } from "react-router-dom";
import { API, api, formatRequestError } from "@/lib/api";
import { placementMessage } from "@/lib/tournamentFillIn";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { NewsDraftButton } from "@/components/tls/NewsDraftButton";
import { canUseArea } from "@/lib/permissions";
import { StatusBadge } from "@/components/tls/StatusBadge";
import { BracketTree } from "@/components/tls/BracketTree";
import { AccessLinksPanel } from "@/components/tls/AccessLinksPanel";
import { PrintPdfPanel, TOURNAMENT_PRINTS, printBase } from "@/components/tls/PrintPdfPanel";
import { FormSection } from "@/components/tls/AdminForm";
import { OnsiteAccessPanel, OnsiteMark } from "./tournament/OnsiteAccessPanel";
import { TournamentFlowStepper } from "@/components/tls/TournamentFlowStepper";
import { toast } from "sonner";
import { Zap, RefreshCw, Eye, Search, Tv, UserCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useConfirm, usePrompt } from "@/components/tls/ConfirmDialog";
import { SkeletonDetailHeader } from "@/components/tls/Skeleton";
import { REGISTRATION_STATUS_FILTER_OPTIONS, formatRegistrationStatus, formatTournamentDisplay } from "@/lib/tournamentLabels";
import { LineupMark, useTeamLineups } from "@/components/tls/tournament/LineupMark";
import { FeedbackReport } from "@/pages/admin/feedback/FeedbackReport";
import { ParticipantAddForm } from "./tournament/ParticipantAddForm";
import { collectsOnsite } from "@/lib/onsiteFees";
import { TournamentStaffPanel } from "./tournament/StaffPanel";
import { TournamentStagesPanel } from "./tournament/StagesPanel";
import { matchRights } from "@/lib/tournamentRights";
import { PauseUntilControl, RoundSponsorsPanel } from "./tournament/TvTournamentPanel";
import { HeatRebuildBar } from "./tournament/HeatRebuildBar";
import { GroupKnockoutPanel } from "./tournament/GroupKnockoutPanel";
import { ParticipantRemovalActions } from "./tournament/ParticipantRemovalActions";
import { ActionGroup, EmptyBracketNotice, TournamentEditForm } from "./tournament/TournamentEditForm";
import { swissStateText } from "@/lib/tournamentTableSettings";
import { FINISHED_STATUSES, OPERATIONAL_STATUS_VALUES, TOURNAMENT_STATUS_OPTIONS, bracketFixed, fixedRegistrationIds, guardDetail, matchImpact, normalizeSearch, primaryTournamentAction, swissUndoInfo } from "./tournament/shared";
import { MatchPlanPanel } from "./tournament/matchplan/MatchPlanPanel";
import { MapPoolPanel } from "./tournament/MapPoolPanel";
import { MatchRoomsPanel } from "./tournament/MatchRoomsPanel";
import { SquadAssignDialog, canAssignSquads } from "@/components/tls/league/SquadAssignDialog";
import { isStaffel } from "./tournament/StaffelParts";
import { legacyTabAnchor, staffelAdminUrl } from "@/lib/staffelTabs";
import { useTournamentStatus } from "./tournament/useTournamentStatus";

export default function AdminTournamentEditPage() {
  // Globale Aktionen nur für die Turnierleitung mit Zwei-Faktor (#1028), Helfer sehen die ihres Einsatzes.
  // Turnierleitung über alle Turniere (mit Zwei-Faktor) für Einstellungen, Team, Sperren und Zugangslinks; alles
  // andere nach den Rechten, die der Server je Turnier schickt (#1353) - nicht nach „irgendein Adminbereich“.
  const { isTournamentLead: tournamentLead, user } = useAuth();
  const { id } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const [t, setT] = useState(null);
  // Paket D (#2262, Nr. 192): Eine Staffel gehört der Liga - die alte Adresse leitet auf ihre Staffel-Seite weiter.
  const [staffelId, setStaffelId] = useState("");
  const [loadError, setLoadError] = useState("");
  const [regs, setRegs] = useState([]);
  // Team am Spieltag (#1192): Aufstellung und „da“ je Team beim Check-in.
  const lineups = useTeamLineups(t);
  const [bracket, setBracket] = useState(null);
  const [tab, setTab] = useState(searchParams.get("tab") || "participants");
  const [groups, setGroups] = useState([]);
  const [staff, setStaff] = useState([]);
  const [staffError, setStaffError] = useState("");
  const [stages, setStages] = useState([]);
  const [matchesV2, setMatchesV2] = useState([]);
  const [stations, setStations] = useState([]);
  const [teams, setTeams] = useState([]);
  const [teamsError, setTeamsError] = useState("");
  // Konto des neuen Teilnehmers (#1354): aus der Personensuche, nicht aus der ganzen Kontoliste.
  const [participantPerson, setParticipantPerson] = useState(null);
  const [participantQuery, setParticipantQuery] = useState("");
  const [participantStatusFilter, setParticipantStatusFilter] = useState("");
  const [participantForm, setParticipantForm] = useState({
    user_id: "",
    team_id: "",
    display_name: "",
    ingame_name: "",
    discord: "",
    status: "approved",
    seed: "",
    replace_registration_id: "",
    collect_fee_onsite: true,
  });
  const confirm = useConfirm();
  const prompt = usePrompt();

  useEffect(() => {
    const nextTab = searchParams.get("tab") || "participants";
    if (nextTab !== tab) setTab(nextTab);
  }, [searchParams, tab]);

  const selectTab = (nextTab) => {
    setTab(nextTab);
    setSearchParams((current) => {
      const params = new URLSearchParams(current);
      if (nextTab === "participants") params.delete("tab");
      else params.set("tab", nextTab);
      return params;
    }, { replace: true });
  };

  const load = useCallback(async () => {
    const { data } = await api.get(`/tournaments/${id}?include_draft=true`);
    // Staffel (Paket D, #2262): nichts weiter laden und nichts von der Turnieransicht zeigen - Anmeldungen, Helfer und Teams
    // verlangten Rechte, die die reine Liga-Leitung nicht hat (403 in der Konsole). Die Staffel-Seite lädt selbst.
    if (isStaffel(data)) {
      setStaffelId(data.id || id);
      return;
    }
    setT(data);
    const { data: r } = await api.get(`/tournaments/${id}/registrations`);
    setRegs(r);
    const { data: b } = await api.get(`/tournaments/${id}/bracket`);
    setBracket(b);
    try {
      const [{ data: st }, { data: mv2 }, stationResponse] = await Promise.all([
        api.get(`/tournaments/${id}/stages`),
        api.get(`/tournaments/${id}/matches-v2`),
        data.can_use_staff_tools ? api.get(`/stations?tournament_id=${id}`).catch(() => ({ data: [] })) : Promise.resolve({ data: [] }),
      ]);
      setStages(st || []);
      setMatchesV2(mv2 || []);
      setStations(stationResponse.data || []);
    } catch {
      setStages([]);
      setMatchesV2([]);
      setStations([]);
    }
    if (data.format === "groups") {
      try { const { data: g } = await api.get(`/tournaments/${id}/groups`); setGroups(g || []); }
      catch { setGroups([]); }
    }
    // Jede Liste lädt für sich (#1354) - kein gemeinsames Promise.all über Listen mit verschiedenen Rechten. Fehlt ein
    // Recht, steht an der Stelle ein Satz, und der Rest der Seite geht weiter. Personen sucht die Personensuche selbst.
    const missing = (failure, what) => (failure?.response?.status === 403
      ? formatRequestError(failure, `Dafür fehlt dir das Recht: ${what}.`)
      : `${what} lassen sich gerade nicht laden.`);
    if (tournamentLead) {
      try {
        const { data: s } = await api.get(`/tournaments/${id}/staff`);
        setStaff(s || []);
        setStaffError("");
      } catch (failure) {
        setStaff([]);
        setStaffError(missing(failure, "Helfer dieses Turniers"));
      }
    }
    if (data.can_manage_participants) {
      try {
        const { data: teamRows } = await api.get("/admin/choices/teams", { params: { tournament_id: id } });
        setTeams(Array.isArray(teamRows) ? teamRows : []);
        setTeamsError("");
      } catch (failure) {
        setTeams([]);
        setTeamsError(missing(failure, "Teams dieses Turniers"));
      }
    }
  }, [id, tournamentLead]);

  // Ohne diesen Fang bleibt die Seite bei unerreichbarem Backend stumm auf
  // "Lade…" stehen und die Rejection landet unbehandelt in der Konsole.
  const loadSafely = useCallback(() => load()
    .then(() => setLoadError(""))
    .catch((error) => setLoadError(formatRequestError(error, "Turnier konnte nicht geladen werden."))), [load]);

  useEffect(() => { loadSafely(); }, [loadSafely]);
  useApiInvalidation(loadSafely, ["tournaments", "matches", "stations"]);
  // Status, Planung prüfen, Abschluss nachholen (#2262): ein Baustein - die Staffel-Seite der Liga-Verwaltung fragt genauso nach.
  const { setTournStatus, runPlanningCheck, recheckResults } = useTournamentStatus({ id, tournament: t, registrations: regs, onChanged: load });

  // Folgenschwere Aktionen (#2120): echte Spiele löscht der Server nur mit force - vorher nennt die Rückfrage, wie
  // viele Spiele (und wie viele davon schon begonnen oder gewertet) verloren gehen. Weiß der Server mehr als die Seite
  // (inzwischen gespielt), kommt seine Rückfrage mit seinen Zahlen.
  const runConfirmed = async (send, { title, confirmLabel, failure }) => {
    try {
      return await send(false);
    } catch (e) {
      const detail = guardDetail(e, "confirm_destruction");
      if (!detail) {
        toast.error(formatRequestError(e, failure));
        return null;
      }
      const label = typeof confirmLabel === "function" ? confirmLabel(detail) : confirmLabel;
      const ok = await confirm({ title, description: detail.message, confirmLabel: label, tone: "danger" });
      if (!ok) return null;
      try {
        return await send(true);
      } catch (inner) {
        toast.error(formatRequestError(inner, failure));
        return null;
      }
    }
  };
  const reset = async () => {
    // Der Status bleibt (#2120, TA16) - nur die Spiele gehen. Erst ohne force: mit echten Spielen fragt der Server mit
    // seinen Zahlen nach (Review #2120), die Seite rät nicht. Nur eine reine Vorschau fragt die Seite selbst.
    if (!matchImpact(matchesV2).match_count && !await confirm({
      title: "Turnierbaum zurücksetzen?",
      description: "Die Vorschau wird gelöscht und baut sich mit der nächsten An- oder Abmeldung bzw. „Speichern & Struktur anwenden“ neu. Der Status bleibt.",
      confirmLabel: "Zurücksetzen",
      tone: "info",
    })) return;
    const data = await runConfirmed(
      async (force) => (await api.post(`/tournaments/${id}/reset-bracket${force ? "?force=true" : ""}`)).data,
      {
        title: "Turnierbaum zurücksetzen?",
        confirmLabel: (detail) => (detail.match_count === 1 ? "1 Spiel löschen" : `${detail.match_count} Spiele löschen`),
        failure: "Turnierbaum konnte nicht zurückgesetzt werden.",
      },
    );
    if (!data) return;
    toast.success("Turnierbaum zurückgesetzt.");
    load();
  };
  const setRegStatus = async (rid, status) => {
    // Absage mit Grund (#1133): die Person bekommt eine Nachricht - der Grund steht nur darin, nicht an der Anmeldung.
    let reason = null;
    if (status === "rejected") {
      const answer = await prompt({
        title: "Anmeldung ablehnen",
        description: "Die Person bekommt eine Nachricht. Ein Grund ist freiwillig und steht nur in dieser Nachricht.",
        placeholder: "z. B. Team nicht vollständig",
        confirmLabel: "Ablehnen",
        tone: "danger",
      });
      if (answer === false || answer === null || answer === undefined) return;
      reason = String(answer).trim() || null;
    }
    try {
      const body = reason ? { status, status_reason: reason } : { status };
      let data;
      try {
        ({ data } = await api.patch(`/tournaments/${id}/registrations/${rid}`, body));
      } catch (err) {
        // Voll (#2904): Warteliste → Bestätigt überbucht nur nach Rückfrage - wie „Teilnehmer hinzufügen“.
        const full = guardDetail(err, "tournament_full");
        if (!full) throw err;
        const ok = await confirm({ title: "Turnier ist voll", description: full.message, confirmLabel: "Trotzdem eintragen" });
        if (!ok) return;
        ({ data } = await api.patch(`/tournaments/${id}/registrations/${rid}`, { ...body, allow_overbooking: true }));
      }
      showPlacement(data?.placement);
      load();
    } catch (e) {
      toast.error(formatRequestError(e, "Teilnehmerstatus konnte nicht gespeichert werden."));
    }
  };
  // Nachrücker nach dem Check-in-Ende (#1551): wo die Person im Baum gelandet ist - oder dass kein Platz frei ist.
  const showPlacement = (placement) => {
    const message = placementMessage(placement);
    if (message) toast[message.tone](message.text);
  };
  const saveSeed = async (rid, seed) => {
    try {
      await api.patch(`/tournaments/${id}/registrations/${rid}`, { seed });
      toast.success(seed == null ? "Setzplatz entfernt." : `Setzplatz ${seed} gespeichert.`);
      load();
      return true;
    } catch (e) {
      toast.error(formatRequestError(e, "Setzplatz konnte nicht gespeichert werden."));
      return false;
    }
  };
  // Eine Vorschau ersetzt nie echte Spiele (#2120, TA12/TA17): steht der Baum, lehnt der Server ab und sagt warum;
  // sonst fragt er mit der Zahl der Spiele nach, bevor er etwas ersetzt.
  const rebuildFromFormat = async ({ preview = true, force = false, structure = null } = {}) => {
    const data = await runConfirmed(async (confirmed) => {
      const params = new URLSearchParams();
      if (preview) params.set("preview", "true");
      if (force || confirmed) params.set("force", "true");
      const suffix = params.toString() ? `?${params.toString()}` : "";
      return (await api.post(`/tournaments/${id}/bracket/from-format${suffix}`, structure || {})).data;
    }, {
      title: "Turnierbaum aus dem Format neu bauen?",
      // Ein eigenes Schema geht nie still verloren (#2046): der Server fragt, der Knopf sagt, was verloren geht.
      confirmLabel: (detail) => (detail.own_schema ? "Schema verwerfen" : "Neu bauen"),
      failure: "Turnierbaum konnte nicht aus dem Format neu aufgebaut werden.",
    });
    if (!data) return;
    toast.success(data.preview ? `Turnierbaum-Vorschau mit ${data.match_count} Spielen neu aufgebaut.` : `Turnierbaum mit ${data.match_count} Spielen neu aufgebaut.`);
    load();
  };
  const deleteParticipant = async (registration) => {
    if (!await confirm({
      title: "Teilnehmer entfernen?",
      description: `${registration.display_name || registration.user?.display_name || registration.ingame_name || "Dieser Teilnehmer"} wird aus dem Turnier entfernt. Eine vorhandene Vorschau wird danach neu gemischt.`,
      confirmLabel: "Entfernen",
      tone: "danger",
    })) return;
    try {
      // Ein zugeteiltes Co-Team (#1649) nimmt der eigene Weg heraus - mit Protokoll „league.squad.remove“.
      const { data } = await api.delete(registration.squad_id
        ? `/tournaments/${id}/squad-registrations/${registration.id}`
        : `/tournaments/${id}/registrations/${registration.id}`);
      toast.success(data?.auto_bracket_update?.match_count
        ? `Teilnehmer entfernt. ${data.auto_bracket_update.preview === false ? "Turnierbaum" : "Vorschau"} neu gemischt.`
        : "Teilnehmer entfernt.");
      load();
    } catch (e) {
      toast.error(formatRequestError(e, "Teilnehmer konnte nicht entfernt werden."));
    }
  };
  const setParticipantField = (key, value) => setParticipantForm((current) => ({ ...current, [key]: value }));
  const addParticipant = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        user_id: participantPerson?.id || null,
        team_id: participantForm.team_id || null,
        display_name: participantForm.display_name || null,
        ingame_name: participantForm.ingame_name || null,
        discord: participantForm.discord || null,
        status: participantForm.status || "approved",
        seed: participantForm.seed === "" ? null : Number(participantForm.seed),
        replace_registration_id: participantForm.replace_registration_id || null,
        // Startgeld vor Ort (#2903): nur für eine Person mit Konto in einem Turnier, das vor Ort kassiert.
        collect_fee_onsite: Boolean(participantPerson?.id && !participantForm.team_id && collectsOnsite(t) && participantForm.collect_fee_onsite !== false),
      };
      let data;
      try {
        ({ data } = await api.post(`/tournaments/${id}/registrations`, payload));
      } catch (err) {
        // Voll (#2904): Überbuchen nur nach Rückfrage - sonst bleibt es bei der Höchstzahl.
        const full = guardDetail(err, "tournament_full");
        if (!full) throw err;
        const ok = await confirm({ title: "Turnier ist voll", description: full.message, confirmLabel: "Trotzdem eintragen" });
        if (!ok) return;
        ({ data } = await api.post(`/tournaments/${id}/registrations`, { ...payload, allow_overbooking: true }));
      }
      // Turnier nur mit Event-Anmeldung (#875): eingetragen trotz fehlender Event-Anmeldung - sagen, nicht verhindern.
      if (data?.event_gate_warning) toast.warning(data.event_gate_warning);
      showPlacement(data?.placement);
      const replacement = data.replacement;
      const autoBracketUpdate = data.auto_bracket_update;
      if (!replacement && autoBracketUpdate?.ok === false) {
        toast.success(autoBracketUpdate.reason === "matches_started"
          ? "Teilnehmer hinzugefügt. Turnierbaum bleibt fix, weil bereits Spiele aktiv oder gewertet sind."
          : `Teilnehmer hinzugefügt. Turnierbaum konnte nicht automatisch neu gebaut werden${autoBracketUpdate.detail ? `: ${autoBracketUpdate.detail}` : "."}`);
      } else if (!replacement && autoBracketUpdate?.match_count) {
        toast.success(`Teilnehmer hinzugefügt. ${autoBracketUpdate.preview === false ? "Turnierbaum" : "Vorschau"} mit ${autoBracketUpdate.participant_count} Teilnehmern neu gemischt.`);
      } else {
        toast.success(replacement
        ? `Teilnehmer hinzugefügt und ${replacement.v2_matches} Spielplätze ersetzt.`
        : autoBracketUpdate?.match_count
          ? `Teilnehmer hinzugefügt. Vorschau mit ${autoBracketUpdate.participant_count} Teilnehmern neu gemischt.`
          : "Teilnehmer hinzugefügt.");
      }
      setParticipantForm({ user_id: "", team_id: "", display_name: "", ingame_name: "", discord: "", status: "approved", seed: "", replace_registration_id: "", collect_fee_onsite: true });
      setParticipantPerson(null);
      load();
    } catch (err) {
      toast.error(formatRequestError(err, "Teilnehmer konnte nicht hinzugefügt werden."));
    }
  };
  const setTournamentLock = async (locked) => {
    const ok = await confirm({
      title: locked ? "Turnier sperren?" : "Turnier entsperren?",
      description: locked
        ? "Danach sind Ergebnisse, Teilnehmer, Spielzeiten und Stationen nur noch lesbar. Löschen bleibt möglich."
        : "Danach kann die Turnierleitung wieder Änderungen vornehmen.",
      confirmLabel: locked ? "Sperren" : "Entsperren",
      tone: locked ? "danger" : "info",
    });
    if (!ok) return;
    try {
      await api.post(`/tournaments/${id}/${locked ? "lock" : "unlock"}`);
      toast.success(locked ? "Turnier gesperrt." : "Turnier entsperrt.");
      load();
    } catch (e) {
      toast.error(formatRequestError(e, locked ? "Turnier konnte nicht gesperrt werden." : "Turnier konnte nicht entsperrt werden."));
    }
  };
  const generateGroups = async () => {
    const gc = await prompt({
      title: "Gruppen generieren",
      description: "Wie viele Gruppen sollen erstellt werden?",
      defaultValue: "4",
      placeholder: "4",
      confirmLabel: "Generieren",
      tone: "info",
      multiline: false,
      required: true,
    });
    if (!gc) return;
    const groupCount = parseInt(gc, 10);
    if (!Number.isFinite(groupCount) || groupCount < 1) {
      toast.error("Bitte eine gültige Gruppenanzahl eingeben.");
      return;
    }
    // Neue Gruppen löschen die Spiele der Gruppenphase (#2120, TA10) - mit Ergebnissen nur nach der Rückfrage mit Zahl.
    const data = await runConfirmed(
      async (force) => (await api.post(`/tournaments/${id}/groups/generate${force ? "?force=true" : ""}`, { group_count: groupCount })).data,
      { title: "Gruppen neu generieren?", confirmLabel: "Neu generieren", failure: "Gruppen konnten nicht generiert werden." },
    );
    if (!data) return;
    toast.success(`${data.group_count} Gruppen mit ${data.match_count} Spielen`);
    load();
  };
  const generateSwissRound = async () => {
    try {
      const { data } = await api.post(`/tournaments/${id}/swiss/next-round`);
      toast.success(`Runde ${data.round} mit ${data.match_count} Spielen generiert`);
      load();
    } catch (e) {
      toast.error(formatRequestError(e, "Schweizer Runde konnte nicht generiert werden."));
    }
  };
  // Letzte Schweizer Runde zurücknehmen (#2120, TA11): solange keines ihrer Spiele begonnen hat.
  const undoSwissRound = async (info) => {
    const ok = await confirm({
      title: `Runde ${info.round} zurücknehmen?`,
      description: `Die ${info.count === 1 ? "1 Paarung" : `${info.count} Paarungen`} von Runde ${info.round} werden gelöscht. Danach erzeugt „Schweizer Runde“ die Runde neu.`,
      confirmLabel: "Runde zurücknehmen",
      tone: "danger",
    });
    if (!ok) return;
    try {
      const { data } = await api.post(`/tournaments/${id}/swiss/undo-round`);
      toast.success(`Runde ${data.round} zurückgenommen.`);
      load();
    } catch (e) {
      toast.error(formatRequestError(e, "Die Runde konnte nicht zurückgenommen werden."));
    }
  };

  // Alte Lesezeichen, Glocken-Einträge und Mail-Links (Paket D, #2262): `?tab=` führt an den passenden Reiter der Staffel-Seite.
  if (staffelId) return <Navigate to={staffelAdminUrl(staffelId, legacyTabAnchor(searchParams.get("tab")))} replace />;
  if (!t) return (
    <AdminLayout>
      {loadError
        ? <div className="p-10 text-warn" data-testid="admin-tr-load-error">{loadError}</div>
        : <div className="p-10"><SkeletonDetailHeader label="Lade Turnier" /></div>}
    </AdminLayout>
  );
  // Ergebnisse und Termine je Spiel (#1353): turnierweit oder nur für die Spiele, die der Einsatz abdeckt.
  const resultsOpen = ["live", "paused"].includes(t.status);
  const rightsForMatch = (match) => {
    const rights = matchRights(t, match);
    return { plan: rights.plan, results: resultsOpen && rights.results };
  };
  // Staffeln stehen seit Paket D (#2262) auf der Staffel-Seite der Liga-Verwaltung - hier nur noch Turniere.
  const isTournamentLead = tournamentLead;
  const availableTabs = [
    ["participants", "Teilnehmer"],
    // Eine Liga hat keinen Baum (#2109, S16): der Reiter zeigt den Weg zu Tabelle und Spielplan.
    ["bracket", t.format === "league" ? "Tabelle" : "Turnierbaum"],
    // Matchplan (#1557): Zeitleiste je Station, Vorschau, Ziehen, live. Die Spiele mit Ergebnissen und Phasen bleiben
    // im Reiter „Spiele“ (Adresse ?tab=stages bleibt gleich).
    ["matchplan", "Matchplan"],
    ["stages", "Spiele"],
    ...(t.format === "groups" ? [["groups", "Gruppen"]] : []),
    // Map-Pool (#1616): nur mit Spiel und für Strukturrollen - ein maploser Cup bekommt keinen Reiter.
    ...(t.game_id && t.can_manage_structure ? [["maps", "Maps"]] : []),
    // Helfer (#1384): „Team“ hieß hier die Helfer-Liste - im selben Turnier heißen aber auch die Teilnehmer so.
    ...(isTournamentLead ? [["staff", "Helfer"]] : []),
    // Rückmeldungen (#1196): erst, wenn das Turnier vorbei ist - ohne Namen.
    ...(["completed", "results_published", "archived"].includes(t.status) ? [["feedback", "Rückmeldungen"]] : []),
    // Bearbeiten speichert per PATCH - das darf nur die Turnierleitung über alle Turniere (#1353, `require_admin`).
    ...(isTournamentLead ? [["edit", "Bearbeiten"]] : []),
  ];
  const activeTab = availableTabs.some(([key]) => key === tab) ? tab : "participants";
  const registrationCounts = regs.reduce((acc, registration) => {
    const key = registration.status || "pending";
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});
  const participantSearch = normalizeSearch(participantQuery);
  const filteredRegistrations = regs.filter((registration) => {
    if (participantStatusFilter && registration.status !== participantStatusFilter) return false;
    if (!participantSearch) return true;
    const haystack = normalizeSearch([
      registration.display_name,
      registration.ingame_name,
      registration.discord,
      registration.user?.display_name,
      registration.user?.email,
      registration.team?.name,
    ].filter(Boolean).join(" "));
    return haystack.includes(participantSearch);
  });
  const primaryAction = primaryTournamentAction(t.status, t);
  // Steht der Baum (#2120)? Dann bleiben Format und Teilnahme, Vorschau-Knöpfe und das Entfernen von Teilnehmern im
  // festen Baum weg - der Server lehnt es ohnehin ab.
  const structureFixed = bracketFixed(t, matchesV2);
  const inFixedBracket = fixedRegistrationIds(matchesV2);
  const tournamentOver = FINISHED_STATUSES.has(t.status) || t.status === "cancelled";
  const swissUndo = t.format === "swiss" && !tournamentOver && !t.locked_at ? swissUndoInfo(matchesV2) : null;
  // Check-in (#1161): ein Ort - der Reiter „Check-in“ der Turnierleitung; hier steht nur der Weg dorthin.
  // Austritt und Disqualifikation gehen über ParticipantRemovalActions.
  const checkInTools = Boolean(t.can_check_in);
  // Setzplatz (#2111, TA15): bei „Manuell“ ordnet er die Vorschau - änderbar, bis der Baum steht (Ende des Check-ins).
  const seedEditable = Boolean(t.can_manage_participants) && !structureFixed && ["manual", "ranking"].includes(t.seeding_mode);
  const canOperateTournament = isTournamentLead || !!t.can_manage_structure;
  const visibleStatusOptions = isTournamentLead
    ? TOURNAMENT_STATUS_OPTIONS
    : TOURNAMENT_STATUS_OPTIONS.filter(([value]) => OPERATIONAL_STATUS_VALUES.has(value));
  // Werkzeuge: braucht man gelegentlich, nicht bei jedem Blick auf die Seite.
  // "Zurücksetzen" steht bewusst zuletzt und rot, weil es den Baum verwirft.
  const canLockTournament = isTournamentLead && ["completed", "results_published", "archived", "cancelled"].includes(t.status);
  const toolActions = [
    t.can_assign_stations && stations.length > 0 && (
      <button key="stations" type="button" onClick={() => selectTab("matchplan")} data-testid="admin-tr-plan-schedule" className="px-3 py-2 border border-brand/50 text-brand tls-type-label rounded-sm hover:bg-brand/10 inline-flex items-center gap-2">
        <Zap className="w-3.5 h-3.5" /> Planen
      </button>
    ),
    t.can_use_staff_tools && (
      <button key="planning" type="button" onClick={() => runPlanningCheck()} data-testid="admin-tr-planning-check" className="px-3 py-2 border border-brand/50 text-brand tls-type-label rounded-sm hover:bg-brand/10 inline-flex items-center gap-2">
        <Eye className="w-3.5 h-3.5" /> Planung prüfen
      </button>
    ),
    canLockTournament && (
      <button key="lock" type="button" onClick={() => setTournamentLock(!t.locked_at)} data-testid="admin-tr-lock" className={`px-3 py-2 border tls-type-label rounded-sm ${t.locked_at ? "border-ok/40 text-ok hover:bg-ok/10" : "border-brand/50 text-brand hover:bg-brand/10"}`}>
        {t.locked_at ? "Entsperren" : "Sperren"}
      </button>
    ),
    isTournamentLead && ["results_published", "archived"].includes(t.status) && (
      <button key="recheck" type="button" onClick={() => recheckResults()} data-testid="admin-tr-recheck-results" className="px-3 py-2 border border-brand/50 text-brand tls-type-label rounded-sm hover:bg-brand/10 inline-flex items-center gap-2">
        <RefreshCw className="w-3.5 h-3.5" /> Abschluss nachholen
      </button>
    ),
    // Nach dem Ende bleibt der Baum (#2120): daran hängen Platzierungen, Punkte und Gewinne.
    t.can_manage_structure && !FINISHED_STATUSES.has(t.status) && (
      <button key="reset" type="button" onClick={reset} data-testid="admin-tr-reset" className="px-3 py-2 border border-live/40 text-live tls-type-label rounded-sm hover:bg-live/10 inline-flex items-center gap-2">
        <RefreshCw className="w-3.5 h-3.5" /> Zurücksetzen
      </button>
    ),
  ].filter(Boolean);
  const downloadActions = [
    { key: "participants", href: `${API}/exports/tournaments/${t.id}/participants.pdf`, label: "PDF Teilnehmer" },
    { key: "checkin", href: `${API}/exports/tournaments/${t.id}/checkin.pdf`, label: "PDF Check-in" },
    { key: "registration-qr", href: `${API}/exports/tournaments/${t.id}/registration-qr.pdf`, label: "PDF Anmeldung QR", highlight: true },
    { key: "matches", href: `${API}/exports/tournaments/${t.id}/matches.pdf`, label: "PDF Spiele" },
    t.can_use_staff_tools && { key: "match-plan", href: `${API}/tournaments/${t.id}/match-plan.csv`, label: "CSV Matchplan" },
    // Druck-PDFs (#2781): druckfertig für die Druckerei; „Druck prüfen“ steht am Ende der Seite.
    ...(isTournamentLead ? TOURNAMENT_PRINTS.map((item) => ({ key: `print-${item.key}`, href: `${API}${printBase("tournament", t.id)}/${item.path}`, label: `Druck ${item.label}` })) : []),
  ].filter(Boolean);

  return (
    <AdminLayout>
      <div className="mb-6 space-y-4">
        <div className="flex items-start justify-between flex-wrap gap-3">
          <div>
            <Link to="/admin/tournaments" className="tls-type-label text-brand hover:text-white">← Turniere</Link>
            <h1 className="tls-type-title mt-1 break-words">{t.title}</h1>
            <div className="mt-2 flex items-center gap-3 flex-wrap">
              <StatusBadge status={t.status} />
              {t.locked_at && <span className="px-2 py-1 border border-quiet/40 text-quiet tls-type-label rounded-sm">Gesperrt</span>}
              <span className="text-white/60 tls-type-small">{formatTournamentDisplay(t)}</span>
              <Link to={`/tournaments/${t.slug || t.id}`} target="_blank" className="text-brand tls-type-label hover:text-white inline-flex items-center gap-1"><Eye className="w-3 h-3" /> Öffentliche Seite</Link>
              {/* TV & Beamer (#1110): der Link für den Hallen-Bildschirm, Turnier schon gewählt. */}
              <Link to={`/admin/tv?view=bracket&target=${encodeURIComponent(t.id)}`} data-testid="tournament-tv-link" className="text-brand tls-type-label hover:text-white inline-flex items-center gap-1"><Tv className="w-3 h-3" /> TV-Link</Link>
              {/* News-Entwurf aus den Ergebnissen (#1668) - nur Redaktion, erst nach dem Turnier. */}
              <NewsDraftButton kind="tournament" allowed={canUseArea(user, "content")} id={t.id} finished={["completed", "results_published", "archived"].includes(t.status)} />
            </div>
          </div>
          {/* Hier steht nur, was das Turnier weiterschiebt: der nächste Schritt,
              die Runde für Formate die eine brauchen, und der Status. Alles
              andere liegt unten in den Gruppen. */}
          <div className="flex items-start gap-2 flex-wrap">
            {canOperateTournament && primaryAction && (
              <button
                type="button"
                onClick={() => setTournStatus(primaryAction.status)}
                data-testid="admin-tr-primary-action"
                className="px-4 py-2 bg-brand text-black font-bold uppercase tracking-wider rounded-sm tls-type-small hover:bg-[#2186B2] inline-flex items-center gap-2"
              >
                <Zap className="w-3.5 h-3.5" /> {primaryAction.label}
              </button>
            )}
            {isTournamentLead && t.format === "swiss" && !tournamentOver && !bracket?.swiss?.complete && (
              <button type="button" onClick={generateSwissRound} data-testid="admin-tr-swiss-next" className="px-4 py-2 border border-brand text-brand font-bold uppercase tracking-wider rounded-sm tls-type-small hover:bg-brand/10">Schweizer Runde</button>
            )}
            {isTournamentLead && swissUndo && (
              <button type="button" onClick={() => undoSwissRound(swissUndo)} data-testid="admin-tr-swiss-undo" className="tls-btn tls-btn--secondary px-4 py-2 font-bold uppercase tracking-wider rounded-sm tls-type-small">Runde {swissUndo.round} zurücknehmen</button>
            )}
            {isTournamentLead && t.format === "groups" && !tournamentOver && (
              <button type="button" onClick={generateGroups} data-testid="admin-tr-groups" className="px-4 py-2 border border-brand text-brand font-bold uppercase tracking-wider rounded-sm tls-type-small hover:bg-brand/10">Gruppen generieren</button>
            )}
            {canOperateTournament && (
              <div>
                <select value={t.status} onChange={(e) => setTournStatus(e.target.value)} data-testid="admin-tr-status-select" className="bg-[#0A0A0A] border border-white/10 px-3 py-2 text-sm rounded-sm">
                  {!visibleStatusOptions.some(([value]) => value === t.status) && <option key={t.status} value={t.status}>{TOURNAMENT_STATUS_OPTIONS.find(([value]) => value === t.status)?.[1] || t.status}</option>}
                  {visibleStatusOptions.map(([s, label]) => <option key={s} value={s}>{label}</option>)}
                </select>
                <div className="mt-1 max-w-[16rem] tls-type-small text-quiet">Operativ durch Turnierleitung; Zeitautomatik nur wenn ausdrücklich aktiviert.</div>
                {/* „Pause bis“ (#1123): nur beim Status „Pausiert“ - der TV zählt bis dahin herunter. */}
                <PauseUntilControl tournament={t} onSaved={load} />
              </div>
            )}
          </div>
        </div>

        {/* Schweizer System (#1559): Runde X von Y, abgeschlossen, automatisch - der Stand kommt mit dem Baum vom Server. */}
        {t.format === "swiss" && swissStateText(bracket?.swiss) && (
          <p className="tls-type-small text-white/70" role="status" data-testid="admin-tr-swiss-state" data-complete={bracket.swiss.complete ? "true" : undefined}>
            {swissStateText(bracket.swiss)}
          </p>
        )}

        {/* Läufe umbauen (#1550): der Vorschlag des Servers, solange er offen ist - über allen Reitern sichtbar. */}
        <HeatRebuildBar tournament={t} onDecided={load} />

        <div className="flex flex-wrap gap-2" data-testid="admin-tr-toolbar">
          {toolActions.length > 0 && (
            <ActionGroup title="Werkzeuge" count={toolActions.length} testId="admin-tr-tools">
              {toolActions}
            </ActionGroup>
          )}
          <ActionGroup title="Downloads" count={downloadActions.length} testId="admin-tr-downloads">
            {downloadActions.map((item) => (
              <a
                key={item.key}
                href={item.href}
                target="_blank"
                rel="noreferrer"
                data-testid={`admin-tr-download-${item.key}`}
                className={`px-3 py-2 border tls-type-label rounded-sm text-center ${item.highlight ? "border-brand/40 text-brand hover:bg-brand/10" : "border-white/20 text-white/80 hover:border-brand/40"}`}
              >
                {item.label}
              </a>
            ))}
          </ActionGroup>
        </div>
      </div>

      {/* Online-Turniere haben keine Vor-Ort-Anmeldung (#2111, TA4): der QR-Code gilt für die Halle. */}
      {isTournamentLead && ONSITE_EVENT_MODES.has(t.event_mode) && <div className="mb-5"><OnsiteAccessPanel tournamentId={t.id} /></div>}
      {/* Matchräume im Discord (#1672): nur Online-Turniere ohne Liga - bei einer Staffel stellt das die Season ein. */}
      {isTournamentLead && t.event_mode === "online" && !t.league_context?.season_id && <div className="mb-5"><MatchRoomsPanel tournamentId={t.id} /></div>}
      {isTournamentLead && <div className="mb-5"><AccessLinksPanel targetType="tournament" targetId={t.id} allowRegister collapsible /></div>}

      <TournamentFlowStepper
        tournament={t}
        registrations={regs}
        matchesV2={matchesV2}
        onNavigate={(key) => selectTab(key)}
      />

      <div className="flex gap-2 mb-5 border-b border-white/10 tls-swipe pb-0">
        {availableTabs.map(([s, label]) => (
          <button
            key={s}
            data-testid={`admin-tr-tab-${s}`}
            onClick={() => selectTab(s)}
            className={`px-4 py-3 tls-type-label whitespace-nowrap ${activeTab === s ? "text-brand border-b-2 border-brand" : "text-white/60 hover:text-white"}`}
          >
            {label}
          </button>
        ))}
      </div>

      {activeTab === "participants" && (
        <div className="space-y-4">
        {checkInTools && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-brand/30 bg-brand/5 p-4" data-testid="admin-tr-checkin-link">
            <p className="min-w-0 flex-1 tls-type-body text-white/70">Abgehakt wird in der Turnierleitung – am Handy, mit Suche und Zähler „wer ist da“. Hier bleiben Freigeben, Ablehnen und das PDF.</p>
            <Link to={`/tournaments/${t.slug || t.id}/leitung?reiter=checkin`} className="tls-btn tls-btn--primary inline-flex min-h-[44px] items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
              <UserCheck className="h-4 w-4" aria-hidden="true" /> Zum Check-in
            </Link>
          </div>
        )}
        {/* Liga (#1649): Co-Teams teilt die Turnierleitung von Hand zu - Hauptteam, dann Co-Team, mit allen Prüfungen. */}
        {isTournamentLead && canAssignSquads(t) && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-white/10 bg-[#121212] p-4">
            {/* T9 (#2109): ein Turnier im Format Liga nimmt auch ganze Teams - Co-Teams sind hier ein Angebot. */}
            <p className="min-w-0 flex-1 tls-type-body text-white/60" data-testid="admin-tr-squad-hint">
              Optional: Co-Team zuteilen – Teams melden sich hier auch als ganzes Team an. Captain und Vertreter eines Co-Teams vergibt die Teamleitung im Profil.
            </p>
            <SquadAssignDialog tournament={t} onAssigned={load} />
          </div>
        )}
        {t.can_manage_participants && (
          <ParticipantAddForm
            form={participantForm}
            tournament={t}
            person={participantPerson}
            onPerson={setParticipantPerson}
            teams={teams}
            teamsError={teamsError}
            noShowRegistrations={regs.filter((r) => r.status === "no_show")}
            onChange={setParticipantField}
            onSubmit={addParticipant}
          />
        )}
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_16rem_auto]">
          <label className="relative block">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-quiet" />
            <input
              value={participantQuery}
              onChange={(event) => setParticipantQuery(event.target.value)}
              data-testid="admin-reg-search"
              className="w-full rounded-sm border border-white/10 bg-[#0A0A0A] py-2.5 pl-10 pr-3 text-sm text-white placeholder:text-quiet focus:border-brand/60 focus:outline-none"
              placeholder="Name, Discord, E-Mail oder Team suchen"
            />
          </label>
          <select
            value={participantStatusFilter}
            onChange={(event) => setParticipantStatusFilter(event.target.value)}
            data-testid="admin-reg-status-filter"
            className="w-full rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2.5 text-sm text-white focus:border-brand/60 focus:outline-none"
          >
            <option value="">Alle Status ({regs.length})</option>
            {REGISTRATION_STATUS_FILTER_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>{label} ({registrationCounts[value] || 0})</option>
            ))}
          </select>
          <div className="flex items-center justify-end rounded-sm border border-white/10 bg-[#121212] px-3 py-2 tls-type-label text-white/55">
            {filteredRegistrations.length} / {regs.length} sichtbar
          </div>
        </div>
        <div className="border border-white/10 rounded-sm bg-[#121212] overflow-hidden">
          <div className="md:hidden divide-y divide-white/5">
            {filteredRegistrations.map((r, i) => (
              <div key={r.id} className="p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="tls-type-label text-quiet">#{i + 1}</div>
                    <div className="mt-1 font-bold break-words">{r.display_name || r.user?.display_name || r.ingame_name}</div>
                    <div className="mt-1 tls-type-small text-white/45 break-all">{r.discord || "Kein Discord"}</div>
                    <EventGateMark mark={r.event_gate} />
                    <LineupMark info={lineups[r.id]} /><OnsiteMark via={r.registered_via} />
                  </div>
                  <StatusBadge status={r.status} />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {isTournamentLead && (
                    <select value={r.status} onChange={(e) => setRegStatus(r.id, e.target.value)} data-testid={`admin-reg-status-mobile-${r.id}`} className="col-span-2 bg-[#0A0A0A] border border-white/10 px-2 py-2 text-xs rounded-sm">
                      <RegistrationStatusOptions fixed={inFixedBracket.has(r.id)} current={r.status} />
                    </select>
                  )}
                  {seedEditable && (
                    <div className="col-span-2 flex items-center justify-between gap-2 tls-type-label text-white/50">
                      <span aria-hidden="true">Setzplatz</span>
                      <SeedField key={`${r.id}-${r.seed ?? ""}`} registration={r} onSave={(seed) => saveSeed(r.id, seed)} testId={`admin-reg-seed-mobile-${r.id}`} />
                    </div>
                  )}
                  <ParticipantRemovalActions tournament={t} registration={r} onDone={load} compact />
                  {t.can_manage_participants && !inFixedBracket.has(r.id) && (
                    <button type="button" onClick={() => deleteParticipant(r)} className="px-2 py-2 border border-live/40 text-live rounded-sm tls-type-label hover:bg-live/10">Entfernen</button>
                  )}
                </div>
              </div>
            ))}
            {filteredRegistrations.length === 0 && <div className="text-center py-10 text-quiet">{regs.length === 0 ? "Keine Anmeldungen" : "Keine Anmeldungen für diesen Filter"}</div>}
          </div>
          <div className="hidden md:block tls-swipe pb-0">
          <table className="w-full tls-type-small min-w-[640px]">
            <thead className="bg-[#0A0A0A] tls-type-label text-white/50">
              <tr>
                <th className="text-left px-4 py-3">#</th>
                <th className="text-left px-4 py-3">Spieler</th>
                <th className="text-left px-4 py-3">Status</th>
                {seedEditable && <th className="text-left px-4 py-3">Setzplatz</th>}
                <th className="text-left px-4 py-3">Discord</th>
                <th className="text-right px-4 py-3">Aktion</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {filteredRegistrations.map((r, i) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 text-white/50">{i + 1}</td>
                  <td className="px-4 py-3">{r.display_name || r.user?.display_name || r.ingame_name}<EventGateMark mark={r.event_gate} /><LineupMark info={lineups[r.id]} /><OnsiteMark via={r.registered_via} /></td>
                  <td className="px-4 py-3"><StatusBadge status={r.status} /></td>
                  {seedEditable && (
                    <td className="px-4 py-3">
                      <SeedField key={`${r.id}-${r.seed ?? ""}`} registration={r} onSave={(seed) => saveSeed(r.id, seed)} testId={`admin-reg-seed-${r.id}`} />
                    </td>
                  )}
                  <td className="px-4 py-3 text-white/60">{r.discord || "—"}</td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex flex-wrap justify-end gap-2">
                      {isTournamentLead && (
                        <select value={r.status} onChange={(e) => setRegStatus(r.id, e.target.value)} data-testid={`admin-reg-status-${r.id}`} className="bg-[#0A0A0A] border border-white/10 px-2 py-1 text-xs rounded-sm">
                          <RegistrationStatusOptions fixed={inFixedBracket.has(r.id)} current={r.status} />
                        </select>
                      )}
                      <ParticipantRemovalActions tournament={t} registration={r} onDone={load} />
                      {t.can_manage_participants && !inFixedBracket.has(r.id) && (
                        <button type="button" onClick={() => deleteParticipant(r)} className="px-2 py-1 border border-live/40 text-live rounded-sm tls-type-label hover:bg-live/10">Entfernen</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {filteredRegistrations.length === 0 && <tr><td colSpan={seedEditable ? 6 : 5} className="text-center py-10 text-quiet">{regs.length === 0 ? "Keine Anmeldungen" : "Keine Anmeldungen für diesen Filter"}</td></tr>}
            </tbody>
          </table>
          </div>
        </div>
        </div>
      )}

      {activeTab === "bracket" && bracket && (
        <div className="bg-[#0A0A0A] rounded-sm p-4 border border-white/10">
          {(bracket.matches_v2?.length || 0) === 0 ? (
            <EmptyBracketNotice tournament={t} />
          ) : (
            <BracketTree data={bracket} />
          )}
          {/* Sponsor je Runde (#1125): „Runde 2 präsentiert von“ am Turnierbaum-TV. */}
          {canOperateTournament && (bracket.matches_v2?.length || 0) > 0 ? (
            <RoundSponsorsPanel tournament={t} matches={bracket.matches_v2} stages={bracket.stages || stages} onSaved={load} />
          ) : null}
        </div>
      )}

      {activeTab === "stages" && (
        <TournamentStagesPanel
          tournamentId={t.id}
          stages={stages}
          matches={matchesV2}
          registrations={regs}
          stations={stations}
          canEditSettings={Boolean(t.can_manage_structure)}
          canManageStructure={Boolean(t.can_manage_structure)}
          onChanged={load}
          onOpenMatchplan={() => selectTab("matchplan")}
          rightsForMatch={rightsForMatch}
          tournament={t}
          durationGame={bracket?.duration_game || null}
          bracketFixed={structureFixed}
        />
      )}
      {activeTab === "matchplan" && (
        <MatchPlanPanel
          tournament={t}
          matches={matchesV2}
          stages={stages}
          stations={stations}
          registrations={regs}
          durationGame={bracket?.duration_game || null}
          canEditSettings={isTournamentLead}
          onChanged={loadSafely}
        />
      )}
      {activeTab === "maps" && <MapPoolPanel tournamentId={t.id} canEdit={Boolean(t.can_manage_structure)} />}
      {activeTab === "edit" && isTournamentLead && (
        <TournamentEditForm
          key={t.updated_at || t.id}
          tournament={t}
          stages={stages}
          onSaved={load}
          onRebuildFromFormat={rebuildFromFormat}
          structureFixed={structureFixed}
        />
      )}
      {activeTab === "feedback" && (
        <div className="border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="admin-tournament-feedback">
          <FeedbackReport kind="tournament" targetId={t.id} />
        </div>
      )}

      {activeTab === "staff" && isTournamentLead && (
        <TournamentStaffPanel tournamentId={t.id} staff={staff} staffError={staffError} onChanged={load} stages={stages} groups={groups} stations={stations} matches={matchesV2} />
      )}
      {activeTab === "groups" && (
        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
          {groups.map((g) => (
            <div key={g.id} className="border border-white/10 rounded-sm bg-[#121212] p-4">
              <div className="tls-type-label text-brand">Gruppe</div>
              <h3 className="tls-type-card">{g.name}</h3>
              <div className="mt-3 space-y-1.5">
                {(g.participant_ids || []).map((pid) => {
                  const r = bracket?.registrations.find((x) => x.id === pid);
                  return <div key={pid} className="tls-type-small text-white/80 tls-wrap tls-wrap--name">{r?.display_name || "—"}</div>;
                })}
              </div>
            </div>
          ))}
          {groups.length === 0 && <div className="col-span-full text-center py-10 text-quiet">Noch keine Gruppen. Oben "Gruppen generieren" klicken.</div>}
        </div>
      )}
      {activeTab === "groups" && isTournamentLead && !tournamentOver && !t.locked_at && (
        <GroupKnockoutPanel tournament={t} groups={groups} registrations={bracket?.registrations || []} runConfirmed={runConfirmed} onChanged={load} />
      )}
      {/* Druck-PDFs (#2781): unten, damit die Reiter oben bleiben; die Dateien liegen auch unter „Downloads“. */}
      {isTournamentLead && (
        <div className="mt-8">
          <FormSection title="Druck-PDFs" testId="tournament-section-print" collapsible
            hint="Plakat A3/A2 und je Station ein Aufsteller A4 quer – mit QR-Code zur Anmeldung auf der Turnierseite.">
            <PrintPdfPanel kind="tournament" id={t.id} items={TOURNAMENT_PRINTS} testId="tournament-print" stationCount={stations.length} />
          </FormSection>
        </div>
      )}
    </AdminLayout>
  );
}

// Status je Anmeldung. Im festen Baum (#2120, TA13) nehmen Ausstehend, Abgelehnt und Warteliste die Person aus Spielen,
// die sie behalten - das geht über „Nicht erschienen“, „Austritt eintragen“ oder „Disqualifizieren“.
const ONSITE_EVENT_MODES = new Set(["local", "hybrid"]);
const REGISTRATION_ROW_STATUSES =["pending", "approved", "rejected", "waitlist", "checked_in", "no_show"];
const LEAVES_BRACKET = new Set(["pending", "rejected", "waitlist"]);
// Austritt und Disqualifikation (#1553) setzt nur der Umbauplan - die Auswahl zeigt sie trotzdem als aktuellen Stand
// (#2111, TA14; vorher stand dort „Ausstehend“). Zurück geht es wie beim Nachrücken auf einen freien Platz; steht die
// Person noch in festen Spielen, lehnt der Server ab.
const REMOVED_STATUSES = new Set(["withdrawn", "disqualified"]);
function RegistrationStatusOptions({ fixed, current }) {
  return [
    ...(REMOVED_STATUSES.has(current) ? [<option key={current} value={current} disabled>{formatRegistrationStatus(current)}</option>] : []),
    ...REGISTRATION_ROW_STATUSES.map((s) => (
      <option key={s} value={s} disabled={fixed && s !== current && LEAVES_BRACKET.has(s)}>{formatRegistrationStatus(s)}</option>
    )),
  ];
}

// Setzplatz je Anmeldung (#2111, TA15): gespeichert wird beim Verlassen des Felds oder mit Enter; leer nimmt ihn weg.
function SeedField({ registration, onSave, testId }) {
  const [value, setValue] = useState(registration.seed == null ? "" : String(registration.seed));
  const commit = () => {
    const next = String(value).trim();
    const current = registration.seed == null ? "" : String(registration.seed);
    if (next === current) return;
    const number = Number.parseInt(next, 10);
    if (next !== "" && !(Number.isInteger(number) && number >= 1)) {
      setValue(current);
      return;
    }
    // Lehnt der Server ab (Platz schon vergeben), zeigt das Feld wieder, was wirklich gilt.
    onSave(next === "" ? null : number).then((saved) => { if (!saved) setValue(current); });
  };
  return (
    <input
      type="number"
      min="1"
      value={value}
      onChange={(event) => setValue(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); commit(); } }}
      aria-label="Setzplatz"
      placeholder="–"
      data-testid={testId}
      className="w-16 rounded-sm border border-white/10 bg-[#0A0A0A] px-2 py-1 text-xs text-white"
    />
  );
}

// Turnier nur mit Event-Anmeldung (#875): ob die Event-Anmeldung (noch) reicht - nur für die Turnierleitung.
function EventGateMark({ mark }) {
  if (!mark) return null;
  return <div className={`mt-1 tls-type-small ${mark.ok ? "text-quiet" : "text-warn"}`} data-testid="admin-reg-event-gate">{mark.label}</div>;
}

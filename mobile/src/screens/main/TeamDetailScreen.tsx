import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, Linking, Pressable, RefreshControl, ScrollView, StyleSheet, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { AwardCard } from "../../components/AwardCard";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { ErrorState, PartialLoadNotice, SkeletonList, loadProblem, type LoadProblem } from "../../components/ListState";
import { MediaImage } from "../../components/MediaImage";
import { Screen } from "../../components/Screen";
import { TeamSchedule } from "../../components/team/TeamSchedule";
import { TeamHeader, type TeamHeaderData } from "../../components/team/TeamHeader";
import { TeamInviteCard, TeamJoinInvite } from "../../components/team/TeamInvite";
import { TeamDissolve } from "../../components/team/TeamDissolve";
import { TeamPendingInvites } from "../../components/team/TeamPendingInvites";
import { Body, Heading, Muted } from "../../components/Text";
import { useAuth } from "../../auth/AuthContext";
import { api, errorMessage } from "../../lib/api";
import { formatStatus } from "../../lib/format";
import { gameOptionLabel, selectableGames, type GameChoice } from "../../lib/gameLabels";
import { isGuestUser } from "../../live";
import { memberRole as faceRole, ROLE_LABELS, TEAM_NAME_MAX, TEAM_TAG_MAX, teamFieldsProblem, type TeamOverview } from "../../lib/teamPage";
import { AUTO_COLOR, TEAM_COLORS } from "../../lib/teamColors";
import { openSignIn } from "../../navigation/rootNavigation";
import type { TeamStackParamList } from "../../navigation/types";
import { colors, radius } from "../../theme";
import type { Team, TeamSquad, User } from "../../types";
import { ImagePickField } from "../../components/ImagePickField";
import { useShareHeader } from "../../components/HeaderActions";
import { sharePage } from "../../lib/share";
import { idSegment } from "../../lib/apiIds";
import { useKeyedLoad } from "../../lib/useKeyedLoad";
import { WEB_BASE_URL } from "../../lib/siteUrls";
import { LeagueApplicationsCard } from "../../components/league/LeagueApplicationsCard";
import { TeamOpenApplicationsCard } from "../../components/league/TeamOpenApplicationsCard";
import { LeagueOverallStanding } from "../../components/league/LeagueOverallStanding";
import { LeagueSeasonHistory } from "../../components/league/LeagueSeasonHistory";
import { LeagueCurrentCard } from "../../components/league/LeagueCurrentCard";
import { LeagueSeasonLine } from "../../components/league/LeagueSeasonLine";
import { LeagueMomentHint } from "../../components/league/LeagueMomentHint";
import { RankBanners } from "../../components/league/RankBanners";
import { RewardChip } from "../../components/league/RewardArt";
import { EmblemRow, TrophyCabinet } from "../../components/league/TrophyCabinet";
import { SegmentedTabs } from "../../components/SegmentedTabs";
import type { TrophyAward } from "../../lib/trophies";

type Props = NativeStackScreenProps<TeamStackParamList, "TeamDetail">;
type Candidate = { id: string; username?: string; display_name?: string; avatar_url?: string | null; has_pending_invite?: boolean };
type TeamMember = NonNullable<Team["members"]>[number];
type TeamForm = {
  name: string;
  tag: string;
  description: string;
  logo_url: string;
  banner_url: string;
  discord_link: string;
  color: string;
};
type SquadForm = {
  id?: string;
  name: string;
  description: string;
  game_id: string;
  status: string;
  member_ids: string[];
};

const emptySquad: SquadForm = { name: "", description: "", game_id: "", status: "active", member_ids: [] };

type TeamLevel = { level?: number; crown?: string | null };
/** Die Reiter der Teamseite (#2425): Übersicht und Trophäen - wie im Web. */
/** Co-Teams, die gerade in einer laufenden Staffel spielen - Kennung und Name aus `league` der Übersicht (ältere Server: keins). */
function leaguePlaying(overview: TeamOverview | null): string[] {
  const rows = overview?.league;
  return Array.isArray(rows) ? rows.flatMap((row) => [row?.squad_id, row?.display_name]).filter((value): value is string => Boolean(value)) : [];
}

export type TeamTab = "overview" | "trophies";
/** Was die Team-Seite lädt: das Team (Pflicht) und die Teile daneben; `partProblem`, wenn ein Teil nicht kam (#1000). */
type TeamPageData = { team: Team; overview: TeamOverview | null; level: TeamLevel | null; partProblem: LoadProblem | null };

export function TeamDetailScreen({ navigation, route }: Props) {
  const { user } = useAuth();
  // Laden je Kennung (#1000): ein anderes Team zeigt nie das vorige, verspätete Antworten werden verworfen. Squads,
  // Termine und Level sind Teile: kommt einer nicht, behält er seinen letzten Stand, und die Seite sagt es - statt „keine
  // Squads“ vorzutäuschen.
  const fetchTeam = useCallback(async (id: string, previous: TeamPageData | null): Promise<TeamPageData> => {
    const segment = idSegment(id);
    const { data } = await api.get<Team>(`/teams/${segment}`);
    const [squads, plan, levelInfo] = await Promise.allSettled([
      api.get<TeamSquad[]>(`/teams/${segment}/squads`),
      api.get<TeamOverview>(`/teams/${segment}/overview`),
      api.get<TeamLevel>(`/teams/${segment}/level`),
    ]);
    const failed = [squads, plan, levelInfo].find((result): result is PromiseRejectedResult => result.status === "rejected");
    const squadList = squads.status === "fulfilled" ? (Array.isArray(squads.value.data) ? squads.value.data : []) : previous?.team.squads || [];
    const overview = plan.status === "fulfilled" ? (plan.value.data && Array.isArray(plan.value.data.upcoming) ? plan.value.data : null) : previous?.overview ?? null;
    const level = levelInfo.status === "fulfilled" ? (levelInfo.value.data && typeof levelInfo.value.data.level === "number" ? levelInfo.value.data : null) : previous?.level ?? null;
    return { team: { ...data, squads: squadList }, overview, level, partProblem: failed ? loadProblem(failed.reason) : null };
  }, []);
  const { data: page, loading, error: loadError, problem, stale, reload: load, mutate } = useKeyedLoad(route.params.id, fetchTeam);
  const team = page?.team;
  const overview = page?.overview ?? null;
  const level = page?.level ?? null;
  // Nachladen gescheitert oder ein Teil fehlt (#1000): der Stand ist ausdrücklich der letzte.
  const notice = (stale ? problem : null) || page?.partProblem || null;
  // Teilen oben rechts (#1154): die Adresse der Website - in der App öffnet sie diesen Screen, sonst die Website.
  const share = useMemo(() => (team ? () => { void sharePage({ kind: "team", id: String(team.id), title: team.tag ? `${team.name} [${team.tag}]` : team.name, detail: "Team" }); } : null), [team]);
  useShareHeader(navigation, share);
  // Termine und letzte Spiele (#1191) aus den Team-Anmeldungen; Einladungs-Link mit QR-Code für die Teamleitung.
  const inviteToken = route.params.invite || "";
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [joinCode, setJoinCode] = useState("");
  const [editOpen, setEditOpen] = useState(false);
  // Oben „Einladen“ und „Bearbeiten“ (#1274); der Link mit QR-Code öffnet sich auf Tippen.
  const [inviteOpen, setInviteOpen] = useState(false);
  const [teamForm, setTeamForm] = useState<TeamForm>({ name: "", tag: "", description: "", logo_url: "", banner_url: "", discord_link: "", color: AUTO_COLOR });
  // Team-Level für die Kopfzeile (#1347): „Level 9“ und die kleine goldene Krone des punktebesten Teams.
  const [squadForm, setSquadForm] = useState<SquadForm | null>(null);
  const [inviteQuery, setInviteQuery] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  // Nach einer neuen Einladung lädt die Liste „Offene Einladungen“ neu (#2173 Teil 3).
  const [invitesVersion, setInvitesVersion] = useState(0);
  // Reiter (#2425): aus dem Link (/teams/<id>?tab=trophaeen) oder die Übersicht.
  const [tab, setTab] = useState<TeamTab>(route.params.tab === "trophies" ? "trophies" : "overview");
  useEffect(() => {
    if (route.params.tab === "trophies") setTab("trophies");
  }, [route.params.tab]);
  // Banner, Titel und Embleme wählen (#2425): eine Wahl nach der anderen - ein Doppeltipp schickt nichts doppelt.
  const [choosing, setChoosing] = useState(false);
  const choosingRef = useRef(false);

  // Das Formular folgt dem geladenen Team - nach jedem Laden wie bisher.
  useEffect(() => {
    if (!page) return;
    const loaded = page.team;
    setTeamForm({
      name: loaded.name || "",
      tag: loaded.tag || "",
      description: loaded.description || "",
      logo_url: loaded.logo_url || "",
      banner_url: loaded.banner_url || "",
      discord_link: loaded.discord_link || "",
      color: loaded.color || AUTO_COLOR,
    });
  }, [page]);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  }, [load]);

  useEffect(() => {
    const needle = inviteQuery.trim();
    if (!team?.can_manage || needle.length < 2) {
      setCandidates([]);
      return undefined;
    }
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get<Candidate[]>(`/teams/${team.id}/invite-candidates?q=${encodeURIComponent(needle)}`);
        setCandidates(Array.isArray(data) ? data : []);
      } catch {
        setCandidates([]);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [inviteQuery, team?.can_manage, team?.id]);

  const isMember = Boolean(user && team && (team.is_member || team.member_ids?.includes(user.id)));
  const leadsTeam = Boolean(user && team && (team.leader_id === user.id || team.co_leader_ids?.includes(user.id)));
  // Was die Person am Team darf, sagt der Server (team_routes.py, #1350, #1479): `can_manage` (bearbeiten, Squads),
  // `can_remove_members` und `can_dissolve` - mit denselben Regeln wie die Aktionen, für Admin-Rollen also nur mit
  // bestätigter Zwei-Faktor-Anmeldung. Teamleitung und Co-Leitung brauchen sie für ihr eigenes Team nicht. Moderatoren
  // moderieren und sehen auf fremden Team-Seiten keine Verwaltungs-Knöpfe.
  const isLeader = Boolean(user && team?.leader_id === user.id);
  const canManage = Boolean(user && team && (team.can_manage || leadsTeam));
  const canRemoveMembers = Boolean(user && team && (team.can_remove_members || leadsTeam));
  const canDissolve = Boolean(user && team && (team.can_dissolve || isLeader));
  // Admin-Rolle, der nur die bestätigte Zwei-Faktor-Anmeldung fehlt: statt der Knöpfe der Weg dorthin.
  const needsSecondFactor = Boolean(user && team && !canManage && team.admin_needs_second_factor);
  const members = team?.members || [];
  const squads = team?.squads || [];
  // Trophäen (#2425): Andere sehen den Reiter nur mit Inhalt, die Teamleitung immer - mit einem Satz, wie Trophäen entstehen.
  const trophies = (team?.awards || []) as TrophyAward[];
  const showTrophies = trophies.length > 0 || canManage;
  const activeTab: TeamTab = tab === "trophies" && showTrophies ? "trophies" : "overview";

  const stats = useMemo(() => ({
    members: team?.member_count ?? team?.member_ids?.length ?? members.length,
    squads: team?.squad_count ?? squads.length,
    role: isLeader ? "Teamleitung" : leadsTeam ? "Co-Leitung" : isMember ? "Mitglied" : canManage ? "Verwaltung" : "Besucher",
  }), [canManage, isLeader, isMember, leadsTeam, members.length, squads.length, team?.member_count, team?.member_ids?.length, team?.squad_count]);

  const openProfile = useCallback((username?: string | null) => {
    if (!username) return;
    navigation.navigate("PublicProfile", { username });
  }, [navigation]);

  const showActionResult = useCallback(async (action: () => Promise<void>, success: string) => {
    setBusy(true);
    setMessage("");
    setError("");
    try {
      await action();
      setMessage(success);
      await load();
    } catch (err) {
      setError(errorMessage(err, "Aktion konnte nicht abgeschlossen werden."));
    } finally {
      setBusy(false);
    }
  }, [load]);

  const choose = useCallback(async (action: () => Promise<unknown>, success: string) => {
    if (choosingRef.current) return;
    choosingRef.current = true;
    setChoosing(true);
    try {
      await showActionResult(async () => { await action(); }, success);
    } finally {
      choosingRef.current = false;
      setChoosing(false);
    }
  }, [showActionResult]);

  const join = useCallback(() => {
    if (!team || !joinCode.trim()) return;
    showActionResult(async () => {
      await api.post(`/teams/${team.id}/join`, { join_code: joinCode.trim() });
      setJoinCode("");
    }, "Du bist dem Team beigetreten.");
  }, [joinCode, showActionResult, team]);

  const leave = useCallback(() => {
    if (!team) return;
    Alert.alert("Team verlassen?", "Du wirst aus diesem Team entfernt.", [
      { text: "Abbrechen", style: "cancel" },
      { text: "Verlassen", style: "destructive", onPress: () => showActionResult(() => api.post(`/teams/${team.id}/leave`), "Team verlassen.") },
    ]);
  }, [showActionResult, team]);

  // Ein älterer, unveränderter Name bzw. ein älteres Kürzel bleibt gültig wie im Server (`_team_label`) - auch nicht in Großbuchstaben
  // umgeschrieben, sonst gälte es als geändert.
  const teamProblem = teamFieldsProblem(teamForm.name, teamForm.tag, team);
  const saveTeam = useCallback(() => {
    if (!team || !canManage || teamFieldsProblem(teamForm.name, teamForm.tag, team)) return;
    const tag = teamForm.tag.trim();
    showActionResult(async () => {
      await api.patch(`/teams/${team.id}`, {
        name: teamForm.name.trim(),
        tag: tag === String(team.tag || "").trim() ? tag : tag.toUpperCase(),
        description: teamForm.description.trim() || null,
        logo_url: teamForm.logo_url.trim() || null,
        banner_url: teamForm.banner_url.trim() || null,
        discord_link: teamForm.discord_link.trim() || null,
        color: teamForm.color || AUTO_COLOR,
      });
      setEditOpen(false);
    }, "Team gespeichert.");
  }, [canManage, showActionResult, team, teamForm]);

  const invite = useCallback((candidate: Candidate) => {
    if (!team || !candidate.id) return;
    showActionResult(async () => {
      await api.post(`/teams/${team.id}/invites`, { user_id: candidate.id });
      setCandidates((items) => items.map((item) => item.id === candidate.id ? { ...item, has_pending_invite: true } : item));
      setInvitesVersion((version) => version + 1);
    }, `${candidate.display_name || candidate.username || "Nutzer"} eingeladen.`);
  }, [showActionResult, team]);

  const setRole = useCallback((member: TeamMember, role: "member" | "co_leader") => {
    if (!team) return;
    showActionResult(() => api.post(`/teams/${team.id}/members/${member.id}/role`, { role }), role === "co_leader" ? "Ist jetzt Co-Leitung." : "Ist wieder Mitglied.");
  }, [showActionResult, team]);

  const transferLeader = useCallback((member: TeamMember) => {
    if (!team) return;
    Alert.alert("Teamleitung übergeben?", `${member.display_name || member.username || "Dieses Mitglied"} übernimmt die Teamleitung. Du gehörst danach zur Co-Leitung.`, [
      { text: "Abbrechen", style: "cancel" },
      { text: "Übergeben", onPress: () => showActionResult(() => api.post(`/teams/${team.id}/transfer-leader`, { new_leader_id: member.id }), "Teamleitung übergeben.") },
    ]);
  }, [showActionResult, team]);

  const kickMember = useCallback((member: TeamMember) => {
    if (!team) return;
    Alert.alert("Mitglied entfernen?", `${member.display_name || member.username || "Dieses Mitglied"} aus dem Team entfernen?`, [
      { text: "Abbrechen", style: "cancel" },
      { text: "Entfernen", style: "destructive", onPress: () => showActionResult(() => api.delete(`/teams/${team.id}/members/${member.id}`), "Mitglied entfernt.") },
    ]);
  }, [showActionResult, team]);

  const startSquadEdit = useCallback((squad?: TeamSquad) => {
    setSquadForm(squad ? {
      id: squad.id,
      name: squad.name || "",
      description: squad.description || "",
      // Nur eine echte Kennung - ein alter Freitext in `game` bleibt gespeichert, das Formular schickt ihn nicht (#2128, TM3).
      game_id: squad.game_id || "",
      status: squad.status || "active",
      member_ids: squad.member_ids || squad.members?.map((member) => member.id).filter(Boolean) || [],
    } : { ...emptySquad });
  }, []);

  const saveTeamImage = useCallback(async (key: "logo_url" | "banner_url", url: string) => {
    if (!team) return;
    await api.patch(`/teams/${team.id}`, { [key]: url });
    setTeamForm((current) => ({ ...current, [key]: url }));
    mutate((current) => ({ ...current, team: { ...current.team, [key]: url } }));
  }, [mutate, team]);

  // Spiel im Co-Team aus /games (#2128 TM3, Nachzug #2173) - geladen, sobald das Formular aufgeht.
  const [games, setGames] = useState<GameChoice[] | null>(null);
  const squadFormOpen = Boolean(squadForm);
  useEffect(() => {
    if (!squadFormOpen || games) return undefined;
    let alive = true;
    api.get<GameChoice[]>("/games")
      .then(({ data }) => { if (alive) setGames(Array.isArray(data) ? data : []); })
      .catch(() => { if (alive) setGames([]); });
    return () => { alive = false; };
  }, [games, squadFormOpen]);

  const saveSquad = useCallback(() => {
    if (!team || !squadForm || !canManage) return;
    const payload = {
      name: squadForm.name.trim(),
      description: squadForm.description.trim() || null,
      game_id: squadForm.game_id || null,
      status: squadForm.status === "archived" ? "archived" : "active",
      member_ids: squadForm.member_ids,
    };
    showActionResult(async () => {
      if (squadForm.id) await api.patch(`/teams/${team.id}/squads/${squadForm.id}`, payload);
      else await api.post(`/teams/${team.id}/squads`, payload);
      setSquadForm(null);
    }, "Co-Team gespeichert.");
  }, [canManage, showActionResult, squadForm, team]);

  const deleteSquad = useCallback((squad: TeamSquad) => {
    if (!team || !squad.id) return;
    Alert.alert("Co-Team löschen?", `Co-Team „${squad.name}“ wirklich löschen?`, [
      { text: "Abbrechen", style: "cancel" },
      { text: "Löschen", style: "destructive", onPress: () => showActionResult(() => api.delete(`/teams/${team.id}/squads/${squad.id}`), "Co-Team gelöscht.") },
    ]);
  }, [showActionResult, team]);

  if (!team && loading) {
    return (
      <Screen>
        <SkeletonList count={4} hasImage={false} />
      </Screen>
    );
  }

  // Aufgelöst (#1274): zurück dorthin, woher man kam - die Team-Seite gibt es nicht mehr.
  const dissolved = () => {
    setEditOpen(false);
    if (typeof (navigation as { canGoBack?: () => boolean }).canGoBack === "function" && navigation.canGoBack()) navigation.goBack();
    else navigation.navigate("CommunityHub", { section: "teams" });
  };

  const joinedByLink = () => {
    navigation.setParams({ invite: undefined });
    setMessage("Du bist dem Team beigetreten.");
    load();
  };

  if (!team && inviteToken) {
    // Ein privates Team zeigt sich nur mit gültigem Einladungs-Link - dann gleich mit „Beitreten“.
    return (
      <Screen>
        <TeamJoinInvite teamId={route.params.id} token={inviteToken} signedIn={Boolean(user && !isGuestUser(user))} onSignIn={() => openSignIn()} onJoined={joinedByLink} />
      </Screen>
    );
  }

  if (!team) {
    return (
      <Screen>
        <ErrorState title="Teamdetail nicht verfügbar" detail={loadError ? errorMessage(loadError, "Teamdetail konnte nicht geladen werden.") : "Das Team konnte nicht geladen werden."} problem={problem} onRetry={() => { void load(); }} />
      </Screen>
    );
  }

  return (
    <Screen padded={false}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { void refresh(); }} tintColor={colors.cyan} />}
      >
        {notice ? <PartialLoadNotice problem={notice} onRetry={() => { void load(); }} testID="team-partial-load" /> : null}
        <TeamHeader
          team={team}
          header={(overview?.header || null) as TeamHeaderData | null}
          level={level?.level ?? null}
          crown={level?.crown ?? null}
          userId={user?.id}
          onOpenProfile={openProfile}
          actions={canManage ? (
            <>
              <View style={styles.headerAction}>
                <Button label={inviteOpen ? "Einladen schließen" : "Einladen"} onPress={() => setInviteOpen((open) => !open)} testID="team-invite-open" />
              </View>
              <View style={styles.headerAction}>
                <Button label={editOpen ? "Fertig" : "Bearbeiten"} variant="secondary" onPress={() => setEditOpen((open) => !open)} testID="team-edit-open" />
              </View>
            </>
          ) : null}
        />

        {/* Titel und bis zu drei Embleme neben dem Namen (#2173, F.4, #2425) - die Teamleitung wählt sie unter „Trophäen“. */}
        {team.featured_title || team.featured_emblems?.length ? (
          <View style={styles.wrap} testID="team-featured">
            {team.featured_title ? <RewardChip award={team.featured_title} testID="team-featured-title" /> : null}
            <EmblemRow emblems={team.featured_emblems} testID="team-featured-emblems" />
          </View>
        ) : null}
        {/* Teambanner (#230): eine Auszeichnung des Teams oben - wie im Web. */}
        {team.featured_award ? (
          <AwardCard award={team.featured_award} featured onPress={() => {
            const target = team.featured_award?.tournament?.slug || team.featured_award?.tournament?.id;
            if (target) navigation.navigate("TournamentDetail", { id: target });
          }} />
        ) : null}

        {needsSecondFactor && team ? (
          <Card style={styles.card} testID="team-mfa-hint">
            <Muted>Teams verwalten geht für Admins erst mit bestätigter Zwei-Faktor-Anmeldung. Einrichten kannst du sie auf der Website unter Einstellungen → Konto & Sicherheit.</Muted>
            <Button
              compact
              variant="secondary"
              label="2FA einrichten"
              testID="team-mfa-setup"
              onPress={() => { Linking.openURL(mfaSetupUrl(team.id)).catch(() => undefined); }}
            />
          </Card>
        ) : null}

        {message ? <Muted style={styles.success}>{message}</Muted> : null}
        {error ? <Muted style={styles.error}>{error}</Muted> : null}

        {editOpen && canManage ? (
          <Card style={styles.card}>
            <Heading>Basisdaten bearbeiten</Heading>
            <Field label="Name" value={teamForm.name} maxLength={Math.max(TEAM_NAME_MAX, String(team.name || "").length)} testID="team-name-input" onChangeText={(value) => setTeamForm((current) => ({ ...current, name: value }))} />
            <Field label="Kürzel" value={teamForm.tag} maxLength={Math.max(TEAM_TAG_MAX, String(team.tag || "").length)} testID="team-tag-input"
              onChangeText={(value) => setTeamForm((current) => ({ ...current, tag: value === team.tag ? value : value.toUpperCase().slice(0, Math.max(TEAM_TAG_MAX, String(team.tag || "").length)) }))} />
            <Field label="Beschreibung" value={teamForm.description} multiline onChangeText={(value) => setTeamForm((current) => ({ ...current, description: value }))} />
            {/* Logo und Banner vom Handy (#1153) - nur für Teamleitung und Co-Leitung; gespeichert wird sofort. */}
            <ImagePickField label="Logo" shape="square" value={teamForm.logo_url} onUploaded={(url) => saveTeamImage("logo_url", url)} fallback={<Body style={styles.logoInitials}>{(team.tag || team.name).slice(0, 2).toUpperCase()}</Body>} testID="team-logo" />
            <ImagePickField label="Banner" shape="banner" value={teamForm.banner_url} onUploaded={(url) => saveTeamImage("banner_url", url)} testID="team-banner" />
            <Field label="Discord-Link" value={teamForm.discord_link} onChangeText={(value) => setTeamForm((current) => ({ ...current, discord_link: value }))} />
            <ColorPicker value={teamForm.color} onChange={(color) => setTeamForm((current) => ({ ...current, color }))} />
            {teamProblem ? <Muted style={styles.error} testID="team-fields-problem">{teamProblem}</Muted> : null}
            <Button label={busy ? "Speichert ..." : "Team speichern"} disabled={busy || Boolean(teamProblem)} onPress={saveTeam} />
            {canDissolve ? <TeamDissolve team={team} onDissolved={dissolved} /> : null}
          </Card>
        ) : null}

        {canManage && inviteOpen ? <TeamInviteCard teamId={team.id} teamName={team.name} joinCode={team.join_code} /> : null}

        {inviteToken && !isMember ? (
          <TeamJoinInvite teamId={team.id} token={inviteToken} signedIn={Boolean(user && !isGuestUser(user))} onSignIn={() => openSignIn()} onJoined={joinedByLink} />
        ) : null}

        {/* Reiter wie im Profil (#2425): Andere sehen „Trophäen“ nur mit Inhalt, die Teamleitung immer. */}
        {showTrophies ? (
          <SegmentedTabs
            label="Teamseite"
            items={[{ key: "overview" as TeamTab, label: "Übersicht" }, { key: "trophies" as TeamTab, label: `Trophäen${trophies.length ? ` (${trophies.length})` : ""}` }]}
            value={activeTab}
            onChange={setTab}
          />
        ) : null}

        {activeTab === "trophies" ? (
          <View style={styles.trophies} testID="team-awards">
            {/* Turnier-Pokale und Liga-Belohnungen in einer Vitrine (Nr. 59); die Teamleitung wählt Teambanner, Titel und Embleme. */}
            <TrophyCabinet
              awards={trophies}
              testID="team-trophies"
              owner={canManage ? {
                featuredId: team.featured_award?.id || null,
                titleId: team.featured_title?.id || null,
                emblemIds: (team.featured_emblems || []).map((award) => award.id),
                busy: choosing || busy,
                emblemHint: "Bis zu drei Embleme oder Medaillen stehen neben dem Teamnamen.",
                onFeature: (id) => {
                  void choose(async () => {
                    if (id) await api.post(`/teams/${idSegment(team.id)}/awards/${idSegment(id)}/feature`);
                    else await api.delete(`/teams/${idSegment(team.id)}/awards/feature`);
                  }, id ? "Als Teambanner gesetzt." : "Teambanner entfernt.");
                },
                onTitle: (id) => {
                  void choose(async () => {
                    if (id) await api.post(`/teams/${idSegment(team.id)}/awards/${idSegment(id)}/feature`, undefined, { params: { slot: "title" } });
                    else await api.delete(`/teams/${idSegment(team.id)}/awards/feature`, { params: { slot: "title" } });
                  }, id ? "Als Titel gesetzt." : "Titel entfernt.");
                },
                onEmblems: (ids) => {
                  void choose(() => api.put(`/teams/${idSegment(team.id)}/awards/emblems`, { award_ids: ids }), ids.length ? "Embleme gespeichert." : "Embleme entfernt.");
                },
              } : null}
              empty="Noch keine Trophäen – sie entstehen, wenn ein Turnier seine Ergebnisse veröffentlicht oder eine Liga-Staffel abgeschlossen wird."
            />
          </View>
        ) : null}

        {activeTab === "overview" ? (
        <>
        <TeamSchedule
          overview={overview}
          onOpenTournament={(id) => navigation.navigate("TournamentDetail", { id })}
          onOpenMatch={(id) => navigation.navigate("MatchDetail", { id })}
        />

        <Card style={styles.card}>
          <View style={styles.cardTop}>
            <Heading>Teamaktionen</Heading>
            {canManage ? <Pill label="Verwaltung aktiv" tone="success" /> : isMember ? <Pill label="Mitglied" /> : null}
          </View>
          <View style={styles.actionGrid}>
            {/* Gast zuerst (#918): Chat und Beitritt brauchen ein Konto - statt eines Fehlers gleich der Weg dorthin. */}
            {isGuestUser(user) ? (
              <>
                <Muted>Team-Chat und Beitritt gibt es mit einem Konto.</Muted>
                <Button label="Anmelden oder registrieren" onPress={() => openSignIn()} testID="team-sign-in" />
              </>
            ) : (
              <Button label="Team-Chat öffnen" onPress={() => navigation.navigate("TeamChat", { id: team.id, title: `${team.tag || team.name} Chat` })} />
            )}
            {team.discord_link ? <Button label="Discord öffnen" variant="secondary" onPress={() => Linking.openURL(normalizeLink(team.discord_link)).catch(() => setError("Discord-Link konnte nicht geöffnet werden."))} /> : null}
            {isMember && !isLeader ? <Button label="Team verlassen" variant="danger" disabled={busy} onPress={leave} /> : null}
          </View>
        </Card>


        {!isMember && user && !isGuestUser(user) ? (
          <Card style={styles.card}>
            <Heading>Team beitreten</Heading>
            <Muted>Wenn du einen Beitrittscode vom Team erhalten hast, kannst du hier direkt beitreten.</Muted>
            <Field label="Beitrittscode" value={joinCode} onChangeText={setJoinCode} />
            <Button label="Beitreten" disabled={busy || !joinCode.trim()} onPress={join} />
          </Card>
        ) : null}

        {canManage ? <Card style={styles.card} testID="team-manage-members">
          <View style={styles.cardTop}>
            <Heading>Mitglieder verwalten</Heading>
            <Pill label={`${members.length || stats.members}`} />
          </View>
          {members.length ? members.map((member) => (
            <MemberRow
              key={member.id}
              busy={busy}
              canRemoveMembers={canRemoveMembers}
              isLeader={isLeader}
              member={member}
              onKick={kickMember}
              onOpenProfile={openProfile}
              onRole={setRole}
              onTransfer={transferLeader}
              team={team}
              user={user}
            />
          )) : <Muted>Mitglieder werden angezeigt, sobald das Team sie freigibt.</Muted>}
        </Card> : null}

        <Card style={styles.card}>
          <View style={styles.cardTop}>
            <Heading>Co-Teams</Heading>
            {canManage ? <Button compact variant="secondary" icon="add" label="Neu" accessibilityLabel="Neues Co-Team" onPress={() => startSquadEdit()} /> : null}
          </View>
          {squadForm ? (
            <View style={styles.squadForm}>
              <Field label="Name" value={squadForm.name} onChangeText={(value) => setSquadForm((current) => current && { ...current, name: value })} />
              <Field label="Beschreibung" value={squadForm.description} multiline onChangeText={(value) => setSquadForm((current) => current && { ...current, description: value })} />
              <SquadGamePicker games={games} squad={squads.find((row) => row.id === squadForm.id) || null} value={squadForm.game_id}
                onChange={(gameId) => setSquadForm((current) => current && { ...current, game_id: gameId })} />
              <View style={styles.wrap}>
                <Pressable onPress={() => setSquadForm((current) => current && { ...current, status: "active" })} style={[styles.option, squadForm.status !== "archived" && styles.optionActive]}>
                  <Muted style={squadForm.status !== "archived" && styles.optionTextActive}>Aktiv</Muted>
                </Pressable>
                <Pressable onPress={() => setSquadForm((current) => current && { ...current, status: "archived" })} style={[styles.option, squadForm.status === "archived" && styles.optionActive]}>
                  <Muted style={squadForm.status === "archived" && styles.optionTextActive}>Archiv</Muted>
                </Pressable>
              </View>
              <Muted>Mitglieder</Muted>
              <View style={styles.wrap}>
                {members.map((member) => {
                  const active = squadForm.member_ids.includes(member.id);
                  return (
                    <Pressable key={member.id} onPress={() => setSquadForm((current) => {
                      if (!current) return current;
                      return {
                        ...current,
                        member_ids: active ? current.member_ids.filter((id) => id !== member.id) : [...current.member_ids, member.id],
                      };
                    })} style={[styles.memberChip, active && styles.memberChipActive]}>
                      <Muted style={active && styles.optionTextActive}>{member.display_name || member.username || "Spieler"}</Muted>
                    </Pressable>
                  );
                })}
              </View>
              <View style={styles.actionGrid}>
                <Button label="Abbrechen" variant="secondary" onPress={() => setSquadForm(null)} />
                <Button label={busy ? "Speichert ..." : "Co-Team speichern"} disabled={busy || !squadForm.name.trim()} onPress={saveSquad} />
              </View>
            </View>
          ) : null}
          {squads.length ? squads.map((squad) => (
            <SquadRow key={squad.id || squad.name} canManage={canManage} onDelete={deleteSquad} onEdit={startSquadEdit} squad={squad} />
          )) : <Muted>Noch keine Co-Teams für dieses Team.</Muted>}
        </Card>

        {/* Liga (#2173): Anmeldestatus der eigenen Co-Teams, die Season-Historie, der Platz in der Gesamtwertung (F.5) und die
            Rankingbanner (#2425). Die Belohnungen stehen im Reiter „Trophäen“. */}
        <LeagueApplicationsCard squadIds={squads.map((squad) => squad.id)} enabled={isMember && !isGuestUser(user)} />
        {/* Offene Anmeldungen (#2590, Web: LeagueApplicationPanel auf der Ligaseite): Seasons mit offenem Fenster, in die ein Co-Team dieses
            Teams sich anmelden kann - die App hat keine Ligaseite. */}
        <TeamOpenApplicationsCard teamId={String(team.id)} squadIds={squads.map((squad) => squad.id)} enabled={isMember && !isGuestUser(user)}
          onApply={(target) => navigation.navigate("LeagueApply", target)} />
        {/* Laufende Staffeln der Co-Teams (#2590, Web TeamLeague): Liga N, Platz, Zone, nächstes Spiel - beste Liga N oben. */}
        <LeagueCurrentCard rows={overview?.league} title="Liga" testID="team-league" />
        {/* Saisonverlauf (#2590, Web #1630): je Co-Team eine Linie; wer gerade in einer laufenden Staffel spielt (`league` der Übersicht), zuerst. */}
        <LeagueSeasonLine rows={team.league_history} byTeam playing={leaguePlaying(overview)} testID="team-season-line" />
        <LeagueSeasonHistory rows={team.league_history} showTeam testID="team-league-history" />
        {/* Saisonende (#2584, F.8): je Co-Team der jüngste Ausgang - „Moment ansehen“ für Mitglieder. */}
        <LeagueMomentHint rows={team.league_moments} canReplay={isMember && !isGuestUser(user)} testID="team-league-moments" />
        <LeagueOverallStanding rows={team.league_overall} showTeam testID="team-league-overall" />
        <RankBanners rows={team.rank_banners} />

        {canManage ? (
          <Card style={styles.card}>
            <Heading>Mitglieder einladen</Heading>
            <Muted>Suche nach Nutzern und sende eine Einladung in deren Benachrichtigungen.</Muted>
            <Field label="Username oder Anzeigename" value={inviteQuery} onChangeText={setInviteQuery} />
            {inviteQuery.trim().length >= 2 && !candidates.length ? <Muted>Keine passenden Nutzer gefunden.</Muted> : null}
            {candidates.map((candidate) => (
              <View key={candidate.id} style={styles.candidateRow}>
                <MediaImage
                  uri={candidate.avatar_url}
                  style={styles.avatar}
                  fallback={<Body style={styles.avatarText}>{(candidate.display_name || candidate.username || "?").slice(0, 1).toUpperCase()}</Body>}
                />
                <View style={styles.rowMain}>
                  <Body style={styles.rowTitle}>{candidate.display_name || candidate.username}</Body>
                  {candidate.username ? <Muted>@{candidate.username}</Muted> : null}
                </View>
                <Button compact variant="secondary" label={candidate.has_pending_invite ? "Offen" : "Einladen"} disabled={busy || Boolean(candidate.has_pending_invite)} onPress={() => invite(candidate)} />
              </View>
            ))}
            <TeamPendingInvites
              teamId={team.id}
              reloadKey={invitesVersion}
              onWithdrawn={(userId) => setCandidates((items) => items.map((item) => item.id === userId ? { ...item, has_pending_invite: false } : item))}
            />
          </Card>
        ) : null}
        </>
        ) : null}
      </ScrollView>
    </Screen>
  );
}

function MemberRow({
  busy,
  canRemoveMembers,
  isLeader,
  member,
  onKick,
  onOpenProfile,
  onRole,
  onTransfer,
  team,
  user,
}: {
  busy: boolean;
  canRemoveMembers: boolean;
  isLeader: boolean;
  member: TeamMember;
  onKick: (member: TeamMember) => void;
  onOpenProfile: (username?: string | null) => void;
  onRole: (member: TeamMember, role: "member" | "co_leader") => void;
  onTransfer: (member: TeamMember) => void;
  team: Team;
  user: User | null;
}) {
  const role = memberRole(team, member);
  const isSelf = member.id === user?.id;
  const isTeamLeader = role === "leader";
  const canRole = isLeader && !isTeamLeader;
  const canKick = canRemoveMembers && !isTeamLeader && !isSelf;
  return (
    <View style={styles.memberRow}>
      <MediaImage
        uri={member.avatar_url}
        style={styles.avatar}
        fallback={<Body style={styles.avatarText}>{(member.display_name || member.username || "?").slice(0, 1).toUpperCase()}</Body>}
      />
      <View style={styles.rowMain}>
        <Pressable onPress={() => onOpenProfile(member.username)} style={({ pressed }) => [pressed && styles.pressed]}>
          <Body style={styles.rowTitle}>{member.display_name || member.username || "Spieler"}</Body>
          {member.username ? <Muted>@{member.username}</Muted> : null}
        </Pressable>
        <View style={styles.wrap}>
          <Pill label={ROLE_LABELS[faceRole(team, member)]} tone={role === "leader" ? "gold" : role === "co_leader" ? "success" : "default"} />
          {isSelf ? <Pill label="Du" /> : null}
        </View>
        {canRole || canKick ? (
          <View style={styles.memberActions}>
            {canRole ? (
              <Button compact variant="secondary" label={role === "co_leader" ? "Mitglied" : "Co-Leitung"} accessibilityLabel={role === "co_leader" ? "Zum Mitglied machen" : "Zur Co-Leitung machen"} disabled={busy} onPress={() => onRole(member, role === "co_leader" ? "member" : "co_leader")} />
            ) : null}
            {canRole ? (
              <Button compact variant="secondary" label="Teamleitung" accessibilityLabel="Zur Teamleitung machen" disabled={busy} onPress={() => onTransfer(member)} />
            ) : null}
            {canKick ? (
              <Button compact variant="danger" label="Entfernen" accessibilityLabel="Aus dem Team entfernen" disabled={busy} onPress={() => onKick(member)} />
            ) : null}
          </View>
        ) : null}
      </View>
    </View>
  );
}

function SquadRow({ canManage, onDelete, onEdit, squad }: { canManage: boolean; onDelete: (squad: TeamSquad) => void; onEdit: (squad: TeamSquad) => void; squad: TeamSquad }) {
  return (
    <View style={styles.squadRow}>
      <View style={styles.rowMain}>
        <View style={styles.cardTop}>
          <Body style={styles.rowTitle}>{squad.name}</Body>
          <Pill label={formatStatus(squad.status || "active")} tone={squad.status === "archived" ? "default" : "success"} />
        </View>
        {squad.description ? <Muted>{squad.description}</Muted> : null}
        <Muted>{squad.game || squad.game_id || "Kein Spiel gesetzt"}</Muted>
        <View style={styles.wrap}>
          {(squad.members || []).map((member) => <Pill key={member.id} label={member.display_name || member.username || "Spieler"} />)}
          {!squad.members?.length && squad.member_ids?.length ? <Pill label={`${squad.member_ids.length} Mitglieder`} /> : null}
        </View>
      </View>
      {canManage ? (
        <View style={styles.squadActions}>
          <Button compact variant="quiet" label="Bearbeiten" onPress={() => onEdit(squad)} testID={squad.id ? `team-squad-edit-${squad.id}` : undefined} />
          {squad.id ? <Button compact variant="danger" label="Löschen" accessibilityLabel="Co-Team löschen" onPress={() => onDelete(squad)} /> : null}
        </View>
      ) : null}
    </View>
  );
}

function ColorPicker({ value, onChange }: { value: string; onChange: (color: string) => void }) {
  return (
    <View style={styles.field} testID="team-color-picker">
      <Muted style={styles.fieldLabel}>Team-Farbe</Muted>
      <View style={styles.wrap}>
        <Pressable
          onPress={() => onChange(AUTO_COLOR)}
          accessibilityRole="radio"
          accessibilityState={{ selected: value === AUTO_COLOR }}
          style={[styles.option, value === AUTO_COLOR && styles.optionActive]}
          testID="team-color-auto"
        >
          <Muted style={value === AUTO_COLOR && styles.optionTextActive}>Automatisch (Spiel)</Muted>
        </Pressable>
        {TEAM_COLORS.map((color) => (
          <Pressable
            key={color.key}
            onPress={() => onChange(color.key)}
            accessibilityRole="radio"
            accessibilityLabel={color.label}
            accessibilityState={{ selected: value === color.key }}
            style={[styles.swatch, { backgroundColor: color.hex }, value === color.key && styles.swatchActive]}
            testID={`team-color-${color.key}`}
          />
        ))}
      </View>
    </View>
  );
}

/**
 * Spiel des Co-Teams (#2128 TM3, Nachzug #2173): wie die Auswahl im Web - „Kein bestimmtes Spiel“, die aktiven Spiele, ein schon
 * gewähltes archiviertes und eine Kennung, die es nicht mehr gibt. Das Spiel zählt für Discord-Rollen und die Liga.
 */
function SquadGamePicker({ games, squad, value, onChange }: { games: GameChoice[] | null; squad: TeamSquad | null; value: string; onChange: (gameId: string) => void }) {
  const list = selectableGames(games || [], value);
  const unknown = value && games && !games.some((game) => game.id === value) ? value : "";
  const options: Array<{ id: string; label: string }> = [
    { id: "", label: "Kein bestimmtes Spiel" },
    ...(unknown ? [{ id: unknown, label: squad?.game || `${unknown} (nicht in der Liste)` }] : []),
    ...list.map((game) => ({ id: game.id, label: gameOptionLabel(game) })),
  ];
  return (
    <View style={styles.field}>
      <Muted style={styles.fieldLabel}>Spiel</Muted>
      {games === null ? <Muted>Spiele werden geladen …</Muted> : (
        <View style={styles.wrap} accessibilityRole="radiogroup">
          {options.map((option) => {
            const active = option.id === value;
            return (
              <Pressable key={option.id || "none"} onPress={() => onChange(option.id)} accessibilityRole="radio" accessibilityState={{ checked: active }}
                style={[styles.option, active && styles.optionActive]} testID={`team-squad-game-${option.id || "none"}`}>
                <Muted style={active && styles.optionTextActive}>{option.label}</Muted>
              </Pressable>
            );
          })}
        </View>
      )}
      {!value && squad?.game ? <Muted>Bisher als Text eingetragen: {squad.game}</Muted> : null}
      <Muted testID="team-squad-game-hint">Hauptspiel oder Version: In der Liga zählen beide als dasselbe Spiel.</Muted>
    </View>
  );
}

function Field({ label, value, onChangeText, multiline = false, maxLength, testID }: { label: string; value?: string; onChangeText: (value: string) => void; multiline?: boolean; maxLength?: number; testID?: string }) {
  return (
    <View style={styles.field}>
      <Muted style={styles.fieldLabel}>{label}</Muted>
      <TextInput
        autoCapitalize="none"
        maxLength={maxLength}
        testID={testID}
        multiline={multiline}
        onChangeText={onChangeText}
        placeholderTextColor={colors.muted}
        style={[styles.input, multiline && styles.inputMulti]}
        textAlignVertical={multiline ? "top" : "center"}
        value={value || ""}
      />
    </View>
  );
}

function Pill({ label, tone = "default" }: { label: string; tone?: "default" | "cyan" | "gold" | "success" }) {
  return (
    <View style={[styles.pill, tone === "cyan" && styles.pillCyan, tone === "gold" && styles.pillGold, tone === "success" && styles.pillSuccess]}>
      <Muted style={[styles.pillText, tone === "cyan" && styles.textCyan, tone === "gold" && styles.textGold, tone === "success" && styles.textSuccess]}>{label}</Muted>
    </View>
  );
}

function memberRole(team: Team, member: TeamMember) {
  if (team.leader_id === member.id || team.leader?.id === member.id) return "leader";
  if (team.co_leader_ids?.includes(member.id) || member.role === "co_leader") return "co_leader";
  return "member";
}

function normalizeLink(url?: string | null) {
  const value = String(url || "").trim();
  if (!value) return "";
  return /^https?:\/\//i.test(value) ? value : `https://${value}`;
}

/** Zwei-Faktor wohnt auf der Website unter Einstellungen → Konto & Sicherheit (wie `mfaSetupPath` im Web); danach zurück zum Team. */
export function mfaSetupUrl(teamId: string) {
  // Mein Bereich (#2059): /mein-bereich/konto ist kein App-Link - die Adresse öffnet die Website, nicht wieder die App.
  return `${WEB_BASE_URL}/mein-bereich/konto?mfa=required&next=${encodeURIComponent(`/teams/${teamId}`)}`;
}

const styles = StyleSheet.create({
  logoInitials: {
    color: colors.cyan,
    fontSize: 26,
    fontWeight: "900",
  },
  trophies: { gap: 12 },
  content: {
    gap: 14,
    padding: 18,
    paddingBottom: 34,
  },
  card: {
    gap: 12,
  },
  headerAction: {
    flex: 1,
  },
  cardTop: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 10,
    justifyContent: "space-between",
  },
  actionGrid: {
    gap: 10,
  },
  field: {
    gap: 7,
  },
  fieldLabel: {
    color: colors.white,
    fontWeight: "800",
  },
  input: {
    backgroundColor: colors.black,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    color: colors.white,
    minHeight: 46,
    paddingHorizontal: 12,
    paddingVertical: 9,
  },
  inputMulti: {
    minHeight: 92,
  },
  memberRow: {
    alignItems: "flex-start",
    borderTopColor: colors.border,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: 12,
    paddingTop: 12,
  },
  candidateRow: {
    alignItems: "center",
    borderTopColor: colors.border,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: 10,
    paddingTop: 10,
  },
  avatar: {
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 44,
    width: 44,
  },
  avatarText: {
    color: colors.cyan,
    fontWeight: "900",
  },
  rowMain: {
    flex: 1,
    gap: 5,
  },
  rowTitle: {
    fontWeight: "900",
  },
  wrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 7,
  },
  memberActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 7,
    paddingTop: 2,
  },
  squadForm: {
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 10,
    padding: 10,
  },
  squadRow: {
    alignItems: "flex-start",
    borderTopColor: colors.border,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: 12,
    paddingTop: 12,
  },
  squadActions: {
    gap: 6,
  },
  option: {
    backgroundColor: "rgba(255,255,255,0.045)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  optionActive: {
    backgroundColor: "rgba(35,170,225,0.16)",
    borderColor: "rgba(35,170,225,0.38)",
  },
  optionTextActive: {
    color: colors.cyan,
    fontWeight: "900",
  },
  swatch: {
    borderColor: "transparent",
    borderRadius: radius.lg,
    borderWidth: 2,
    height: 34,
    width: 34,
  },
  swatchActive: {
    borderColor: colors.white,
  },
  memberChip: {
    backgroundColor: "rgba(255,255,255,0.045)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 9,
    paddingVertical: 6,
  },
  memberChipActive: {
    backgroundColor: "rgba(35,170,225,0.16)",
    borderColor: "rgba(35,170,225,0.38)",
  },
  pill: {
    backgroundColor: "rgba(255,255,255,0.06)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  pillCyan: {
    backgroundColor: "rgba(35,170,225,0.14)",
    borderColor: "rgba(35,170,225,0.35)",
  },
  pillGold: {
    backgroundColor: "rgba(255,215,0,0.12)",
    borderColor: "rgba(255,215,0,0.32)",
  },
  pillSuccess: {
    backgroundColor: "rgba(0,255,136,0.12)",
    borderColor: "rgba(0,255,136,0.32)",
  },
  pillText: {
    fontSize: 12,
    fontWeight: "900",
  },
  textCyan: {
    color: colors.cyan,
  },
  textGold: {
    color: colors.gold,
  },
  textSuccess: {
    color: colors.success,
  },
  success: {
    color: colors.success,
    fontWeight: "800",
  },
  error: {
    color: colors.live,
    fontWeight: "800",
  },
  disabled: {
    opacity: 0.45,
  },
  pressed: {
    opacity: 0.72,
  },
});

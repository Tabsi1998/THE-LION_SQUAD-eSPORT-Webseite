import { Ionicons } from "@expo/vector-icons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Alert, Linking, Pressable, RefreshControl, ScrollView, StyleSheet, Switch, View } from "react-native";
import { AwardCard } from "../../components/AwardCard";
import { Card } from "../../components/Card";
import { HonourList, type Honour } from "../../components/Honours";
import { InternalTag } from "../../components/InternalTag";
import { FriendButton } from "../../components/FriendButton";
import type { Relationship } from "../../lib/friends";
import { EmptyState, ErrorState, PartialLoadNotice, SkeletonList } from "../../components/ListState";
import { LoewenRangFrame } from "../../components/LoewenRangFrame";
import { MediaImage } from "../../components/MediaImage";
import { AccountsCard, accountGroups, type LinkedAccount } from "../../components/LinkedAccounts";
import { ReportSheet, type ReportDraft } from "../../components/ReportSheet";
import { Screen } from "../../components/Screen";
import { SegmentedTabs } from "../../components/SegmentedTabs";
import { Body, Heading, Muted, Title } from "../../components/Text";
import { useAuth } from "../../auth/AuthContext";
import { PublicSeasonFindsCard } from "../../seasons/SeasonFinds";
import { PinnedAwardsCard, type PublicAchievementData, PublicAchievementsTab } from "../../achievements/profile/PublicAchievements";
import { prestigeStars } from "../../achievements/showcase/model";
import { api, errorMessage } from "../../lib/api";
import { idSegment, usernameSegment } from "../../lib/apiIds";
import { useKeyedLoad } from "../../lib/useKeyedLoad";
import type { Award } from "../../lib/awards";
import { formatDate, formatStatus } from "../../lib/format";
import { openLink } from "../../lib/openLink";
import { showLapTime } from "../../lib/laptime";
import { CountUp } from "../../components/motion";
import { blockUser, listBlocked, unblockUser } from "../../lib/moderation";
import type { AppStackParamList, ProfileTabKey } from "../../navigation/types";
import { seasonScrollProps } from "../../seasons/sky/scroll";
import { colors, radius, numeric, typeScale } from "../../theme";
import type { LiveStream, PersonalReferenceItem } from "../../types";
import { RecordCard } from "./profile/TournamentPath";
import { ProfileReferences } from "./profile/ProfileReferences";
import { useMemberPlacements } from "../../lib/memberPlacements";
import { Button } from "../../components/Button";
import { LeagueOverallStanding } from "../../components/league/LeagueOverallStanding";
import { LeagueSeasonHistory } from "../../components/league/LeagueSeasonHistory";
import { LeagueCurrentCard } from "../../components/league/LeagueCurrentCard";
import type { LeagueCurrentRow } from "../../lib/leagueCurrent";
import { LeagueSeasonLine } from "../../components/league/LeagueSeasonLine";
import { LeagueMomentHint } from "../../components/league/LeagueMomentHint";
import type { LeagueMoment } from "../../lib/leagueMoments";
import { RewardChip } from "../../components/league/RewardArt";
import { EmblemRow, TrophyCabinet } from "../../components/league/TrophyCabinet";
import type { RewardAward } from "../../lib/leagueRewards";
import type { OverallStandingRow } from "../../lib/leagueOverall";
import type { LeagueHistoryRow } from "../../lib/leagueTeam";
import type { TrophyAward } from "../../lib/trophies";
import { GamePlaquePill } from "../../components/GamePlaque";
import { gameLabel } from "../../lib/gamePlaque";

type Props = NativeStackScreenProps<AppStackParamList, "PublicProfile">;

export type PublicProfilePayload = {
  id: string;
  username: string;
  display_name?: string | null;
  avatar_url?: string | null;
  banner_url?: string | null;
  // Auszeichnungen (#230): nur aus öffentlichen Turnieren; das gewählte Banner steht im Kopf.
  awards?: Award[];
  // Ehrungen (#848): aus der Mitgliederakte - nur mit Freigabe des Vereins und dem Schalter der Person.
  honours?: Honour[];
  featured_award?: Award | null;
  // Liga (#2173, docs/LIGA.md F.2/F.4): der Titel neben dem Namen und die Seasons der Person.
  featured_title?: RewardAward | null;
  league_history?: LeagueHistoryRow[];
  // Aktuelle Ligen (#2590, Web #1630): je Co-Team in einer laufenden Staffel Platz, Zone und nächstes Spiel - ältere Server ohne das Feld.
  league_current?: LeagueCurrentRow[];
  // Saisonende (#2584, F.8): je Co-Team der jüngste bestätigte Ausgang - nach der Regel des Profils, ältere Server liefern es nicht.
  league_moments?: LeagueMoment[];
  // Trophäen (#2425, Nr. 34c): bis zu drei Embleme neben dem Namen - nur Öffentliches, nie Ruhendes. Ältere Server liefern das Feld nicht.
  featured_emblems?: TrophyAward[];
  // Gesamtwertung über Seasons (F.5, #2215): Platz je Zeitraum und Liga N - nach derselben Sichtbarkeit wie die Ligaseite.
  league_overall?: OverallStandingRow[];
  bio?: string | null;
  role?: string | null;
  created_at?: string | null;
  birth_date?: string | null;
  country?: string | null;
  city?: string | null;
  discord_name?: string | null;
  twitch_handle?: string | null;
  show_twitch_embed?: boolean;
  youtube_handle?: string | null;
  instagram_handle?: string | null;
  x_handle?: string | null;
  steam_id?: string | null;
  epic_id?: string | null;
  psn_id?: string | null;
  xbox_id?: string | null;
  nintendo_fc?: string | null;
  ea_id?: string | null;
  riot_id?: string | null;
  battlenet_id?: string | null;
  faceit_handle?: string | null;
  startgg_handle?: string | null;
  roblox_handle?: string | null;
  osu_handle?: string | null;
  lichess_handle?: string | null;
  github_handle?: string | null;
  kick_handle?: string | null;
  reddit_handle?: string | null;
  spotify_handle?: string | null;
  threads_handle?: string | null;
  facebook_handle?: string | null;
  linkedin_handle?: string | null;
  snapchat_handle?: string | null;
  pinterest_handle?: string | null;
  telegram_handle?: string | null;
  wargaming_handle?: string | null;
  bungie_handle?: string | null;
  mastodon_handle?: string | null;
  bluesky_handle?: string | null;
  website?: string | null;
  main_platform?: string | null;
  main_platforms?: string[];
  input_devices?: string[];
  preferred_role?: string | null;
  gaming_subscriptions?: string[] | string | null;
  favorite_games?: string[];
  is_club_member?: boolean;
  // Vereinsprofil (#1267): Adresse und Funktion nur bei einem aktiven, mit dem Konto verbundenen Vereinsprofil - ältere Server
  // schicken die Felder nicht.
  club_profile_slug?: string | null;
  club_role_title?: string | null;
  user_type?: string;
  membership?: Record<string, unknown> | null;
  socials?: Array<{ platform?: string; value?: string; url?: string }>;
  // Verknüpfte Konten (#459): das Häkchen kommt vom Server, nie aus dem Text.
  verified_platforms?: string[];
  linked_accounts?: LinkedAccount[];
  can_message?: boolean;
  relationship?: Relationship | null;
  stats?: Record<string, number | string | undefined>;
  achievement_level?: { level?: number; title?: string; points?: number; progress?: number; prestige?: number; rank_name?: string };
  badges?: any[];
  tournaments?: any[];
  f1_bests?: any[];
  teams?: any[];
  // Referenzen (#1149): dieselbe Liste wie im eigenen Profil - Turniere, Fast Laps, Jahreswertung.
  references?: { items?: PersonalReferenceItem[]; stats?: Record<string, number> } | null;
  privacy_public_profile?: boolean;
};

// Erfolge II (#619): Vergaben, Gruppen, die Angehefteten, die gefundenen Geheimen - oder „privat“.
type AchievementPayload = PublicAchievementData;

export type ProfileTabCounts = {
  /** Eigenes Profil (ohne „So sehen dich andere“): alle Reiter, leere sagen, was man tun kann. */
  own: boolean;
  clubMember?: boolean;
  achievements?: number;
  awards?: number;
  references?: number;
  teams?: number;
  honours?: number;
};

/** Die Reiter (#1149): eigenes und fremdes Profil in derselben Reihenfolge, Referenzen (Turniere, Fast Laps,
 * Jahreswertung) und Trophäen (Pokale, Banner, Liga-Belohnungen) getrennt. Profile ohne Nullen (#1916, wie #1268 im Web): andere
 * sehen nur Reiter mit Inhalt; das eigene Profil behält alle (Ehrungen für Mitglieder) mit einem Satz und Weg. */
/**
 * Vereinsprofil (#1267, wie ClubProfileHint im Web): „Vereinsmitglied · Funktion“ mit dem Weg zur offiziellen Vereinsseite. Nur mit
 * `club_profile_slug` vom Server; die Funktion „Mitglied“ steht nicht noch einmal da.
 */
export function clubProfileHint(profile: { club_profile_slug?: string | null; club_role_title?: string | null } | null | undefined): { label: string; path: string } | null {
  const slug = String(profile?.club_profile_slug || "").trim();
  if (!slug) return null;
  const role = String(profile?.club_role_title || "").trim();
  return { label: role && role !== "Mitglied" ? `Vereinsmitglied · ${role}` : "Vereinsmitglied", path: `/members/${encodeURIComponent(slug)}` };
}

function ClubProfileHint({ hint }: { hint: { label: string; path: string } }) {
  return (
    <Pressable
      onPress={() => { openLink(hint.path); }}
      accessibilityRole="link"
      accessibilityLabel={`${hint.label} – zum Vereinsprofil`}
      hitSlop={{ top: 12, bottom: 12, left: 4, right: 4 }}
      style={({ pressed }) => [styles.clubHint, pressed && styles.clubHintPressed]}
      testID="profile-club-hint"
    >
      <Ionicons name="ribbon-outline" size={12} color={colors.gold} />
      <Muted style={styles.clubHintText} numberOfLines={1}>{hint.label}</Muted>
    </Pressable>
  );
}

export function profileTabs({ own, clubMember = false, achievements = 0, awards = 0, references = 0, teams = 0, honours = 0 }: ProfileTabCounts): Array<{ key: ProfileTabKey; label: string }> {
  const tabs: Array<{ key: ProfileTabKey; label: string; shown: boolean }> = [
    { key: "overview", label: "Übersicht", shown: true },
    { key: "achievements", label: "Erfolge", shown: own || achievements > 0 },
    // Trophäen (#2425, früher „Auszeichnungen“): Turnier-Pokale und Liga-Belohnungen in einer Vitrine.
    { key: "awards", label: "Trophäen", shown: own || awards > 0 },
    { key: "references", label: "Referenzen", shown: own || references > 0 },
    { key: "teams", label: "Teams", shown: own || teams > 0 },
    { key: "honours", label: "Ehrungen", shown: honours > 0 || (own && clubMember) },
  ];
  return tabs.filter((tab) => tab.shown).map(({ key, label }) => ({ key, label }));
}

/** Die Zahlenleiste im Profilkopf (#1149) - nur Kennzahlen über null (#1916, wie #1268 im Web). */
export function profileStats(profile: Pick<PublicProfilePayload, "stats" | "achievement_level" | "tournaments" | "f1_bests">): Array<{ key: string; label: string; value: number; tone?: "gold" }> {
  const stats = profile.stats || {};
  return [
    { key: "points", label: "Punkte", value: Number(stats.points ?? profile.achievement_level?.points ?? 0), tone: "gold" as const },
    { key: "wins", label: "Siege", value: Number(stats.wins ?? 0) },
    { key: "top3", label: "Podium", value: Number(stats.top3 ?? 0) },
    { key: "tournaments", label: "Turniere", value: Number(stats.tournaments ?? profile.tournaments?.length ?? 0) },
    { key: "fastlaps", label: "Fast Laps", value: Number(stats.fast_laps ?? profile.f1_bests?.length ?? 0) },
  ].filter((stat) => stat.value > 0);
}

/** Was nur das eigene Profil zeigt (#1149) - ohne „So sehen dich andere“. */
export type OwnProfileParts = {
  /** Kasten „Nur für dich“ oben in der Übersicht. */
  privateBox: React.ReactNode;
  achievements: React.ReactNode;
  awards: React.ReactNode;
  references: React.ReactNode;
  teams: React.ReactNode;
  honours: React.ReactNode;
  /** Ohne öffentliches Profil (privat): Kopf aus dem eigenen Konto. */
  fallback: PublicProfilePayload;
  refresh: () => Promise<void> | void;
  initialTab?: ProfileTabKey;
  /** Banner, Titel und Embleme im Kopf aus der eigenen Liste (`/me/awards`) - nach einer Wahl gleich aktuell (#2425). */
  featuredAward?: Award | null;
  featuredTitle?: RewardAward | null;
  featuredEmblems?: TrophyAward[];
};

type Nav = { navigate: (screen: never, params?: never) => void };

export function PublicProfileScreen({ navigation, route }: Props) {
  return <ProfileView username={route.params.username} navigation={navigation as unknown as Nav} />;
}

/**
 * Ein Aufbau für jedes Profil (#1149): Kopf mit Bild, Level und Zahlenleiste, darunter die Reiter. Mit `own` ist es das
 * eigene Profil: Schalter „So sehen dich andere“, Kasten „Nur für dich“, eigene Erfolge, Auszeichnungen (als Banner
 * wählbar), Referenzen und Teams. Mit dem Schalter zeigt es genau, was die Privatsphäre allen zeigt.
 */
type ProfileData = { profile: PublicProfilePayload | null; achievements: AchievementPayload };
const NO_ACHIEVEMENTS: AchievementPayload = { awards: [], groups: [] };

export function ProfileView({ username, navigation, own, header, scrollRef }: { username: string; navigation: Nav; own?: OwnProfileParts; header?: React.ReactNode; scrollRef?: React.RefObject<ScrollView | null> }) {
  const { user: me } = useAuth();
  // Melden und Blockieren (#414): der Blockier-Stand kommt aus der eigenen Liste, nicht aus dem Profil.
  const [blockedByMe, setBlockedByMe] = useState(false);
  const [report, setReport] = useState<(Omit<ReportDraft, "category" | "details"> & { targetName?: string }) | null>(null);
  const [liveStreams, setLiveStreams] = useState<LiveStream[]>([]);
  const [tab, setTab] = useState<ProfileTabKey>(own?.initialTab || "overview");
  const [asOthers, setAsOthers] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const ownMode = Boolean(own) && !asOthers;
  // Laden je Profil und Ansicht (#1000): ein anderes Profil zeigt nie das vorige, verspätete Antworten werden verworfen,
  // ein gescheitertes Nachladen lässt den letzten Stand gekennzeichnet stehen. Die Erfolge sind ein Teil: kommen sie
  // nicht, bleibt ihr letzter Stand.
  const fetchProfile = useCallback(async (key: string, previous: ProfileData | null): Promise<ProfileData> => {
    const split = key.indexOf(":");
    const view = key.slice(0, split);
    const name = key.slice(split + 1);
    const { data } = await api.get<PublicProfilePayload>(`/users/public/${usernameSegment(name)}`, view === "public" ? { params: { view_as: "public" } } : undefined);
    const loaded = data || null;
    let achievements = previous?.achievements || NO_ACHIEVEMENTS;
    if (loaded?.id) {
      try {
        achievements = (await api.get<AchievementPayload>(`/achievements/user/${idSegment(loaded.id)}`)).data || NO_ACHIEVEMENTS;
      } catch {
        // Erfolge sind ein Teil der Seite - der letzte Stand bleibt.
      }
    } else {
      achievements = NO_ACHIEVEMENTS;
    }
    return { profile: loaded, achievements };
  }, []);
  const { data, loading, error: loadError, problem, stale, reload: load } = useKeyedLoad(`${asOthers ? "public" : "full"}:${username}`, fetchProfile);
  const profile = data?.profile ?? null;
  const achievements = data?.achievements ?? NO_ACHIEVEMENTS;
  const error = loadError ? errorMessage(loadError, "Profil konnte nicht geladen werden.") : "";

  // Blockier-Stand und Live-Streams laufen still neben jedem geladenen Stand.
  const profileId = profile?.id;
  useEffect(() => {
    if (!profileId || !me?.id || profileId === me.id) return undefined;
    let active = true;
    listBlocked()
      .then((entries) => { if (active) setBlockedByMe(entries.some((entry) => (entry.blocked_id || entry.user?.id) === profileId)); })
      .catch(() => { if (active) setBlockedByMe(false); });
    return () => { active = false; };
  }, [me?.id, profileId]);
  useEffect(() => {
    if (!data) return undefined;
    let active = true;
    api.get<LiveStream[]>("/streams/live")
      .then(({ data: streams }) => { if (active) setLiveStreams(Array.isArray(streams) ? streams : []); })
      .catch(() => { if (active) setLiveStreams([]); });
    return () => { active = false; };
  }, [data]);

  useEffect(() => {
    if (own?.initialTab) setTab(own.initialTab);
  }, [own?.initialTab]);


  // Melden und Blockieren (#414) über „Mehr“ neben Nachricht und Freund.
  const toggleBlock = useCallback(() => {
    if (!profile?.id) return;
    const run = async () => {
      try {
        if (blockedByMe) await unblockUser(profile.id);
        else await blockUser(profile.id);
        setBlockedByMe(!blockedByMe);
        await load();
      } catch (err) {
        Alert.alert("Das hat nicht geklappt", errorMessage(err, "Blockierung konnte nicht geändert werden."));
      }
    };
    if (blockedByMe) {
      void run();
      return;
    }
    Alert.alert("Benutzer blockieren?", "Direktnachrichten und Freundschaftsanfragen werden in beide Richtungen unterbunden. Du kannst das unter Einstellungen → Datenschutz wieder aufheben.", [
      { text: "Abbrechen", style: "cancel" },
      { text: "Blockieren", style: "destructive", onPress: () => { void run(); } },
    ]);
  }, [blockedByMe, load, profile?.id]);

  const openMoreMenu = useCallback(() => {
    if (!profile?.id) return;
    const name = profile.display_name || profile.username;
    Alert.alert(name, undefined, [
      { text: "Benutzer melden", onPress: () => setReport({ targetUserId: profile.id, targetName: name, direct: true }) },
      { text: blockedByMe ? "Blockierung aufheben" : "Blockieren", style: blockedByMe ? "default" : "destructive", onPress: toggleBlock },
      { text: "Abbrechen", style: "cancel" },
    ]);
  }, [blockedByMe, profile?.display_name, profile?.id, profile?.username, toggleBlock]);


  // Ohne öffentliches Profil (privat) zeigt das eigene Profil den Kopf aus dem Konto - die Inhalte kommen ohnehin von dort.
  const shown = profile || (ownMode ? own?.fallback || null : null);
  // Konten einmal sauber (#527): ein Kasten mit Socials und Spielkonten, jedes Konto genau einmal.
  const accounts = useMemo(() => accountGroups(shown), [shown]);
  const liveStream = useMemo(() => {
    const twitch = cleanHandle(shown?.twitch_handle).toLowerCase();
    if (!shown || !twitch) return null;
    return liveStreams.find((stream) => (
      cleanHandle(stream.twitch_login).toLowerCase() === twitch ||
      stream.user_id === shown.id ||
      stream.username === shown.username
    )) || null;
  }, [liveStreams, shown]);
  const stats = shown?.stats || {};
  const headerStats = shown ? profileStats(shown) : [];
  const display = shown?.display_name || shown?.username || "Spieler";
  const member = Boolean(shown?.is_club_member);
  const clubHint = clubProfileHint(shown);
  // Wie im Web: ein privates Profil zeigt anderen weder Referenzen noch Teams (der Server antwortet ohnehin mit 404).
  const hiddenForOthers = !ownMode && shown?.privacy_public_profile === false;
  // Vereinsplatzierungen (#1945): bei Vereinsmitgliedern über ihr öffentlich verknüpftes Vereinsprofil - nicht im eigenen
  // Profil (das lädt sie selbst) und nie bei einem privaten Profil.
  const club = useMemberPlacements({ own: false, username: shown?.username || "", enabled: !ownMode && !hiddenForOthers && Boolean(shown?.is_club_member) });
  const referenceCount = hiddenForOthers ? 0 : (Array.isArray(shown?.references?.items) ? shown?.references?.items?.length || 0 : 0) + (shown?.tournaments?.length || 0) + (shown?.f1_bests?.length || 0) + (club?.references.length || 0);
  const tabs = profileTabs({
    own: ownMode,
    clubMember: member,
    achievements: achievements.awards?.length || 0,
    awards: shown?.awards?.length || 0,
    references: referenceCount,
    teams: hiddenForOthers ? 0 : shown?.teams?.length || 0,
    honours: shown?.honours?.length || 0,
  });
  const activeTab = tabs.some((item) => item.key === tab) ? tab : "overview";
  const refresh = () => {
    setRefreshing(true);
    void load().finally(() => setRefreshing(false));
    if (own) void own.refresh();
  };

  // Auszeichnung antippen (#230): zum Turnier - über dem Tab, in dem man ist (#1144).
  const openAward = (award: Award) => {
    const target = award.tournament?.slug || award.tournament?.id;
    if (target) navigation.navigate("TournamentDetail" as never, { id: target } as never);
  };
  const openReference = (item: PersonalReferenceItem) => {
    if (!item.target_id) return;
    if (item.kind === "fastlap") navigation.navigate("FastLapDetail" as never, { id: item.target_id } as never);
    else if (item.kind === "season") navigation.navigate("SeasonPass" as never);
    else navigation.navigate("TournamentDetail" as never, { id: item.target_id } as never);
  };

  const ownSwitch = own ? (
    <View style={styles.asOthers} testID="profile-as-others">
      <View style={styles.flex}>
        <Body style={styles.strong}>So sehen dich andere</Body>
        <Muted>{asOthers ? "Nur, was deine Privatsphäre allen zeigt – ohne Anmeldung." : "Aus: du siehst alles, auch „Nur für dich“."}</Muted>
      </View>
      <Switch
        value={asOthers}
        onValueChange={setAsOthers}
        accessibilityLabel="So sehen dich andere"
        trackColor={{ false: "rgba(255,255,255,0.16)", true: "rgba(35,170,225,0.45)" }}
        thumbColor={asOthers ? colors.cyan : colors.muted}
        testID="profile-as-others-switch"
      />
    </View>
  ) : null;

  if (loading && !shown) {
    return (
      <Screen>
        {header}
        <SkeletonList count={4} hasImage={false} />
      </Screen>
    );
  }

  if (!shown) {
    return (
      <Screen padded={false}>
        <ScrollView ref={scrollRef} contentContainerStyle={styles.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={colors.cyan} />}>
          {header}
          {ownSwitch}
          {own ? (
            <EmptyState icon="lock-closed-outline" title="Dein Profil ist privat" detail="Andere sehen dein Profil nicht. Öffentlich stellst du es unter Einstellungen → Datenschutz." />
          ) : (
            <ErrorState title="Profil nicht sichtbar" detail={error || "Dieses Profil ist privat oder wurde entfernt."} problem={problem} onRetry={() => { void load(); }} />
          )}
        </ScrollView>
      </Screen>
    );
  }

  const references = Array.isArray(shown.references?.items) ? shown.references?.items || [] : [];
  const moreTournaments = openTournaments(shown.tournaments, references);
  const featuredAward = ownMode && own?.featuredAward !== undefined ? own.featuredAward : shown.featured_award || null;
  const featuredTitle = ownMode && own?.featuredTitle !== undefined ? own.featuredTitle : shown.featured_title || null;
  const featuredEmblems = ownMode && own?.featuredEmblems ? own.featuredEmblems : shown.featured_emblems || [];

  return (
    <Screen padded={false}>
      <ScrollView
        ref={scrollRef}
        {...(own ? seasonScrollProps("Profile") : {})}
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={colors.cyan} />}
        testID={own ? "own-profile" : "public-profile"}
      >
        {header}
        {/* Nachladen gescheitert (#1000): das Profil ist ausdrücklich der letzte Stand. */}
        {stale && problem ? <PartialLoadNotice problem={problem} onRetry={() => { void load(); }} testID="profile-stale" /> : null}
        {featuredAward ? (
          <View style={styles.featured} testID="profile-featured-award">
            <AwardCard award={featuredAward} featured onPress={() => openAward(featuredAward)} />
          </View>
        ) : null}
        <View style={styles.hero}>
          <MediaImage
            uri={shown.banner_url}
            style={styles.banner}
            fallback={<Ionicons name="person-circle-outline" color={colors.cyan} size={52} />}
          />
          <View style={styles.heroShade} />
          {/* Löwen-Rang (#1457): das Profilbild im Rahmen seines Rangs, mit Schild, Glanz und Signatur - wie im Web. */}
          <View style={styles.frameStage}>
            <LoewenRangFrame
              level={Number(shown.achievement_level?.level || stats.level || 1)}
              prestige={shown.achievement_level?.prestige}
              rankName={shown.achievement_level?.rank_name}
              size="profile"
              testID="profile-level-ring"
            >
              <MediaImage
                uri={shown.avatar_url}
                style={styles.avatar}
                fallback={<Body style={styles.avatarInitial}>{display.slice(0, 1).toUpperCase()}</Body>}
              />
            </LoewenRangFrame>
          </View>
          <View style={styles.identityCard}>
            <View style={styles.identityText}>
              <Muted>@{shown.username}{shown.created_at ? ` · dabei seit ${formatDate(shown.created_at)}` : ""}</Muted>
              <Title>{display}</Title>
              {/* Titel und bis zu drei Embleme neben dem Namen (F.4, #2425) - im eigenen Profil aus der eigenen Liste. */}
              {featuredTitle || featuredEmblems.length ? (
                <View style={styles.wrap}>
                  {featuredTitle ? <RewardChip award={featuredTitle} testID="profile-featured-title" /> : null}
                  <EmblemRow emblems={featuredEmblems} testID="profile-featured-emblems" />
                </View>
              ) : null}
              <View style={styles.wrap}>
                {clubHint ? <ClubProfileHint hint={clubHint} /> : <Pill label={member ? "Vereinsmitglied" : "Community"} tone={member ? "success" : "cyan"} />}
                <Pill label={`${shown.achievement_level?.title || `Level ${shown.achievement_level?.level || stats.level || 1}`}${Number(shown.achievement_level?.prestige || 0) > 0 ? ` ${prestigeStars(shown.achievement_level?.prestige)}` : ""}`} tone="gold" />
              </View>
              {!own && shown.can_message ? (
                <Button compact arrow={false} icon="chatbubble-ellipses-outline" label="Nachricht" onPress={() => navigation.navigate("DirectThread" as never, { userId: shown.id, title: display } as never)} testID="profile-message" />
              ) : null}
              {/* Freund hinzufügen (#240): der Zustand kommt aus der Profil-Antwort und wird live nachgeladen. */}
              {!own && shown.relationship && shown.relationship.status !== "self" ? <FriendButton userId={shown.id} initial={shown.relationship} /> : null}
              {!own && me?.id && shown.id !== me.id ? (
                <Button compact variant="secondary" icon="ellipsis-horizontal" label={blockedByMe ? "Blockiert" : "Mehr"} accessibilityLabel="Melden oder blockieren" onPress={openMoreMenu} testID="profile-more" />
              ) : null}
              <ReportSheet draft={report} onClose={() => setReport(null)} onSent={() => Alert.alert("Danke", "Die Moderation sieht sich das an.")} />
            </View>
          </View>
        </View>

        {/* Die Zahlenleiste (#1149): dieselben Zahlen im eigenen und im fremden Profil - nur, was über null ist (#1916). */}
        {headerStats.length ? (
          <View style={styles.statBar} testID="profile-stats">
            {headerStats.map((stat) => (
              <BarStat key={stat.key} label={stat.label} value={stat.value} tone={stat.tone} testID={`profile-stat-${stat.key}`} />
            ))}
          </View>
        ) : null}

        {ownSwitch}

        <SegmentedTabs items={tabs} value={activeTab} onChange={setTab} />

        {activeTab === "overview" ? (
          <>
            {ownMode ? own?.privateBox : null}
            <Card style={styles.card}>
              <Heading>Spielerprofil</Heading>
              {shown.bio ? <Body>{shown.bio}</Body> : <Muted>Keine Bio freigegeben.</Muted>}
            </Card>

            {/* Aktuelle Ligen (#2590): laufende Staffeln vor der Historie, wie im Web. */}
            {hiddenForOthers ? null : <LeagueCurrentCard rows={shown.league_current} nameOf={(row) => row.display_name || row.squad_name} testID="profile-league-current" />}
            {/* Saisonverlauf als Linie (#2590, Web #1630): Platz je Season auf der Leiter aus Liga N und Platz. */}
            {hiddenForOthers ? null : <LeagueSeasonLine rows={shown.league_history} testID="profile-season-line" />}

            {/* Season-Historie (#2173, F.2): je abgeschlossener Liga-Staffel Platz, Meister, Auf- oder Abstieg. */}
            {hiddenForOthers ? null : <LeagueSeasonHistory rows={shown.league_history} showTeam testID="profile-league-history" />}

            {/* Saisonende (#2584, F.8): Aufstieg, Abstieg oder Meister - „Moment ansehen“ nur im eigenen Profil. */}
            {hiddenForOthers ? null : <LeagueMomentHint rows={shown.league_moments} canReplay={ownMode} testID="profile-league-moments" />}

            {/* Gesamtwertung über Seasons (F.5, #2215): Platz je Zeitraum und Liga N, mit Weg zur Gesamtwertung. */}
            {hiddenForOthers ? null : <LeagueOverallStanding rows={shown.league_overall} showTeam testID="profile-league-overall" />}

            {/* Bilanz gegen Gegner (#1193): die fünf häufigsten - für andere nur Gegner mit öffentlichem Profil. */}
            <RecordCard
              username={shown.username}
              publicView={!ownMode}
              onOpenUser={(name) => navigation.navigate("PublicProfile" as never, { username: name } as never)}
              onOpenTeam={(id) => navigation.navigate("TeamDetail" as never, { id } as never)}
            />

            {/* Angeheftete Erfolge (#619) zuerst, wie im Web - „Alle ansehen“ führt in den Reiter. */}
            {!achievements.achievements_hidden ? <PinnedAwardsCard pinned={achievements.pinned || []} onShowAll={() => setTab("achievements")} /> : null}

            {/* Saison-Fundstücke (#678): nur mit dem Schalter der Person - und nur die Summen. */}
            <PublicSeasonFindsCard userId={shown.id} own={ownMode} />

            <InfoGrid
              title="Öffentliche Infos"
              rows={[
                ["Mitglied seit", formatDate(shown.created_at)],
                ["Geburtstag", shown.birth_date ? formatDate(shown.birth_date, { relative: false }) : ""],
                ["Ort", [shown.city, shown.country].filter(Boolean).join(", ")],
                ["Mitgliedschaft", membershipLabel(shown)],
              ]}
            />

            <InfoGrid
              title="Gaming Setup"
              rows={[
                ["Lieblingsspiele", (shown.favorite_games || []).join(", ")],
                ["Plattformen", listValue(shown.main_platforms?.length ? shown.main_platforms : shown.main_platform)],
                ["Eingabe", listValue(shown.input_devices)],
                ["Abos", listValue(shown.gaming_subscriptions)],
                // Freitext (#2126): genau so, wie die Person ihn eingetragen hat - ohne Freigabe schickt der Server nichts.
                ["Rolle", shown.preferred_role || ""],
              ]}
            />

            {shown.show_twitch_embed && shown.twitch_handle ? (
              <ProfileStreamCard profile={shown} stream={liveStream} />
            ) : null}

            <AccountsCard groups={accounts} />
          </>
        ) : null}

        {activeTab === "achievements" ? (ownMode ? own?.achievements : <PublicAchievementsTab data={achievements} displayName={display} />) : null}

        {activeTab === "awards" ? (ownMode ? own?.awards : (
          <View style={styles.list} testID="public-profile-awards">
            {/* Trophäen (#2425, Nr. 59): Turnier-Pokale und Liga-Belohnungen in einer Vitrine mit Filtern. */}
            <TrophyCabinet awards={shown.awards as TrophyAward[]} testID="profile-trophies" empty="Noch keine Trophäen aus öffentlichen Wettbewerben." />
          </View>
        )) : null}

        {activeTab === "references" ? (ownMode ? own?.references : (
          references.length || club?.references.length ? (
            // Referenzen im neuen Design (#1945): Kopf ohne Nullen, Liga-Weg, Chronik je Jahr.
            <View style={styles.list} testID="public-profile-references">
              <ProfileReferences
                personal={references}
                club={club}
                username={shown.username}
                publicView
                onOpenSeason={(target) => navigation.navigate("ReferenceSeason" as never, target as never)}
                onOpenPersonal={openReference}
                empty={null}
              />
              {/* Wie im Web (#1317): Turniere ohne Ergebnis stehen darunter - mit dem Spiel als Plakette. */}
              {moreTournaments.length ? (
                <View style={styles.list} testID="public-profile-open-tournaments">
                  <Heading>Weitere Teilnahmen</Heading>
                  <TournamentTab items={moreTournaments} onOpen={(item) => navigation.navigate("TournamentDetail" as never, { id: item.slug || item.id } as never)} />
                </View>
              ) : null}
            </View>
          ) : (shown.tournaments || []).length || (shown.f1_bests || []).length ? (
            <>
              <TournamentTab items={shown.tournaments || []} onOpen={(item) => navigation.navigate("TournamentDetail" as never, { id: item.slug || item.id } as never)} />
              {(shown.f1_bests || []).length ? <FastLapTab items={shown.f1_bests || []} onOpen={(item) => navigation.navigate("FastLapDetail" as never, { id: item.challenge?.slug || item.challenge?.id } as never)} /> : null}
            </>
          ) : <EmptyState icon="ribbon-outline" title="Noch keine Referenzen" detail="Turniere und Fast-Lap-Zeiten erscheinen hier, sobald sie öffentlich sind." />
        )) : null}

        {activeTab === "teams" ? (ownMode ? own?.teams : <TeamTab items={shown.teams || []} onOpen={(item) => navigation.navigate("TeamDetail" as never, { id: item.id } as never)} />) : null}

        {activeTab === "honours" ? (ownMode ? own?.honours : (
          (shown.honours || []).length ? (
            <Card style={styles.card} testID="public-profile-honours">
              <HonourList honours={shown.honours || []} />
            </Card>
          ) : <EmptyState icon="ribbon-outline" title="Keine Ehrungen freigegeben" detail="Ehrungen aus der Mitgliederakte stehen hier, wenn der Verein sie freigibt und die Person sie zeigt." tone="gold" />
        )) : null}
      </ScrollView>
    </Screen>
  );
}

function ProfileStreamCard({ profile, stream }: { profile: PublicProfilePayload; stream: LiveStream | null }) {
  const channel = cleanHandle(profile.twitch_handle);
  const url = stream?.stream_url || (channel ? `https://www.twitch.tv/${channel}` : "");
  if (!channel) return null;
  return (
    <Pressable onPress={() => url ? Linking.openURL(url).catch(() => {}) : undefined} style={({ pressed }) => [pressed && styles.pressed]}>
      <Card style={[styles.card, styles.streamProfileCard]}>
        <View style={styles.cardTop}>
          <View style={styles.streamIcon}>
            <Ionicons name="radio-outline" color={stream ? colors.live : colors.cyan} size={20} />
          </View>
          <View style={styles.flex}>
            <Muted style={stream ? styles.liveText : styles.textCyan}>{stream ? "JETZT LIVE" : "TWITCH"}</Muted>
            <Heading>{channel}</Heading>
            <Muted numberOfLines={2}>{stream?.title || "Stream auf Twitch öffnen"}</Muted>
            {stream?.game_name || stream?.viewer_count ? (
              <Muted>{[stream.game_name, stream.viewer_count ? `${stream.viewer_count} Zuschauer` : ""].filter(Boolean).join(" · ")}</Muted>
            ) : null}
          </View>
          <Ionicons name="open-outline" color={colors.muted} size={18} />
        </View>
      </Card>
    </Pressable>
  );
}

/** Turniere ohne Ergebnis (wie `openTournaments` im Web): was schon als Referenz steht, kommt nicht noch einmal. */
export function openTournaments(tournaments: any[] | null | undefined, references: Array<{ target_id?: string | null }>): any[] {
  const targets = new Set(references.map((item) => item.target_id).filter(Boolean));
  return (tournaments || []).filter((item) => !targets.has(item.slug) && !targets.has(item.id));
}

export function TournamentTab({ items, onOpen }: { items: any[]; onOpen: (item: any) => void }) {
  if (!items.length) return <EmptyState icon="calendar-outline" title="Keine Turniere" detail="Keine Turnierhistorie sichtbar." />;
  return (
    <View style={styles.list}>
      {items.map((item) => (
        <Pressable key={item.id} onPress={() => onOpen(item)} style={({ pressed }) => [pressed && styles.pressed]}>
          <Card style={styles.card}>
            <View style={styles.cardTop}>
              <View style={styles.flex}>
                {/* Spiel-Plakette (#1317): das Spiel als Plakette mit Namen in einer Pille - wie im Web. */}
                {item.game ? (
                  <GamePlaquePill game={{ ...item.game, display_name: gameLabel(item.game, item.game_name) }} testID={`profile-tournament-game-${item.id}`} />
                ) : (
                  <Muted>{item.game_name || "Turnier"}</Muted>
                )}
                <Heading>{item.title}</Heading>
                <Muted>{formatDate(item.start_date)} · {formatStatus(item.status || item.registration_status)}</Muted>
                {/* Vereinsintern (#2531, Web #2521): eine Teilnahme, die Gäste nicht sehen. */}
                {item.internal ? <View style={styles.internalTag}><InternalTag testID={`internal-tag-tournament-${item.id}`} /></View> : null}
              </View>
              <Rank rank={item.final_position} />
            </View>
          </Card>
        </Pressable>
      ))}
    </View>
  );
}

function FastLapTab({ items, onOpen }: { items: any[]; onOpen: (item: any) => void }) {
  if (!items.length) return <EmptyState icon="speedometer-outline" title="Keine Fast-Lap-Zeiten" detail="Keine Fast-Lap-Bestzeiten sichtbar." tone="gold" />;
  return (
    <View style={styles.list}>
      {items.map((item, index) => (
        <Pressable key={`${item.challenge?.id || "fastlap"}-${item.track?.id || index}`} onPress={() => item.challenge?.id ? onOpen(item) : undefined} style={({ pressed }) => [pressed && styles.pressed]}>
          <Card style={[styles.card, item.is_leader && styles.leaderCard]}>
            <View style={styles.cardTop}>
              <View style={styles.flex}>
                <Muted>{item.challenge?.title || "Fast Lap"}</Muted>
                <Heading>{[item.track?.name, item.track?.country].filter(Boolean).join(" · ") || "Strecke"}</Heading>
                <Muted>{item.is_leader ? "Pole Position" : "Bestzeit"}</Muted>
                {/* Vereinsintern (#2531, Web #2521): eine Bestzeit aus einer Challenge, die Gäste nicht sehen. */}
                {item.internal ? <View style={styles.internalTag}><InternalTag testID={`internal-tag-fastlap-${item.challenge?.id || index}`} /></View> : null}
              </View>
              <CountUp value={showLapTime(item.time_str) || "-"} play={false} flash={false} split style={[styles.time, item.is_leader && styles.gold]} />
            </View>
          </Card>
        </Pressable>
      ))}
    </View>
  );
}

function TeamTab({ items, onOpen }: { items: any[]; onOpen: (item: any) => void }) {
  if (!items.length) return <EmptyState icon="people-outline" title="Keine Teams" detail="Keine öffentlichen Teamdaten sichtbar." />;
  return (
    <View style={styles.list}>
      {items.map((team) => (
        <Pressable key={team.id} onPress={() => onOpen(team)} style={({ pressed }) => [pressed && styles.pressed]}>
          <Card style={styles.card}>
            <View style={styles.teamRow}>
              <MediaImage
                uri={team.logo_url}
                style={styles.teamLogo}
                fallback={<Body style={styles.avatarText}>{(team.tag || team.name || "?").slice(0, 2).toUpperCase()}</Body>}
              />
              <View style={styles.flex}>
                <Muted>{team.tag ? `[${team.tag}]` : "Team"}</Muted>
                <Heading>{team.name}</Heading>
                {team.description ? <Muted numberOfLines={2}>{team.description}</Muted> : null}
              </View>
              <Ionicons name="chevron-forward" color={colors.muted} size={18} />
            </View>
          </Card>
        </Pressable>
      ))}
    </View>
  );
}

function InfoGrid({ title, rows }: { title: string; rows: Array<[string, unknown]> }) {
  const visible = rows.filter(([, value]) => String(value || "").trim());
  if (!visible.length) return null;
  return (
    <Card style={styles.card}>
      <Heading>{title}</Heading>
      <View style={styles.infoGrid}>
        {visible.map(([label, value]) => (
          <View key={label} style={styles.infoCell}>
            <Muted>{label}</Muted>
            <Body style={styles.strong}>{String(value)}</Body>
          </View>
        ))}
      </View>
    </Card>
  );
}

/** Eine Zahl der Zahlenleiste im Profilkopf (#1149). */
// Kennzahlen im Kopf zählen beim Öffnen hoch (#1969), mit Tausenderpunkt; beim Nachladen leuchtet ein neuer Wert kurz auf.
function BarStat({ label, value, tone, testID }: { label: string; value: number; tone?: "gold"; testID?: string }) {
  return (
    <View style={styles.barStat} testID={testID}>
      <CountUp value={value} grouped tone={tone === "gold" ? "honor" : "brand"} style={[styles.barValue, tone === "gold" && styles.gold]} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.7} />
      <Muted style={styles.barLabel} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.7}>{label}</Muted>
    </View>
  );
}

function Rank({ rank }: { rank?: number | null }) {
  return (
    <View style={styles.rank}>
      <Body style={[styles.rankText, Number(rank || 0) <= 3 && rank ? styles.gold : null]}>{rank ? `#${rank}` : "-"}</Body>
      <Muted>Rang</Muted>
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

function cleanHandle(value?: string | null) {
  return String(value || "").trim().replace(/^@/, "").replace(/^https?:\/\/(www\.)?/i, "").replace(/^twitch\.tv\//i, "").split(/[/?#]/)[0];
}

function listValue(value?: string[] | string | null) {
  if (Array.isArray(value)) return value.filter(Boolean).join(", ");
  return String(value || "");
}

function membershipLabel(profile: PublicProfilePayload) {
  const membershipType = String(profile.membership?.membership_type || "").replace(/_/g, " ");
  if (membershipType) return membershipType;
  return profile.is_club_member ? "Vereinsmitglied" : "";
}

const styles = StyleSheet.create({
  internalTag: { marginTop: 4 },
  clubHint: {
    alignItems: "center",
    borderColor: "rgba(255,215,0,0.4)",
    borderRadius: radius.sm,
    borderWidth: 1,
    flexDirection: "row",
    flexShrink: 1,
    gap: 4,
    maxWidth: "100%",
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  clubHintPressed: {
    backgroundColor: "rgba(255,215,0,0.1)",
  },
  clubHintText: {
    color: colors.gold,
    flexShrink: 1,
    fontSize: typeScale.label,
    fontWeight: "800",
    letterSpacing: 1.2,
    textTransform: "uppercase",
  },
  asOthers: {
    alignItems: "center",
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 14,
    paddingVertical: 10,
  },
  // Der Rahmen steht mittig über der Kante des Kopfbilds; oben ragen Krone und Schwingen ins Bild.
  frameStage: {
    alignItems: "center",
    marginTop: -120,
  },
  statBar: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: 8,
    paddingVertical: 10,
  },
  content: {
    gap: 14,
    padding: 18,
    paddingBottom: 34,
  },
  hero: {
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    overflow: "hidden",
  },
  featured: {
    marginBottom: 4,
  },
  banner: {
    borderWidth: 0,
    height: 172,
    width: "100%",
  },
  heroShade: {
    backgroundColor: "rgba(0,0,0,0.28)",
    height: 172,
    left: 0,
    position: "absolute",
    right: 0,
    top: 0,
  },
  identityCard: {
    alignItems: "flex-end",
    backgroundColor: "rgba(10,10,10,0.92)",
    flexDirection: "row",
    gap: 12,
    padding: 14,
  },
  avatar: {
    height: "100%",
    width: "100%",
  },
  barStat: {
    alignItems: "center",
    flex: 1,
    gap: 1,
  },
  barValue: {
    color: colors.white,
    fontSize: 17,
    fontWeight: "900",
  },
  barLabel: {
    fontSize: typeScale.label,
    fontWeight: "800",
    textTransform: "uppercase",
  },
  avatarInitial: {
    color: colors.cyan,
    fontSize: 44,
    fontWeight: "900",
    lineHeight: 52,
  },
  avatarText: {
    color: colors.cyan,
    fontSize: 22,
    fontWeight: "900",
  },
  identityText: {
    flex: 1,
    gap: 5,
  },
  card: {
    gap: 10,
  },
  cardTop: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 12,
    justifyContent: "space-between",
  },
  list: {
    gap: 12,
  },
  flex: {
    flex: 1,
    gap: 2,
  },
  wrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  statGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  infoGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  infoCell: {
    backgroundColor: "rgba(255,255,255,0.045)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexGrow: 1,
    minWidth: "44%",
    padding: 10,
  },
  nameRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6,
  },
  linkRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10,
    paddingVertical: 5,
  },
  linkIcon: {
    alignItems: "center",
    backgroundColor: "rgba(35,170,225,0.12)",
    borderColor: "rgba(35,170,225,0.3)",
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 36,
    justifyContent: "center",
    width: 36,
  },
  leaderCard: {
    borderColor: "rgba(255,215,0,0.42)",
  },
  teamRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
  },
  teamLogo: {
    borderRadius: radius.lg,
    height: 48,
    width: 48,
  },
  pill: {
    backgroundColor: "rgba(255,255,255,0.07)",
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
  rank: {
    alignItems: "flex-end",
    minWidth: 54,
  },
  rankText: {
    color: colors.cyan,
    fontSize: 22,
    fontWeight: "900",
  },
  time: {
    ...numeric,
    color: colors.cyan,
    fontSize: 20,
    fontWeight: "900",
  },
  strong: {
    fontWeight: "900",
  },
  gold: {
    color: colors.gold,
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
  streamProfileCard: {
    borderColor: "rgba(145,70,255,0.35)",
  },
  streamIcon: {
    alignItems: "center",
    backgroundColor: "rgba(145,70,255,0.14)",
    borderColor: "rgba(145,70,255,0.38)",
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 44,
    justifyContent: "center",
    width: 44,
  },
  liveText: {
    color: colors.live,
    fontWeight: "900",
  },
  pressed: {
    opacity: 0.72,
  },
});

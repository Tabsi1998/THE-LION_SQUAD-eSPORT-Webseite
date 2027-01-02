import { Ionicons } from "@expo/vector-icons";
import { openLink } from "../../lib/openLink";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useFocusEffect, useIsFocused } from "@react-navigation/native";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { Card } from "../../components/Card";
import { FitTitle } from "../../components/FitTitle";
import { ContentCard } from "../../components/ContentCard";
import { ListItemFadeIn, useListEntrance } from "../../components/FadeIn";
import { EmptyState, SkeletonList } from "../../components/ListState";
import { Screen } from "../../components/Screen";
import { TabHeader, useTabScrollToTop } from "../../components/TabHeader";
import { seasonScrollProps } from "../../seasons/sky/scroll";
import { SeasonEdgeSlot, SeasonWidgetSlot } from "../../seasons/SeasonStage";
import { AdventHint } from "../../advent/entry";
import { Body, Heading, Muted } from "../../components/Text";
import { useAuth } from "../../auth/AuthContext";
import { useBranding } from "../../branding/BrandingProvider";
import { api, errorMessage } from "../../lib/api";
import { API_BASE_URL } from "../../config";
import { compareByNearestDate } from "../../lib/contentSort";
import { statusKind } from "../../lib/statusKinds";
import { seasonLine, splitHomeTimeline, type HomeItem } from "../../lib/dashboard";
import { childSummary, nestUnderEvents } from "../../lib/eventGroups";
import { displayName, formatEventType, formatNewsCategory, formatStatus, formatWhen, placeParts, upperDe } from "../../lib/format";
import { stationText } from "../../lib/matchText";
import { withoutRepeatedBanners } from "../../lib/newsCards";
import { isGuestUser } from "../../live";
import { afterDashboard } from "../../notifications/pushPrompt";
import { openSignIn, openTab } from "../../navigation/rootNavigation";
import { FeedbackSheet } from "../../components/FeedbackSheet";
import { YearReviewCard } from "../../components/YearReviewCard";
import { MyNextMatchCard } from "../../components/league/MyNextMatchCard";
import { WeeklyTasksCard } from "../../components/WeeklyTasksCard";
import { useLiveRefresh } from "../../realtime/LiveChangesProvider";
import type { AppStackParamList } from "../../navigation/types";
import { colors, radius, typeScale } from "../../theme";
import type { ClubEvent, DashboardAction, LiveStream, Match, MobileDashboardData, NewsPost, Tournament } from "../../types";
import { Button } from "../../components/Button";
import { noteOwnMatches } from "../../seasons/matchPause";
import { gameLabel } from "../../lib/gamePlaque";

// Was das Dashboard zeigt: eigene Matches, Turniere, Events, News, Streams und die Glocke.
const DASHBOARD_LIVE_RESOURCES = ["tournaments", "matches", "events", "news", "streams", "notifications", "teams", "f1"];

type Props = NativeStackScreenProps<AppStackParamList, "Dashboard">;
type TimelineItem = HomeItem;
type QuickActionItem = {
  icon: keyof typeof Ionicons.glyphMap;
  label: string;
  onPress: () => void;
};

const emptyDashboard: MobileDashboardData = {
  me: { tournaments: [], events: [], matches: [], staff_matches: [], actions: [] },
  public: { tournaments: [], events: [] },
  news: [],
  streams: [],
  season: null,
  stats: { my_tournaments: 0, my_events: 0, open_matches: 0, staff_matches: 0, open_actions: 0, news: 0, public_tournaments: 0, public_events: 0, live_streams: 0 },
};
const WEB_BASE_URL = API_BASE_URL.replace(/\/api\/?$/, "");
// Ein Spiel in Klärung (#1134) bleibt sichtbar - beim Spieler als „In Klärung“, bei der Turnierleitung ganz oben.
const OPEN_MATCH_STATUSES = new Set(["ready", "scheduled", "in_progress", "waiting_result", "disputed"]);

function normalizeDashboard(payload?: Partial<MobileDashboardData> | null): MobileDashboardData {
  return {
    me: {
      tournaments: Array.isArray(payload?.me?.tournaments) ? payload.me.tournaments : [],
      events: Array.isArray(payload?.me?.events) ? payload.me.events : [],
      matches: Array.isArray(payload?.me?.matches) ? payload.me.matches : [],
      staff_matches: Array.isArray(payload?.me?.staff_matches) ? payload.me.staff_matches : [],
      actions: Array.isArray(payload?.me?.actions) ? payload.me.actions : [],
    },
    public: {
      tournaments: Array.isArray(payload?.public?.tournaments) ? payload.public.tournaments : [],
      events: Array.isArray(payload?.public?.events) ? payload.public.events : [],
    },
    news: Array.isArray(payload?.news) ? payload.news : [],
    streams: Array.isArray(payload?.streams) ? payload.streams : [],
    season: payload?.season ?? null,
    stats: { ...emptyDashboard.stats, ...(payload?.stats || {}) },
  };
}

export function DashboardScreen({ navigation, route }: Props) {
  const { user, refreshMe } = useAuth();
  const { clubName } = useBranding();
  const [data, setData] = useState<MobileDashboardData>(emptyDashboard);
  // Einladung zum Verein (#507): der Vorstand hat den Mitgliedsantrag für dieses Konto freigeschaltet.
  const [invitation, setInvitation] = useState<{ open: boolean; note?: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  // Wochen-Aufgaben (#1669): laden bei jedem Nachladen der Startseite mit (Fokus, Live, Ziehen).
  const [weeklyRound, setWeeklyRound] = useState(0);
  const [error, setError] = useState("");
  // Rückmeldung (#1196): „Wie war …?“ aus den offenen Aktionen oder aus der Meldung (Parameter `feedback`).
  const [feedbackTarget, setFeedbackTarget] = useState<string | null>(null);
  const [feedbackThanks, setFeedbackThanks] = useState("");
  const routeFeedback = route?.params?.feedback || "";
  useEffect(() => {
    if (!routeFeedback) return;
    setFeedbackTarget(routeFeedback);
    navigation.setParams({ feedback: undefined });
  }, [navigation, routeFeedback]);
  // Die Listen der Abschnitte blenden gestaffelt ein (#1085) - jede Karte nur beim ersten Erscheinen, nicht bei jedem
  // Neuladen (Fokus, Live-Änderung, Ziehen).
  const entrance = useListEntrance();
  const isGuest = isGuestUser(user);
  // Nur Ziele, die nicht ohnehin in der Tab-Leiste stehen. Jedes Thema an genau einem Ort (#1150): Nachrichten stehen
  // unter Community → Chats, Fast Laps im Events-Tab, die Vorteile im Mitgliederbereich (Tab Verein) - die Kacheln dafür
  // sind weg. Gäste sehen hier den Weg zum Konto (#918).
  const quickActions = useMemo<QuickActionItem[]>(() => (
    isGuest ? [{ icon: "log-in-outline", label: "Anmelden", onPress: () => { openSignIn(); } }] : []
  ), [isGuest]);

  const load = useCallback(async () => {
    setError("");
    try {
      const response = await api.get<MobileDashboardData>("/mobile/dashboard");
      const nextData = normalizeDashboard(response.data);
      nextData.me.matches = nextData.me.matches.filter((match: any) => OPEN_MATCH_STATUSES.has(String(match.status || "")));
      setData(nextData);
      setWeeklyRound((round) => round + 1);
      // Turniertag (#1169): Läuft ein eigenes Spiel oder ist es aufgerufen, pausiert die Saison-Deko überall.
      noteOwnMatches(nextData.me.matches, "dashboard");
      if (!isGuest) {
        // Neu angemeldet - etwa durchs Team (#1208): beim nächsten Öffnen die Frage nach Benachrichtigungen.
        void afterDashboard(user?.id, nextData.me);
        await refreshMe().catch(() => {});
        api.get<{ open: boolean; note?: string }>("/membership/invitation/me").then((r) => setInvitation(r.data?.open ? r.data : null)).catch(() => setInvitation(null));
      }
    } catch (err) {
      setError(errorMessage(err, "Dashboard konnte nicht geladen werden."));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [isGuest, refreshMe, user?.id]);

  const scrollRef = useRef<ScrollView>(null);
  // Tipp auf den aktiven Tab (#1144): ganz nach oben.
  useTabScrollToTop(scrollRef);
  const isFocused = useIsFocused();
  useFocusEffect(useCallback(() => {
    void load();
  }, [load]));
  useLiveRefresh(load, DASHBOARD_LIVE_RESOURCES, { enabled: isFocused, fallbackMs: 10000 });

  const timeline = useMemo(() => {
    const source = isGuest
      ? [
          ...data.public.tournaments.map(tournamentToTimeline),
          ...data.public.events.map(eventToTimeline),
        ]
      : [
          ...data.me.tournaments.map(tournamentToTimeline),
          ...data.me.events.map(eventToTimeline),
      ];
    // Ein Event mit seinen Turnieren ist eine Karte (#1182): aus drei Karten für die LAN wird eine.
    return nestUnderEvents(source.sort((a, b) => compareByNearestDate(a.date, b.date, a.status, b.status, a.phaseLabel, b.phaseLabel)));
  }, [data, isGuest]);
  // Jeder Termin steht nur einmal: entweder unter "Heute und Live" oder unter
  // "nächste Termine". Vorbei und Abgesagtes filtert schon der Server.
  const { live: liveItems, next: nextItems, moreCount } = useMemo(() => splitHomeTimeline(timeline), [timeline]);

  const openTournament = useCallback((id?: string | null) => {
    if (!id) return;
    navigation.navigate("TournamentDetail", { id });
  }, [navigation]);

  const openAction = useCallback((action: DashboardAction) => {
    if (action.target_type === "feedback" && action.target_id) {
      setFeedbackThanks("");
      setFeedbackTarget(action.target_id);
      return;
    }
    if (action.target_type === "tournament" && action.target_id) {
      openTournament(action.target_id);
      return;
    }
    if (action.target_type === "match" && action.target_id) {
      navigation.navigate("MatchDetail", { id: action.target_id });
      return;
    }
    if (action.target_type === "event" && action.target_id) {
      navigation.navigate("EventDetail", { id: action.target_id });
    }
  }, [navigation, openTournament]);

  const openTimelineItem = useCallback((item: TimelineItem) => {
    if (item.kind === "tournament") {
      openTournament(item.targetId);
      return;
    }
    navigation.navigate("EventDetail", { id: item.targetId || item.id });
  }, [navigation, openTournament]);

  if (loading) {
    return (
      <Screen padded={false}>
        <ScrollView contentContainerStyle={styles.content}>
          <TabHeader title="Home" testID="home-header">
            <Muted>Dein Vereins- und eSports-Hub wird vorbereitet.</Muted>
          </TabHeader>
          <SkeletonList count={4} />
        </ScrollView>
      </Screen>
    );
  }

  return (
    <Screen padded={false}>
      <ScrollView
        ref={scrollRef}
        {...seasonScrollProps("Dashboard")}
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={colors.cyan} />}
      >
        {/* Dieselbe Kopfzeile wie in jedem Tab (#1145): Titel, Lupe, Glocke - die Glocke schwebt nicht mehr über der Karte. */}
        <TabHeader title="Home" testID="home-header" />
        {invitation?.open ? (
          <Card style={styles.inviteCard} testID="dashboard-invitation">
            <Heading>Einladung zum Verein</Heading>
            <Body>Der Vorstand lädt dich ein, Mitglied zu werden – der Antrag ist für dich freigeschaltet.{invitation.note ? ` „${invitation.note}“` : ""}</Body>
            <Button compact label="Antrag ausfüllen" onPress={() => openLink(`${WEB_BASE_URL}/membership/apply`)} style={styles.inviteButton} testID="dashboard-invitation-apply" />
          </Card>
        ) : null}
        {/* Eine Zeile Begrüßung mit den Pills daneben; der Erklärsatz ist weg (#248). */}
        <Card style={styles.heroCard} perch="dashboard-hero" perchKind="hero">
          <View style={styles.heroTop}>
            <View style={styles.heroMark}>
              <Ionicons name={isGuest ? "shield-outline" : "shield-checkmark-outline"} color={colors.black} size={22} />
            </View>
            <View style={styles.flex}>
              <Muted style={styles.heroEyebrow}>{isGuest ? clubName : "Hallo"}</Muted>
              {/* Gast zuerst (#918): die App startet ohne Konto - kein „Live“-Modus mehr, sondern ein Willkommen. */}
              <HeroTitle text={isGuest ? "Willkommen" : displayName(user)} />
            </View>
            <View style={styles.heroBadges}>
              <Badge label={isGuest ? "Gast" : user?.is_club_member ? "Vereinsmitglied" : "Community"} tone={isGuest || !user?.is_club_member ? "cyan" : "gold"} />
              {!isGuest && user?.is_tournament_staff ? <Badge label="Staff" /> : null}
            </View>
            <SeasonWidgetSlot />
          </View>
          {isGuest ? <Body style={styles.heroBody}>Aktuelle Turniere, Events und News des Vereins.</Body> : null}
          {/* Weihnachten (#642): die Lichterkette hängt an der Unterkante der Karte - dem Kopf der App. */}
          <SeasonEdgeSlot />
        </Card>

        {/* Adventkalender (#641): der Weg zu den Türchen - nur solange der Kalender läuft; Zurück führt zu Home (#1144). */}
        <AdventHint onOpen={() => navigation.navigate("AdventCalendar")} />
        {/* Jahresrückblick (#1195): ab Mitte Dezember, nur mit Aktivität im Jahr. */}
        {!isGuest ? <YearReviewCard onOpen={() => navigation.navigate("YearReview")} /> : null}
        {/* Mein nächstes Spiel (#1643): das nächste Liga-Spiel und die offenen Aufgaben - der Weg zu „Meine Ligen“. */}
        {!isGuest ? (
          <MyNextMatchCard onOpen={() => navigation.navigate("MyLeagues")} onOpenMatch={(id) => navigation.navigate("MatchDetail", { id })} />
        ) : null}
        {/* Wochen-Aufgaben (#1669): drei Aufgaben der Woche für Extra-XP im Löwen-Rang. */}
        {!isGuest ? <WeeklyTasksCard reloadKey={weeklyRound} /> : null}

        {error ? <Muted style={styles.error}>{error}</Muted> : null}

        {/* Eine Null als Kennzahl sagt nichts: "Aktionen" nur, wenn es welche gibt (#248). */}
        <View style={styles.grid}>
          <Stat label={isGuest ? "Turniere" : "Meine Termine"} value={String(isGuest ? data.stats.public_tournaments : timeline.length)} />
          {isGuest ? <Stat label="Events" value={String(data.stats.public_events)} tone="gold" /> : null}
          {!isGuest && data.stats.open_actions > 0 ? <Stat label="Aktionen" value={String(data.stats.open_actions)} tone="gold" /> : null}
          <Stat label="News" value={String(data.stats.news)} />
        </View>

        {!isGuest && data.me.matches.length ? (
          <Section title="Meine aktiven Matches">
            {data.me.matches.slice(0, 6).map((match, index) => (
              <ListItemFadeIn key={match.id} entrance={entrance} id={`match-${match.id}`} index={index}>
                <MatchOverviewCard
                  match={match}
                  onPress={() => navigation.navigate("MatchDetail", { id: match.id })}
                />
              </ListItemFadeIn>
            ))}
          </Section>
        ) : null}

        {!isGuest && data.me.staff_matches.length ? (
          <Section
            title="Turnierleitung · Ergebnisse"
            // Turnierleitung am Handy (#1156): die ganze Liste eines Turniers - zuerst, was fehlt.
            actionLabel={leadTarget(data.me.staff_matches) ? "Alle offenen" : undefined}
            onAction={() => {
              const target = leadTarget(data.me.staff_matches);
              if (target) navigation.navigate("TournamentLead", { id: target });
            }}
          >
            {data.me.staff_matches.slice(0, 6).map((match, index) => (
              <ListItemFadeIn key={`staff-${match.id}`} entrance={entrance} id={`staff-${match.id}`} index={index}>
                <MatchOverviewCard
                  match={match}
                  staff
                  onPress={() => navigation.navigate("MatchDetail", { id: match.id })}
                />
              </ListItemFadeIn>
            ))}
          </Section>
        ) : null}

        <View style={styles.quickRow}>
          {quickActions.map((action) => (
            <QuickAction key={action.label} icon={action.icon} label={action.label} onPress={action.onPress} />
          ))}
        </View>

        {liveItems.length ? (
          <Section title="Heute und Live">
            {liveItems.map((item, index) => (
              <ListItemFadeIn key={`live-${item.kind}-${item.id}`} entrance={entrance} id={`live-${item.kind}-${item.id}`} index={index}>
                <TimelineCard item={item} perch={`home-live-${item.kind}-${item.id}`} onPress={() => openTimelineItem(item)} />
              </ListItemFadeIn>
            ))}
          </Section>
        ) : null}

        {data.streams.length ? (
          <Section title="Vereinsmitglieder live">
            {data.streams.slice(0, 3).map((stream, index) => (
              <ListItemFadeIn key={streamKey(stream)} entrance={entrance} id={`stream-${streamKey(stream)}`} index={index}>
                <StreamCard stream={stream} />
              </ListItemFadeIn>
            ))}
          </Section>
        ) : null}

        {feedbackThanks ? <Muted style={styles.feedbackThanks} testID="feedback-thanks">{feedbackThanks}</Muted> : null}
        {!isGuest && data.me.actions.length ? (
          <Section title="Offene Aktionen">
            {data.me.actions.map((action, index) => (
              <ListItemFadeIn key={action.id} entrance={entrance} id={`action-${action.id}`} index={index}>
                <Pressable onPress={() => openAction(action)} style={({ pressed }) => [pressed && styles.pressed]}>
                  <Card style={styles.actionCard}>
                    <View style={styles.actionIcon}>
                      <Ionicons name={iconForAction(action.type)} color={colors.cyan} size={18} />
                    </View>
                    <View style={styles.flex}>
                      <Body style={styles.rowTitle}>{action.label}</Body>
                      {action.detail ? <Muted>{action.detail}</Muted> : null}
                    </View>
                    {action.target_id ? <Ionicons name="chevron-forward" color={colors.muted} size={18} /> : null}
                  </Card>
                </Pressable>
              </ListItemFadeIn>
            ))}
          </Section>
        ) : null}

        <Section
          title={isGuest ? "Aktuell geplant" : "Meine nächsten Termine"}
          actionLabel={moreCount > 0 ? `Alle (${nextItems.length + liveItems.length + moreCount})` : "Alle Termine"}
          onAction={() => openTab("TournamentList")}
        >
          {nextItems.length ? (
            nextItems.map((item, index) => (
              <ListItemFadeIn key={`${item.kind}-${item.id}`} entrance={entrance} id={`next-${item.kind}-${item.id}`} index={index}>
                <TimelineCard item={item} perch={`home-${item.kind}-${item.id}`} onPress={() => openTimelineItem(item)} />
              </ListItemFadeIn>
            ))
          ) : liveItems.length ? (
            <Muted>Alles Weitere steht oben unter „Heute und Live“.</Muted>
          ) : (
            <EmptyState
              icon="calendar-outline"
              title={isGuest ? "Noch keine Termine" : "Keine anstehenden Termine"}
              detail={isGuest ? "Sobald Termine veröffentlicht sind, stehen sie hier." : "Sobald du dich für ein Turnier oder Event anmeldest, steht es hier. Vergangene Termine findest du in deinem Profil (Einstellungen → Profil) bei Referenzen."}
              action={isGuest ? null : { label: "Termine ansehen", onPress: () => openTab("TournamentList"), testID: "dashboard-empty-events" }}
            />
          )}
        </Section>

        {data.season ? (
          <Pressable
            onPress={() => navigation.navigate("SeasonPass")}
            style={({ pressed }) => [pressed && styles.pressed]}
            accessibilityRole="button"
            accessibilityLabel={`${data.season.name || "Jahreswertung"}: ${seasonLine(data.season)}`}
          >
            <Card style={styles.seasonRow}>
              <View style={styles.seasonIcon}>
                <Ionicons name="trophy-outline" color={colors.gold} size={20} />
              </View>
              <View style={styles.flex}>
                <Body style={styles.rowTitle}>{data.season.name || "Jahreswertung"}</Body>
                <Muted>{seasonLine(data.season)}</Muted>
              </View>
              <Ionicons name="chevron-forward" color={colors.muted} size={18} />
            </Card>
          </Pressable>
        ) : null}

        <Section title="News" actionLabel="Alle News" onAction={() => navigation.navigate("NewsList")}>
          {data.news.length ? (
            // Dasselbe Bild nie zweimal hintereinander (#1946, wie die Startseite im Web).
            withoutRepeatedBanners(data.news.slice(0, 3)).map((post, index) => (
              <ListItemFadeIn key={post.id} entrance={entrance} id={`news-${post.id}`} index={index}>
                <NewsCard
                  post={post}
                  onPress={() => navigation.navigate("NewsDetail", { id: post.slug || post.id })}
                />
              </ListItemFadeIn>
            ))
          ) : (
            <EmptyState icon="newspaper-outline" title="Keine News" detail="Aktuelle Website-News werden hier eingeblendet, sobald sie veröffentlicht sind." />
          )}
        </Section>

      </ScrollView>
      {feedbackTarget ? (
        <FeedbackSheet
          target={feedbackTarget}
          onClose={() => setFeedbackTarget(null)}
          onDone={(text) => { setFeedbackTarget(null); setFeedbackThanks(text); void load(); }}
        />
      ) : null}
    </Screen>
  );
}

function streamKey(stream: LiveStream) {
  return `${stream.user_id || stream.username}-${stream.twitch_login}`;
}

function StreamCard({ stream }: { stream: LiveStream }) {
  const name = stream.member_profile?.gamertag || stream.member_profile?.display_name || stream.display_name || stream.username || stream.twitch_login || "Stream";
  const url = stream.stream_url || (stream.twitch_login ? `https://www.twitch.tv/${stream.twitch_login}` : "");
  return (
    <Pressable onPress={() => url ? openLink(url) : undefined} style={({ pressed }) => [pressed && styles.pressed]}>
      <Card style={styles.streamCard} perch="dashboard-stream" perchKind="banner">
        <View style={styles.streamIcon}>
          <Ionicons name="radio-outline" color={colors.live} size={20} />
        </View>
        <View style={styles.flex}>
          <Muted style={styles.liveLabel}>LIVE</Muted>
          <Body style={styles.rowTitle}>{name}</Body>
          <Muted numberOfLines={2}>{stream.title || "Live auf Twitch"}</Muted>
          <Muted>{[stream.game_name, stream.viewer_count ? `${stream.viewer_count} Zuschauer` : ""].filter(Boolean).join(" · ")}</Muted>
        </View>
        <Ionicons name="open-outline" color={colors.muted} size={18} />
      </Card>
    </Pressable>
  );
}

function tournamentToTimeline(tournament: Tournament): TimelineItem {
  return {
    id: tournament.id,
    kind: "tournament",
    title: tournament.title,
    date: tournament.start_date,
    tileStart: tournament.start_date,
    tileEnd: tournament.end_date,
    status: tournament.status,
    phaseState: tournament.public_phase?.state,
    phaseLabel: tournament.public_phase?.label,
    detail: tournament.game?.display_name || tournament.game?.name || tournament.game_name || tournament.event?.name || tournament.format_label,
    // Spiel-Plakette (#1317): das Spiel als Kürzel auf seiner Farbe statt einer Kopie des Covers.
    bannerUrl: tournament.banner_url,
    game: tournament.game ? { ...tournament.game, display_name: gameLabel(tournament.game, tournament.game_name) } : null,
    targetId: tournament.slug || tournament.id,
    registrationStatus: tournament.my_registration?.status,
    eventId: tournament.event?.id || tournament.event_id || null,
  };
}

function eventToTimeline(event: ClubEvent): TimelineItem {
  // Mehrtägig (#884): die Zeile zeigt den nächsten Tag und „3 Tage · Fr – So“ vor dem Ort.
  const multi = event.schedule?.multi_day ? event.schedule : null;
  return {
    id: event.id,
    kind: "event",
    title: event.title || event.name || "Event",
    date: (multi?.next_at) || event.start_date || event.date,
    tileStart: event.start_date || event.date,
    tileEnd: event.end_date,
    tileMulti: Boolean(multi),
    status: event.status,
    phaseState: event.public_phase?.state,
    phaseLabel: event.public_phase?.label,
    detail: [multi?.label, placeParts(event.location, event.city).join(" · ") || formatEventType(event.event_type || event.type)].filter(Boolean).join(" · "),
    bannerUrl: event.banner_url,
    targetId: event.slug || event.id,
    registrationStatus: event.own_registration?.status,
  };
}

/** Das Turnier der offenen Spiele für die Ansicht „Turnierleitung“ - das erste in der Liste (dort fehlt am meisten). */
function leadTarget(matches: Match[]) {
  const first = matches.find((match) => match.tournament_slug || match.tournament_id);
  return first ? String(first.tournament_slug || first.tournament_id) : "";
}

function Section({ title, actionLabel, onAction, children }: { title: string; actionLabel?: string; onAction?: () => void; children: React.ReactNode }) {
  return (
    <View style={styles.section}>
      <View style={styles.sectionHead}>
        <Heading style={styles.sectionTitle} accessibilityRole="header">{title}</Heading>
        {actionLabel && onAction ? (
          <Pressable onPress={onAction} hitSlop={10} accessibilityRole="button" accessibilityLabel={actionLabel} style={styles.sectionActionTap}>
            <Muted style={styles.sectionAction} textBreakStrategy="simple">{upperDe(actionLabel)}</Muted>
          </Pressable>
        ) : null}
      </View>
      {children}
    </View>
  );
}

export { breaksInsideWord } from "../../components/FitTitle";

/**
 * Der Titel der Begrüßungskarte. Neben Pill und Saison-Widget (Adventkranz, Partyhüte …) bleibt nur eine schmale
 * Spalte; Android bricht ein zu langes Wort dann mitten im Wort um („Willkomm|en“, Geräteprobe vor 1.4.0). FitTitle
 * macht die Schrift dann kleiner, hier bis 55 %.
 */
export function HeroTitle({ text }: { text: string }) {
  return (
    <FitTitle text={text} minScale={0.55} testID="dashboard-hero-title" />
  );
}

function TimelineCard({ item, onPress, perch }: { item: TimelineItem; onPress: () => void; perch?: string }) {
  // Die eigene Anmeldung als Pill neben dem Datum statt als Text (#248) - in der Du-Form aus derselben Tabelle wie im Web
  // (#1306): „Du bist dabei“, „Warteliste“.
  const own = item.registrationStatus ? statusKind(item.registrationStatus, { own: true }) : null;
  return (
    <ContentCard
      kind={item.kind}
      title={item.title}
      image={item.bannerUrl}
      game={item.game}
      date={item.date}
      // Datums-Kachel (#1318): der ganze Termin links, daneben nur die Uhrzeit.
      tile={{ start: item.tileStart || item.date, end: item.tileEnd, multi: item.tileMulti }}
      phase={item.phaseState || item.phaseLabel ? { state: item.phaseState, label: item.phaseLabel } : null}
      status={item.status}
      secondaryLabel={own ? own.word : null}
      secondaryKind={own?.kind}
      detail={item.children?.length ? [item.detail, `${childSummary(item.children)}: ${item.children.map((child) => child.title).join(", ")}`].filter(Boolean).join(" · ") : item.detail}
      onPress={onPress}
      perch={perch}
    />
  );
}

function MatchOverviewCard({ match, onPress, staff = false }: { match: Match; onPress: () => void; staff?: boolean }) {
  const detail = [
    match.opponent_name || match.participant_names?.join(" · "),
    match.round_name || (match.round ? `Runde ${match.round}` : null),
    // Station im Klartext (#1220, #1139): „Station 3 · Switch 2“ - nie doppelt „Station“.
    stationText(match),
  ].filter(Boolean).join(" · ");
  // In Klärung (#1134): bei der Turnierleitung rot und ganz oben, beim Spieler „Wartet auf Entscheidung“.
  const disputed = Boolean(match.disputed || match.status === "disputed");
  const action = disputed
    ? (staff ? "Dispute prüfen" : "Wartet auf Entscheidung")
    : staff && match.can_submit_result
      ? "Ergebnis erfassen"
      : match.needs_result
        ? "Ergebnis öffnen"
        : "Match öffnen";

  return (
    <Pressable onPress={onPress} style={({ pressed }) => [pressed && styles.pressed]} testID={disputed ? `match-disputed-${match.id}` : undefined}>
      <Card style={[styles.matchCard, match.needs_result && styles.matchCardUrgent, disputed && styles.matchCardDisputed]}>
        <View style={styles.matchIcon}>
          <Ionicons
            name={disputed ? "alert-circle-outline" : match.needs_result ? "create-outline" : "game-controller-outline"}
            color={disputed ? colors.live : match.needs_result ? colors.gold : colors.cyan}
            size={20}
          />
        </View>
        <View style={styles.flex}>
          <View style={styles.rowTop}>
            <Body style={styles.rowTitle}>{match.tournament_title || "Turniermatch"}</Body>
            <Badge label={formatStatus(match.status)} tone={match.needs_result ? "gold" : "cyan"} />
          </View>
          {detail ? <Muted numberOfLines={2}>{detail}</Muted> : null}
          {/* Datum und Uhrzeit (#1139): „heute 18:00“, „Sa 23. Mai · 18:00“ - wie auf der Website. */}
          <Muted testID={`match-when-${match.id}`}>{formatWhen(match.scheduled_at, { fallback: "Termin noch offen" })}</Muted>
          <Muted style={match.needs_result ? styles.matchActionUrgent : styles.matchAction}>{action}</Muted>
        </View>
        <Ionicons name="chevron-forward" color={colors.muted} size={18} />
      </Card>
    </Pressable>
  );
}

// Angepinnt ist eine Eigenschaft, kein Ablauf: das Schild „Top“ ist ruhig mit Haken wie „Crossplay“ (#1306).
function NewsCard({ post, onPress }: { post: NewsPost; onPress: () => void }) {
  const detail = [formatNewsCategory(post.category), post.excerpt || post.summary].filter(Boolean).join(" · ");

  return (
    <ContentCard
      kind="news"
      title={post.title}
      image={post.banner_url}
      date={post.published_at || post.created_at}
      label={post.pinned ? "Top" : null}
      labelKind="joined"
      labelVariant="quiet"
      detail={detail}
      onPress={onPress}
      perch={`home-news-${post.id}`}
    />
  );
}

function Stat({ label, value, tone = "cyan" }: { label: string; value: string; tone?: "cyan" | "gold" }) {
  return (
    <Card style={styles.stat}>
      <Body style={[styles.statValue, tone === "gold" && styles.gold]}>{value}</Body>
      <Muted numberOfLines={2}>{label}</Muted>
    </Card>
  );
}

function QuickAction({ icon, label, onPress }: { icon: keyof typeof Ionicons.glyphMap; label: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={({ pressed }) => [styles.quickAction, pressed && styles.pressed]}>
      <Ionicons name={icon} color={colors.cyan} size={18} />
      <Muted style={styles.quickLabel} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.8}>{label}</Muted>
    </Pressable>
  );
}

function Badge({ label, tone = "cyan" }: { label: string; tone?: "cyan" | "gold" }) {
  return (
    <View style={[styles.badge, tone === "gold" && styles.badgeGold]}>
      <Muted style={[styles.badgeText, tone === "gold" && styles.badgeGoldText]}>{label}</Muted>
    </View>
  );
}

function iconForAction(type: string) {
  if (type === "feedback") return "star-outline";
  if (type.includes("checkin_onsite")) return "location-outline";
  if (type.includes("checkin")) return "checkbox-outline";
  if (type === "match_confirm") return "checkmark-done-outline";
  if (type === "match_report") return "create-outline";
  if (type.includes("match")) return "game-controller-outline";
  if (type.includes("pending")) return "time-outline";
  return "alert-circle-outline";
}

const styles = StyleSheet.create({
  feedbackThanks: {
    color: colors.success,
    fontWeight: "800",
  },
  content: {
    gap: 18,
    padding: 18,
    paddingBottom: 28,
  },
  header: {
    gap: 7,
  },
  inviteCard: {
    borderColor: colors.gold,
    borderWidth: 1,
    marginBottom: 12,
  },
  inviteButton: {
    alignSelf: "flex-start",
    marginTop: 10,
  },
  heroCard: {
    backgroundColor: colors.card,
    borderColor: "rgba(35, 170, 225, 0.32)",
    gap: 12,
    padding: 16,
  },
  heroTop: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
  },
  heroMark: {
    alignItems: "center",
    backgroundColor: colors.cyan,
    borderRadius: radius.lg,
    height: 46,
    justifyContent: "center",
    width: 46,
  },
  heroEyebrow: {
    color: colors.cyan,
    fontWeight: "900",
    textTransform: "uppercase",
  },
  heroBody: {
    color: "rgba(255,255,255,0.86)",
  },
  heroBadges: {
    alignItems: "flex-end",
    flexShrink: 0,
    gap: 6,
  },
  error: {
    color: colors.live,
  },
  grid: {
    flexDirection: "row",
    gap: 10,
  },
  quickRow: {
    // Drei gleich breite Pills in einer Zeile; "Verein" rutschte vorher in die zweite (#248).
    flexDirection: "row",
    flexWrap: "nowrap",
    gap: 8,
  },
  quickAction: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.05)",
    borderColor: colors.border,
    borderRadius: 999,
    borderWidth: 1,
    flex: 1,
    flexDirection: "row",
    gap: 6,
    justifyContent: "center",
    minHeight: 40,
    minWidth: 0,
    paddingHorizontal: 10,
    paddingVertical: 8,
  },
  quickLabel: {
    color: colors.white,
    flexShrink: 1,
    fontWeight: "900",
  },
  seasonRow: {
    alignItems: "center",
    borderColor: "rgba(255,215,0,0.28)",
    flexDirection: "row",
    gap: 12,
  },
  stat: {
    flex: 1,
    justifyContent: "center",
    minHeight: 86,
  },
  statValue: {
    color: colors.cyan,
    fontSize: 26,
    fontWeight: "900",
  },
  gold: {
    color: colors.gold,
  },
  section: {
    gap: 10,
  },
  // Große Schrift (#1296): der Titel bricht um, „Alle“ behält Abstand und seinen Platz rechts.
  sectionHead: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    justifyContent: "space-between",
  },
  sectionTitle: {
    flexShrink: 1,
  },
  sectionActionTap: {
    flexShrink: 0,
    justifyContent: "center",
    minHeight: 44,
  },
  sectionAction: {
    color: colors.cyan,
    fontWeight: "900",
  },
  matchCard: {
    alignItems: "center",
    borderColor: "rgba(35,170,225,0.26)",
    flexDirection: "row",
    gap: 12,
  },
  matchCardUrgent: {
    borderColor: "rgba(240,180,41,0.48)",
  },
  matchCardDisputed: {
    borderColor: "rgba(255,59,48,0.55)",
  },
  matchIcon: {
    alignItems: "center",
    backgroundColor: "rgba(35,170,225,0.1)",
    borderRadius: radius.lg,
    height: 42,
    justifyContent: "center",
    width: 42,
  },
  matchAction: {
    color: colors.cyan,
    fontSize: typeScale.label,
    fontWeight: "900",
    textTransform: "uppercase",
  },
  matchActionUrgent: {
    color: colors.gold,
    fontSize: typeScale.label,
    fontWeight: "900",
    textTransform: "uppercase",
  },
  actionCard: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
  },
  actionIcon: {
    alignItems: "center",
    backgroundColor: "rgba(35, 170, 225, 0.12)",
    borderColor: "rgba(35, 170, 225, 0.28)",
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 38,
    justifyContent: "center",
    width: 38,
  },
  flex: {
    flex: 1,
    gap: 3,
    minWidth: 0,
  },
  rowTop: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 8,
  },
  rowTitle: {
    flex: 1,
    fontWeight: "900",
  },
  badge: {
    backgroundColor: "rgba(35, 170, 225, 0.12)",
    borderColor: "rgba(35, 170, 225, 0.28)",
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 7,
    paddingVertical: 3,
  },
  badgeGold: {
    backgroundColor: "rgba(240, 180, 41, 0.12)",
    borderColor: "rgba(240, 180, 41, 0.32)",
  },
  badgeText: {
    color: colors.cyan,
    fontSize: typeScale.label,
    fontWeight: "900",
  },
  badgeGoldText: {
    color: colors.gold,
  },
  pressed: {
    opacity: 0.72,
  },
  seasonCard: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    borderColor: "rgba(240,180,41,0.3)",
  },
  seasonIcon: {
    alignItems: "center",
    backgroundColor: "rgba(240,180,41,0.12)",
    borderColor: "rgba(240,180,41,0.28)",
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 48,
    justifyContent: "center",
    width: 48,
  },
  seasonHint: {
    color: colors.gold,
    fontWeight: "900",
  },
  streamCard: {
    alignItems: "center",
    borderColor: "rgba(255,59,48,0.34)",
    flexDirection: "row",
    gap: 12,
  },
  streamIcon: {
    alignItems: "center",
    backgroundColor: "rgba(255,59,48,0.12)",
    borderColor: "rgba(255,59,48,0.32)",
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 44,
    justifyContent: "center",
    width: 44,
  },
  liveLabel: {
    color: colors.live,
    fontSize: typeScale.label,
    fontWeight: "900",
  },
});

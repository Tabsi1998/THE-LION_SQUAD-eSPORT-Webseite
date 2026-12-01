import { Ionicons } from "@expo/vector-icons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useMemo, useState } from "react";
import { Linking, Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { ErrorState, PartialLoadNotice, SkeletonList } from "../../components/ListState";
import { Glow, StaggerIn } from "../../components/motion";
import { Screen } from "../../components/Screen";
import { Body, Heading, Muted } from "../../components/Text";
import { YouCorners, YouFill } from "../../components/YouFrame";
import { api } from "../../lib/api";
import { InvalidIdError, idSegment } from "../../lib/apiIds";
import {
  areasById, areaWhere, dayLabel, dayTitles, durationText, eventRange, myDays, phoneHref, rangeText, standText,
  type DutyArea, type DutyRow, type DutyView,
} from "../../lib/dutyRoster";
import { useKeyedLoad } from "../../lib/useKeyedLoad";
import { isGuestUser } from "../../live";
import { openSignIn, openTab } from "../../navigation/rootNavigation";
import type { AppStackParamList } from "../../navigation/types";
import { colors, radius, roles } from "../../theme";

// „Mein Dienst“ am Event (#2635 Stufe 3, Web: EventDutyPage unter /events/<event>/dienst, kurz /dienst/<event>): nur für Eingeteilte
// eines veröffentlichten Dienstplans - allen anderen antwortet der Server 404, auch bei vereinsinternen Events. Oben die eigenen
// Dienste je Tag: Uhrzeit, Bereich, Ort, Aufgaben, Pause, Ansprechperson - das Telefon nur im eigenen Bereich (schickt der Server
// sonst nie). Darunter der ganze Plan: wer wann wo ist. Bei einer Absage deutlich oben, die Dienste bleiben lesbar und sind als
// entfallen markiert. Die eigenen Karten steigen beim ersten Öffnen gestaffelt auf, neu Veröffentlichtes leuchtet einmal.
// Änderungswünsche (Stufe 2) kommen später an die Karten (`DutyCard`, je Block mit Kennung).

type Props = NativeStackScreenProps<AppStackParamList, "EventDuty">;

const MISSING_TITLE = "Kein Dienst gefunden";
const MISSING_TEXT = "Für dich gibt es bei diesem Event keinen veröffentlichten Dienst. Bist du sicher eingeteilt, frag bei der Leitung nach.";

export function EventDutyScreen({ navigation, route }: Props) {
  const { user } = useAuth();
  const guest = !user || isGuestUser(user);
  const id = String(route.params?.id || "");
  // Die Kennung des Ladens enthält das Konto: Nach dem Anmelden (oder mit einem anderen Konto) lädt die Seite genau einmal neu.
  // Ein zweiter Abruf hätte `first_seen` schon verbraucht - der neue Dienst leuchtete nicht mehr (Review). Als Gast: kein Abruf.
  const loadKey = guest ? "" : `${String(user?.id || "")}|${id}`;
  const fetchDuty = useCallback(async (key: string) => {
    if (!key) throw new InvalidIdError(key);
    return (await api.get<DutyView>(`/events/${idSegment(id)}/dienst`)).data;
  }, [id]);
  const { data, loading, problem, stale, reload } = useKeyedLoad<DutyView>(loadKey, fetchDuty);
  const [refreshing, setRefreshing] = useState(false);
  const refresh = useCallback(async () => {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  }, [reload]);
  const [planDay, setPlanDay] = useState("");

  const areas = useMemo(() => areasById(data?.areas), [data]);
  const days = useMemo(() => myDays(data?.mine), [data]);
  const titles = useMemo(() => dayTitles(data?.event?.days), [data]);

  if (guest) {
    return (
      <Screen>
        <ErrorState title="Erst anmelden" detail="Melde dich an, dann siehst du hier deine Dienste beim Event."
          action={{ label: "Anmelden", onPress: () => openSignIn(), testID: "event-duty-sign-in" }} testID="event-duty-guest" />
      </Screen>
    );
  }
  if (!data && loading) {
    return (
      <Screen>
        <SkeletonList count={3} hasImage={false} />
      </Screen>
    );
  }
  if (!data) {
    return (
      <Screen>
        <ErrorState title={MISSING_TITLE} detail={MISSING_TEXT} problem={problem} onRetry={() => { void reload(); }}
          // Die Übersicht wechselt den Tab (openTab) - aus einer Benachrichtigung liegt „Mein Dienst“ oft über Home, wo kein
          // Events-Stapel darunter liegt (Review #2635).
          action={{ label: "Zu den Events", onPress: () => { openTab("TournamentList", { filter: "events" }); }, testID: "event-duty-to-events" }}
          testID="event-duty-missing" />
      </Screen>
    );
  }

  // Eine unvollständige Antwort (ohne `event`) lässt die Seite mit den Diensten stehen, statt abzustürzen (Review).
  const event: Partial<DutyView["event"]> = data.event || {};
  const eventName = event.name || "Event";
  const eventKey = String(event.slug || event.id || "");
  const cancelled = Boolean(event.cancelled);
  const range = eventRange(event.days);
  const plan = data.plan || [];
  const shownPlan = plan.find((row) => row.date === planDay) || plan[0] || null;
  const openEvent = event.url && eventKey ? () => navigation.navigate("EventDetail", { id: eventKey }) : null;

  return (
    <Screen padded={false}>
      <ScrollView contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { void refresh(); }} tintColor={colors.cyan} />}>
        {stale && problem ? <PartialLoadNotice problem={problem} onRetry={() => { void reload(); }} testID="event-duty-stale" /> : null}
        <View style={styles.header}>
          {/* „Mein Dienst“ steht in der Kopfzeile des Stapels - hier oben gleich das Event (Review: nicht doppelt). Die Event-Seite
              nur, wenn die Person sie sehen darf (der Server schickt dann `url`) - sonst nur der Name. */}
          {openEvent ? (
            <Pressable onPress={openEvent} accessibilityRole="link" accessibilityHint="Öffnet die Event-Seite" testID="event-duty-event">
              <Body style={[styles.eventName, styles.link]}>{eventName}</Body>
            </Pressable>
          ) : <Body style={styles.eventName} testID="event-duty-event">{eventName}</Body>}
          {range ? <Muted>{range}</Muted> : null}
          <Muted style={styles.stand} testID="event-duty-stand">{standText(data.published_at)}</Muted>
        </View>

        {/* Abgesagt: deutlich oben - die Dienste darunter bleiben lesbar, sind aber als entfallen markiert. */}
        {cancelled ? (
          <View style={styles.cancelled} accessibilityRole="alert" testID="event-duty-cancelled">
            <Ionicons name="close-circle-outline" size={18} color={roles.warn} />
            <View style={styles.flex}>
              <Body style={styles.strong}>Das Event ist abgesagt – deine Dienste entfallen.</Body>
              <Muted>Du musst nicht kommen. Darunter steht, wie der Plan war.</Muted>
            </View>
          </View>
        ) : null}

        <View style={styles.section}>
          <Heading accessibilityRole="header">Deine Dienste</Heading>
          {days.map((day, dayIndex) => (
            <View key={day.date} style={styles.day} testID={`event-duty-day-${day.date}`}>
              <Muted style={styles.dayLabel}>{dayLabel(day.date)}{titles[day.date] ? ` · ${titles[day.date]}` : ""}</Muted>
              <StaggerIn style={styles.cards}>
                {day.blocks.map((block, index) => (
                  <DutyCard key={block.id} block={block} area={block.area_id ? areas[block.area_id] : undefined} cancelled={cancelled}
                    glow={!cancelled && Boolean(data.first_seen) && dayIndex === 0 && index === 0} />
                ))}
              </StaggerIn>
            </View>
          ))}
        </View>

        {shownPlan ? (
          <View style={styles.section} testID="event-duty-plan">
            <Heading accessibilityRole="header">Ganzer Plan</Heading>
            <Muted>Wer wann wo ist – nur für die Eingeteilten sichtbar.</Muted>
            {plan.length > 1 ? (
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.planDays} testID="event-duty-plan-days">
                {plan.map((row) => {
                  const active = row.date === shownPlan.date;
                  return (
                    <Pressable key={row.date} onPress={() => setPlanDay(row.date)} accessibilityRole="button" accessibilityState={{ selected: active }}
                      style={[styles.chip, active && styles.chipActive]} testID={`event-duty-plan-day-${row.date}`}>
                      <Muted style={[styles.chipText, active && styles.chipTextActive]}>{dayLabel(row.date)}</Muted>
                    </Pressable>
                  );
                })}
              </ScrollView>
            ) : null}
            {shownPlan.areas.map((entry) => {
              const area = areas[entry.area_id] || { name: "Bereich", color: colors.muted };
              return (
                <Card key={entry.area_id} style={styles.planArea} testID={`event-duty-plan-area-${entry.area_id}`}>
                  <View style={[styles.areaHead, styles.planHead]}>
                    <View style={[styles.dot, { backgroundColor: area.color }]} />
                    <Body style={[styles.strong, styles.flex]} accessibilityRole="header">{area.name}</Body>
                  </View>
                  {entry.blocks.map((block) => {
                    const pause = block.kind === "break";
                    const label = `${pause ? `Pause · ${block.name}` : block.name}${block.me ? " (du)" : ""}`;
                    return (
                      <View key={block.id} style={styles.planRow} accessible accessibilityLabel={`${rangeText(block.start_at, block.end_at)}, ${label}`}
                        testID={`event-duty-plan-row-${block.id}`}>
                        {/* Die eigene Zeile mit Fläche und Winkeln (#1316) - „(du)“ sagt es auch ohne Farbe. */}
                        {block.me ? <YouFill /> : null}
                        <Muted style={[styles.planTime, !pause && styles.planTimeDuty]}>{rangeText(block.start_at, block.end_at)}</Muted>
                        <Body style={[styles.flex, block.me ? styles.planMe : pause ? styles.planPause : null]}>{label}</Body>
                        {block.me ? <YouCorners out={0} /> : null}
                      </View>
                    );
                  })}
                </Card>
              );
            })}
          </View>
        ) : null}
      </ScrollView>
    </Screen>
  );
}

/** Ein eigener Dienst (oder eine Pause ohne Dienst). Hier kommt in Stufe 2 „Änderung wünschen“ dazu. */
function DutyCard({ block, area, glow, cancelled }: { block: DutyRow; area?: DutyArea & { color: string }; glow: boolean; cancelled: boolean }) {
  const pauseOnly = block.kind === "break";
  const where = areaWhere(area);
  const tasks = (area?.tasks || []).filter(Boolean);
  const phone = area?.contact_phone || "";
  return (
    <Card style={[styles.card, cancelled && styles.cardCancelled]} testID={`event-duty-block-${block.id}`}>
      <Glow active={glow} radius={radius.lg} />
      <View style={styles.cardHead}>
        <Body style={[styles.range, cancelled && styles.struck]} testID={`event-duty-block-${block.id}-time`}>{rangeText(block.start_at, block.end_at)}</Body>
        <Muted style={cancelled ? styles.gone : undefined}>{cancelled ? "Entfällt" : durationText(block.minutes)}</Muted>
      </View>
      <View style={styles.areaHead}>
        {pauseOnly ? <Ionicons name="cafe-outline" size={16} color={colors.muted} /> : <View style={[styles.dot, { backgroundColor: area?.color || colors.muted }]} />}
        <Body style={[styles.areaName, styles.flex]}>{pauseOnly ? "Pause" : area?.name || "Bereich"}</Body>
      </View>
      {!pauseOnly ? (
        <View style={styles.details}>
          {area?.description ? <Body style={styles.soft}>{area.description}</Body> : null}
          {where ? (
            <View style={styles.line}>
              <Ionicons name="location-outline" size={16} color={colors.muted} />
              <Body style={[styles.soft, styles.flex]}>{where}</Body>
            </View>
          ) : null}
          {tasks.length ? (
            <View style={styles.tasks}>
              <View style={styles.line}>
                <Ionicons name="list-outline" size={16} color={colors.muted} />
                <Muted style={styles.label}>Aufgaben</Muted>
              </View>
              {tasks.map((task) => (
                <View key={task} style={styles.task}>
                  <View style={styles.bullet} />
                  <Body style={[styles.soft, styles.flex]}>{task}</Body>
                </View>
              ))}
            </View>
          ) : null}
          {area?.contact_name ? (
            <View style={styles.contact}>
              <View style={styles.line}>
                <Ionicons name="person-outline" size={16} color={colors.muted} />
                <Body style={[styles.soft, styles.flex]}>Ansprechperson: {area.contact_name}</Body>
              </View>
              {/* Das Telefon nur im eigenen Bereich - der Server schickt es sonst gar nicht. */}
              {phone ? (
                <Button compact variant="quiet" arrow={false} icon="call-outline" label={phone} accessibilityLabel={`${area.contact_name} anrufen: ${phone}`}
                  onPress={() => { void Linking.openURL(phoneHref(phone)).catch(() => undefined); }} testID="event-duty-phone" />
              ) : null}
            </View>
          ) : null}
          {block.breaks.map((pause) => (
            <View key={pause.id} style={styles.pause} testID={`event-duty-pause-${pause.id}`}>
              <Ionicons name="cafe-outline" size={14} color={colors.muted} />
              <Muted style={styles.pauseText}>Pause {rangeText(pause.start_at, pause.end_at)}</Muted>
            </View>
          ))}
        </View>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  content: { gap: 20, padding: 16, paddingBottom: 48 },
  header: { gap: 4 },
  eventName: { color: colors.white, fontSize: 17, fontWeight: "700" },
  link: { color: colors.cyan },
  stand: { fontSize: 12 },
  cancelled: {
    alignItems: "flex-start", backgroundColor: "rgba(255,159,67,0.1)", borderColor: "rgba(255,159,67,0.5)", borderRadius: radius.sm,
    borderWidth: 1, flexDirection: "row", gap: 10, padding: 12,
  },
  section: { gap: 10 },
  day: { gap: 8 },
  dayLabel: { fontSize: 12, fontWeight: "800", letterSpacing: 0.6 },
  cards: { gap: 10 },
  card: { gap: 8 },
  cardCancelled: { opacity: 0.75 },
  cardHead: { alignItems: "baseline", flexDirection: "row", flexWrap: "wrap", gap: 12, justifyContent: "space-between" },
  range: { color: colors.white, fontSize: 24, fontVariant: ["tabular-nums"], fontWeight: "800" },
  struck: { textDecorationLine: "line-through" },
  gone: { color: roles.warn, fontWeight: "700" },
  areaHead: { alignItems: "center", flexDirection: "row", gap: 8 },
  dot: { borderRadius: 6, height: 12, width: 12 },
  areaName: { color: colors.white, fontSize: 17, fontWeight: "700" },
  details: { gap: 10, marginTop: 4 },
  soft: { color: "rgba(255,255,255,0.8)" },
  line: { alignItems: "center", flexDirection: "row", gap: 8 },
  tasks: { gap: 4 },
  label: { fontSize: 12, fontWeight: "800", letterSpacing: 0.6 },
  task: { alignItems: "flex-start", flexDirection: "row", gap: 10, paddingLeft: 24 },
  bullet: { backgroundColor: "rgba(255,255,255,0.35)", height: 5, marginTop: 9, width: 5 },
  contact: { alignItems: "flex-start", gap: 8 },
  pause: {
    alignItems: "center", alignSelf: "flex-start", backgroundColor: "rgba(255,255,255,0.05)", borderColor: colors.border, borderRadius: radius.sm,
    borderWidth: 1, flexDirection: "row", gap: 6, paddingHorizontal: 10, paddingVertical: 4,
  },
  pauseText: { color: "rgba(255,255,255,0.8)", fontVariant: ["tabular-nums"] },
  planDays: { gap: 8, paddingVertical: 2 },
  chip: {
    backgroundColor: "rgba(255,255,255,0.05)", borderColor: colors.border, borderRadius: 999, borderWidth: 1, justifyContent: "center",
    // Tippfläche ab 48 Punkten (a11y-Prüfung).
    minHeight: 48, paddingHorizontal: 14,
  },
  chipActive: { backgroundColor: "rgba(35,170,225,0.16)", borderColor: "rgba(35,170,225,0.55)" },
  chipText: { fontWeight: "800" },
  chipTextActive: { color: colors.cyan },
  planArea: { overflow: "hidden", paddingHorizontal: 0, paddingVertical: 0 },
  planHead: { paddingHorizontal: 14, paddingVertical: 12 },
  planRow: { alignItems: "baseline", borderTopColor: "rgba(255,255,255,0.05)", borderTopWidth: 1, flexDirection: "row", gap: 12, paddingHorizontal: 14, paddingVertical: 10 },
  planTime: { fontVariant: ["tabular-nums"], width: 112 },
  planTimeDuty: { color: "rgba(255,255,255,0.8)" },
  planMe: { color: roles.brand, fontWeight: "700" },
  planPause: { color: "rgba(255,255,255,0.55)", fontSize: 13 },
  strong: { color: colors.white, fontWeight: "700" },
  flex: { flex: 1, flexShrink: 1 },
});

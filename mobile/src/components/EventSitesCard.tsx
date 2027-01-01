import { Ionicons } from "@expo/vector-icons";
import React, { useEffect } from "react";
import { StyleSheet, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withTiming } from "react-native-reanimated";
import { siteCancelText, siteChip, siteLabel, sitePollHint, siteTimeLine, siteWhere, type SiteChip } from "../lib/eventSites";
import type { EventLocation, EventSitePlan } from "../types";
import { colors, kindColors, micro, motion, radius, roles, numeric, typeScale } from "../theme";
import { Card } from "./Card";
import { PollItem, useEventPolls } from "./EventPollsCard";
import { Glow, StaggerIn, staggerInDelay, useReduceMotion } from "./motion";
import { StatusBadge } from "./StatusBadge";
import { Body, Heading, Muted } from "./Text";
import type { StatusKindName } from "../lib/statusKinds";

// Der Ablauf eines Events mit Standorten und Plänen (#2636) in der App - wie im Web (components/tls/EventSites.jsx): je
// Standort Zeit, Ort und der Plan, der gilt - oder „noch offen“ mit der Abstimmung gleich darunter. Ein abgesagter Standort
// bleibt stehen, durchgestrichen mit Grund, damit niemand ihn sucht. Die Zeit des Events oben (Fakten, Kalender) kommt vom
// Server und passt schon dazu.
// Bewegung: die Standorte steigen gestaffelt auf, die Linie des Ablaufs zeichnet sich dabei von oben nach unten nach, und
// ein festgelegter Plan leuchtet einmal kurz auf. Mit „Bewegung reduzieren“ steht alles sofort.

const EASE_OUT = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);
const EVENT_VIOLET = kindColors.event;

// Das Schild wie im Web (StatusChip, #1306): fällt aus ist abgesagt, festgelegt heißt „du bist dabei“, noch offen wartet.
const CHIP_KINDS: Record<SiteChip["kind"], StatusKindName> = { cancelled: "cancelled", decided: "joined", open: "waiting" };

type Props = {
  eventId: string;
  sites: EventLocation[] | null | undefined;
  polls: unknown;
  skipped?: string[] | null;
  signedIn: boolean;
  onSignIn: () => void;
  access?: string;
};

export function EventSitesCard({ eventId, sites: raw, polls: rawPolls, skipped, signedIn, onSignIn, access = "" }: Props) {
  const { polls, replace, refresh } = useEventPolls(rawPolls, eventId, access);
  const sites = (raw || []).filter(Boolean);
  if (!sites.length) return null;
  const byId = new Map(polls.map((poll) => [poll.id, poll]));
  const out = new Set(skipped || []);
  const now = new Date();
  return (
    <Card style={styles.card} testID="event-sites">
      <View style={styles.titleRow}>
        <Ionicons name="time-outline" size={18} color={EVENT_VIOLET} />
        <Heading>Ablauf</Heading>
      </View>
      <StaggerIn>
        {sites.map((site, index) => {
          const key = site.key || String(index);
          const id = `event-site-${key}`;
          const chip = siteChip(site);
          const poll = site.poll_id && !site.cancelled ? byId.get(site.poll_id) : undefined;
          const plans = site.cancelled ? [] : site.plans || [];
          const time = siteTimeLine(site, { now });
          const where = siteWhere(site);
          const last = index === sites.length - 1;
          return (
            <View key={key} style={styles.site} testID={id} accessibilityLabel={site.cancelled ? `${siteLabel(site, index)}, fällt aus` : undefined}>
              <View style={styles.rail}>
                <View style={[styles.dot, site.cancelled ? styles.dotCancelled : site.has_plans && !site.decided ? styles.dotOpen : null]} />
                {last ? null : <RailLine index={index} />}
              </View>
              <View style={[styles.body, last ? null : styles.bodySpaced]}>
                {/* Das Schild steht unter dem Ort, nicht daneben: „Plan B gilt (abgestimmt)“ ließe Zeit und Name am Handy
                    sonst in drei Zeilen umbrechen. */}
                <View style={styles.flex}>
                  {time ? <Muted style={[styles.time, site.cancelled && styles.timeCancelled]} testID={`${id}-time`}>{time}</Muted> : null}
                  <Body style={[styles.name, site.cancelled && styles.nameCancelled]}>{siteLabel(site, index)}</Body>
                  {where ? (
                    <View style={styles.whereRow}>
                      <Ionicons name="location-outline" size={14} color={site.cancelled ? roles.quiet : EVENT_VIOLET} style={styles.whereIcon} />
                      <Muted style={[styles.flex, site.cancelled && styles.struck]}>{where}</Muted>
                    </View>
                  ) : null}
                </View>
                {chip ? (
                  <View style={styles.chip} testID={`${id}-state`}>
                    <StatusBadge label={chip.label} kind={CHIP_KINDS[chip.kind]} />
                  </View>
                ) : null}
                {site.cancelled ? <Body style={styles.reason} testID={`${id}-reason`}>{siteCancelText(site)}</Body> : null}
                {!site.cancelled && site.key && out.has(site.key) ? (
                  <Muted style={styles.quiet} testID={`${id}-skipped`}>Laut deiner Anmeldung kommst du nicht zu diesem Standort.</Muted>
                ) : null}
                {site.note && !site.cancelled ? <Muted>{site.note}</Muted> : null}
                {plans.length ? (
                  <View style={styles.plans} accessibilityLabel={`Pläne für ${siteLabel(site, index)}`}>
                    {plans.map((plan) => <PlanBox key={plan.key} plan={plan} decided={Boolean(site.decided)} now={now} testID={`${id}-plan-${plan.key}`} />)}
                  </View>
                ) : null}
                {poll ? (
                  <View style={styles.pollWrap}>
                    {sitePollHint(site, index, poll) ? <Muted style={styles.pollHint} testID={`${id}-poll-hint`}>{sitePollHint(site, index, poll)}</Muted> : null}
                    <PollItem compact poll={poll} eventId={eventId} now={now} signedIn={signedIn} onSignIn={onSignIn} onSaved={replace} onClosed={refresh} access={access} />
                  </View>
                ) : null}
              </View>
            </View>
          );
        })}
      </StaggerIn>
    </Card>
  );
}

/** Ein Plan: Buchstabe, Ort, eigene Uhrzeit - abgesagt durchgestrichen mit Grund, der geltende hervorgehoben. */
function PlanBox({ plan, decided, now, testID }: { plan: EventSitePlan; decided: boolean; now: Date; testID: string }) {
  const own = plan.own_time && plan.start_date ? siteTimeLine(plan, { now }) : "";
  const current = Boolean(plan.current) && !plan.cancelled;
  const name = plan.name || plan.address_line || plan.label;
  // Vorgelesen als ein Satz: „Plan B, Rodelbahn Talstation, gilt“ bzw. „Plan C, Halle, abgesagt: zu wenig Schnee“.
  const spoken = [
    plan.label, name !== plan.label ? name : "",
    plan.cancelled ? `abgesagt${plan.cancel_reason ? `: ${plan.cancel_reason}` : ""}` : current && decided ? "gilt" : "",
    own, !plan.cancelled ? plan.note || "" : "",
  ].filter(Boolean).join(", ");
  return (
    <View style={[styles.plan, plan.cancelled ? styles.planCancelled : current ? styles.planCurrent : null]} testID={testID}
      accessible accessibilityLabel={spoken}>
      {/* Der festgelegte Plan leuchtet beim Öffnen einmal auf - er ist die Antwort auf „Wo geht's hin?“. */}
      {current && decided ? <Glow active tone="brand" radius={radius.lg} delay={motion.slow} /> : null}
      <View style={styles.planHead}>
        <View style={styles.planLabelRow}>
          <Ionicons name="trail-sign-outline" size={13} color={plan.cancelled ? roles.quiet : EVENT_VIOLET} />
          <Muted style={[styles.planLabel, plan.cancelled && styles.planLabelCancelled]}>{plan.label}</Muted>
        </View>
        {plan.cancelled ? <Muted testID={`${testID}-cancelled`}>abgesagt</Muted> : current && decided ? <Muted style={styles.ok} testID={`${testID}-current`}>gilt</Muted> : null}
      </View>
      <Body style={[styles.planName, plan.cancelled && styles.planNameCancelled]}>{name}</Body>
      {own ? <Muted testID={`${testID}-time`}>{own}</Muted> : null}
      {plan.cancelled && plan.cancel_reason ? <Muted testID={`${testID}-reason`}>{plan.cancel_reason}</Muted> : null}
      {!plan.cancelled && plan.note ? <Muted>{plan.note}</Muted> : null}
    </View>
  );
}

/** Die Linie zum nächsten Standort: zeichnet sich mit dem Aufsteigen des Standorts von oben nach unten nach. */
function RailLine({ index }: { index: number }) {
  const reduce = useReduceMotion();
  const delay = staggerInDelay(index);
  const drawn = useSharedValue(reduce || delay === null ? 1 : 0);
  useEffect(() => {
    if (reduce || delay === null) {
      drawn.set(1);
      return;
    }
    drawn.set(withDelay(delay + micro.stagger, withTiming(1, { duration: motion.slow, easing: EASE_OUT })));
    // Nur beim ersten Zeichnen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const animated = useAnimatedStyle(() => ({ transform: [{ scaleY: drawn.get() }] }));
  return <Animated.View style={[styles.line, animated]} testID="event-site-line" />;
}

const styles = StyleSheet.create({
  card: { gap: 12, marginHorizontal: 18 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
  site: { flexDirection: "row", gap: 12 },
  rail: { alignItems: "center", width: 12 },
  dot: { backgroundColor: EVENT_VIOLET, borderColor: EVENT_VIOLET, borderRadius: 6, borderWidth: 2, height: 12, marginTop: 4, width: 12 },
  dotOpen: { backgroundColor: colors.black },
  dotCancelled: { backgroundColor: colors.black, borderColor: roles.quiet },
  line: { backgroundColor: "rgba(159,122,234,0.35)", bottom: 0, position: "absolute", top: 20, transformOrigin: "top", width: 2 },
  body: { flex: 1, gap: 8, minWidth: 0 },
  bodySpaced: { paddingBottom: 18 },
  chip: { alignSelf: "flex-start" },
  flex: { flex: 1, gap: 2, minWidth: 0 },
  time: { ...numeric, color: EVENT_VIOLET, fontSize: 12, fontWeight: "800", letterSpacing: 0.5 },
  timeCancelled: { color: roles.quiet, textDecorationLine: "line-through" },
  name: { fontSize: 17, fontWeight: "900" },
  nameCancelled: { color: "rgba(255,255,255,0.55)", textDecorationLine: "line-through" },
  whereRow: { alignItems: "flex-start", flexDirection: "row", gap: 6 },
  whereIcon: { marginTop: 2 },
  struck: { textDecorationLine: "line-through" },
  reason: { color: "rgba(255,255,255,0.75)" },
  quiet: { color: roles.quiet },
  plans: { gap: 8 },
  plan: { borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 2, paddingHorizontal: 12, paddingVertical: 8 },
  planCurrent: { backgroundColor: "rgba(159,122,234,0.07)", borderColor: "rgba(159,122,234,0.5)" },
  planCancelled: { borderColor: "rgba(255,255,255,0.05)" },
  planHead: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  planLabelRow: { alignItems: "center", flexDirection: "row", gap: 5 },
  planLabel: { color: EVENT_VIOLET, fontSize: typeScale.label, fontWeight: "900", letterSpacing: 1 },
  planLabelCancelled: { color: roles.quiet, textDecorationLine: "line-through" },
  planName: { fontWeight: "800" },
  planNameCancelled: { color: "rgba(255,255,255,0.45)", textDecorationLine: "line-through" },
  ok: { color: colors.success, fontWeight: "800" },
  pollWrap: { gap: 8 },
  pollHint: { color: roles.quiet },
});

import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useRef, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withTiming } from "react-native-reanimated";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import type { AchievementGroup, AchievementTier } from "../../lib/achievements";
import { formatWhen } from "../../lib/format";
import { colors, radius, typeScale } from "../../theme";
import { Badge } from "../Badge";
import { medalTextColor, stageLabel } from "../badgeArt";
import { MedalMotionFrame, useMedalTap } from "../MedalTap";
import { useMedalReducedMotion } from "../medalMotion";
import { formatPercent } from "../showcase/model";
import { sceneProps } from "../scenes";
import { tapAward } from "../tap";
import type { TierPins, TierShare } from "../../components/AchievementGroupCard";
import { fullDay, measurable, missing, number, pathHistory, pathState, showsAllDone, stepStart, tierMaterial, tierTone } from "./model";

// Erfolge neu, Stufe 4 (#2742): der Pfad statt der Stufenliste - wie in der App-Fassung der abgenommenen Demo und wie
// TierPath im Web (#2739): oben „Nächste Stufe … noch X“ mit Balken, darunter die Medaillen auf einer Linie, die sich in
// den Materialfarben füllt, je Stufe Material, Schwelle und Datum bzw. „offen“. Antippen wählt eine Stufe (Detail darunter
// mit Anheften und Teilen) und lässt eine erreichte Medaille ihre Animation spielen. Darunter der Verlauf, das Neueste
// oben. Die Linie zeichnet sich beim Aufklappen nach (nur Skalieren, UI-Thread) - bei „Bewegung reduzieren“ steht sie gleich.
// Bewegt sich nur die gewählte erreichte Medaille - sieben laufende Medaillen nebeneinander wären am Handy zu teuer.

const NODE_W = 88;
const MEDAL = 64;
// Die Linie liegt mittig hinter den Medaillen (4 px Abstand oben, 4 px dick).
const LINE_Y = 4 + MEDAL / 2 - 2;
const EASE_OUT = Easing.bezier(0.23, 1, 0.32, 1);

function tierText(tier: AchievementTier, group: AchievementGroup) {
  return stageLabel({ ...tier, negative: group.is_negative });
}

function NextStep({ group, tiers, state }: { group: AchievementGroup; tiers: AchievementTier[]; state: ReturnType<typeof pathState> }) {
  const { next, last, frac } = state;
  if (!next) {
    if (!showsAllDone(group, tiers)) return null;
    const top = tiers[tiers.length - 1];
    return (
      <Text style={styles.done} testID={`achievement-path-done-${group.code}`}>
        Alle {tiers.length} Stufen geschafft – <Text style={{ color: medalTextColor(tierMaterial(top, group)), fontWeight: "900" }}>{tierText(top, group)}</Text>.
      </Text>
    );
  }
  const from = stepStart(last >= 0 ? tiers[last] : null, next);
  return (
    <View style={styles.next} testID={`achievement-next-${group.code}`}>
      <Text style={styles.nextLine}>
        Nächste Stufe: <Text style={{ color: medalTextColor(tierMaterial(next, group)), fontWeight: "900" }}>{tierText(next, group)}</Text> · {next.name}
        {measurable(next) ? <> · noch <Text style={styles.strong}>{number(missing(next))}</Text></> : null}
        {next.manual_only ? " · wird manuell vergeben" : null}
        {!next.manual_only && next.condition_status === "planned" ? " · Automatisierung geplant" : null}
      </Text>
      <Text style={styles.nextMeta}>
        {measurable(next) ? `${number(next.current)} / ${number(next.target)} · ` : ""}+{Number(next.points || 0)} Pkt.
      </Text>
      {measurable(next) ? (
        <View
          style={styles.meter}
          accessibilityRole="progressbar"
          accessibilityLabel={`Fortschritt zu ${next.name}`}
          accessibilityValue={{ min: from, max: Number(next.target), now: Number(next.current || 0) }}
          testID={`achievement-next-meter-${group.code}`}
        >
          <View style={[styles.meterFill, { width: `${Math.round(frac * 100)}%` }]} />
        </View>
      ) : null}
    </View>
  );
}

function PathNode({ tier, group, index, selected, percent, onSelect }: { tier: AchievementTier; group: AchievementGroup; index: number; selected: boolean; percent: number; onSelect: (index: number) => void }) {
  const tap = useMedalTap(tier.earned ? tapAward(tier, group) : null);
  const label = tierText(tier, group);
  const when = tier.earned ? (tier.earned_at ? formatWhen(tier.earned_at, { time: false }) : "erreicht") : "offen";
  return (
    <Pressable
      onPress={() => {
        onSelect(index);
        if (tier.earned) tap.play();
      }}
      style={[styles.node, selected && styles.nodeSelected]}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      accessibilityLabel={`${label}, ${tier.name}${measurable(tier) ? `, ab ${number(tier.target)}` : ""}${tier.earned ? (tier.earned_at ? `, erreicht ${fullDay(tier.earned_at)}` : ", erreicht, Datum unbekannt") : ", offen"}`}
      testID={`achievement-tier-${tier.code}`}
    >
      <MedalMotionFrame tap={tap}>
        <Badge
          material={tier.material}
          level={tier.level}
          art={tier.art || group.art}
          icon={tier.icon || group.icon}
          earned={Boolean(tier.earned)}
          percent={percent}
          size={MEDAL}
          animate={Boolean(tier.earned) && selected}
          {...sceneProps({ ...tier, scene_id: group.scene_id || tier.scene_id, is_negative: group.is_negative })}
          testID={`badge-${tier.code}`}
        />
      </MedalMotionFrame>
      <Text style={[styles.nodeLabel, { color: medalTextColor(tierMaterial(tier, group), { earned: Boolean(tier.earned) }) }]} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.7}>{label}</Text>
      {measurable(tier) ? <Text style={styles.nodeAt}>{number(tier.target)}</Text> : null}
      <Text style={[styles.nodeDate, !tier.earned && styles.nodeOpen]} numberOfLines={1}>{when}</Text>
    </Pressable>
  );
}

function TierActions({ tier, group, pins, share }: { tier: AchievementTier; group: AchievementGroup; pins: TierPins | null; share: TierShare | null }) {
  const pinned = Boolean(pins && pins.codes.includes(tier.code));
  const pinFull = Boolean(pins && !pinned && pins.codes.length >= pins.max);
  const canPin = Boolean(pins && tier.earned && !group.is_negative);
  const shareId = share && tier.earned && !tier.member_only && !group.is_negative ? share.ids[tier.code] : undefined;
  if (!canPin && !shareId) return null;
  return (
    <View style={styles.actions}>
      {canPin ? (
        <Pressable
          onPress={() => pins?.onToggle(tier.code)}
          disabled={pinFull}
          hitSlop={6}
          style={[styles.action, pinned && styles.actionOn, pinFull && styles.actionOff]}
          accessibilityRole="button"
          accessibilityState={{ selected: pinned, disabled: pinFull }}
          accessibilityLabel={pinned ? `${tier.name} lösen` : pinFull ? `Höchstens ${pins?.max} angeheftet` : `${tier.name} anheften`}
          testID={`achievement-pin-${tier.code}`}
        >
          <Ionicons name={pinned ? "pin" : "pin-outline"} size={12} color={pinned ? colors.gold : colors.muted} />
          <Text style={[styles.actionText, pinned && { color: colors.gold }]}>{pinned ? "Angeheftet" : "Anheften"}</Text>
        </Pressable>
      ) : null}
      {shareId ? (
        <Pressable onPress={() => share?.onShare(shareId, tier)} hitSlop={6} style={styles.action} accessibilityRole="button" accessibilityLabel={`${tier.name} teilen`} testID={`achievement-share-${tier.code}`}>
          <Ionicons name="share-social-outline" size={12} color={colors.muted} />
          <Text style={styles.actionText}>Teilen</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

function TierDetail({ tier, group, rarityPercent, pins, share }: { tier: AchievementTier; group: AchievementGroup; rarityPercent?: number; pins: TierPins | null; share: TierShare | null }) {
  const accent = tier.earned ? tierTone(tier, group) : "rgba(255,255,255,0.2)";
  return (
    <View style={[styles.detail, { borderLeftColor: accent }]} testID={`achievement-detail-${tier.code}`} accessibilityLiveRegion="polite">
      <View style={styles.detailHead}>
        <Text style={[styles.detailLabel, { color: medalTextColor(tierMaterial(tier, group), { earned: Boolean(tier.earned) }) }]}>{tierText(tier, group)}</Text>
        <Text style={styles.detailName}>{tier.name}</Text>
        {tier.member_only ? <Text style={styles.chip}>Verein</Text> : null}
        {tier.condition_status === "planned" && !tier.earned ? <Text style={[styles.chip, styles.chipQuiet]}>geplant</Text> : null}
      </View>
      {tier.description || (!tier.earned && measurable(tier)) ? (
        <Text style={styles.detailText}>
          {tier.description}
          {!tier.earned && measurable(tier) ? ` Noch ${number(missing(tier))}.` : ""}
        </Text>
      ) : null}
      {!tier.earned && tier.manual_only ? <Text style={styles.quiet}>Wird manuell vergeben</Text> : null}
      {!tier.earned && !tier.manual_only && tier.condition_status === "planned" ? <Text style={styles.quiet}>Automatisierung geplant</Text> : null}
      {!tier.earned && tier.how_to ? <Text style={styles.detailText}>So schaffst du es: {tier.how_to}</Text> : null}
      <View style={styles.detailSide}>
        <Text style={styles.points}>+{Number(tier.points || 0)} Pkt.</Text>
        <Text style={styles.quiet} testID={`achievement-date-${tier.code}`}>{tier.earned ? (tier.earned_at ? fullDay(tier.earned_at) : "Erreicht") : "Noch offen"}</Text>
        {rarityPercent !== undefined && rarityPercent !== null ? <Text style={styles.quiet} testID={`achievement-tier-rarity-${tier.code}`}>{formatPercent(rarityPercent)} haben das</Text> : null}
      </View>
      <TierActions tier={tier} group={group} pins={pins} share={share} />
    </View>
  );
}

/** Die Linie, die sich in den Farben der Stufen füllt - beim Aufklappen zeichnet sie sich nach (scaleX, UI-Thread). */
function PathLine({ tiers, group, fill }: { tiers: AchievementTier[]; group: AchievementGroup; fill: number }) {
  const reduced = useMedalReducedMotion();
  const width = NODE_W * (tiers.length - 1);
  const drawn = useSharedValue(reduced ? fill : 0);
  useEffect(() => {
    drawn.set(reduced ? fill : withTiming(fill, { duration: 600, easing: EASE_OUT }));
  }, [drawn, fill, reduced]);
  const style = useAnimatedStyle(() => ({ transform: [{ scaleX: Math.max(0.0001, drawn.get()) }] }));
  const id = `path-${group.code.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  return (
    <View pointerEvents="none" style={[styles.line, { width, left: NODE_W / 2, top: LINE_Y }]}>
      <View style={styles.lineTrack} />
      <Animated.View style={[styles.lineFill, { width, transformOrigin: "left" }, style]} testID={`achievement-path-fill-${group.code}`}>
        <Svg width={width} height={4}>
          <Defs>
            <LinearGradient id={id} x1="0" y1="0" x2="1" y2="0">
              {tiers.map((tier, i) => <Stop key={tier.code} offset={tiers.length > 1 ? i / (tiers.length - 1) : 0} stopColor={tierTone(tier, group)} />)}
            </LinearGradient>
          </Defs>
          <Rect x={0} y={0} width={width} height={4} rx={2} fill={`url(#${id})`} />
        </Svg>
      </Animated.View>
    </View>
  );
}

export function TierPath({ group, tiers, earnedOnly = false, pins = null, share = null, rarity = null }: { group: AchievementGroup; tiers: AchievementTier[]; earnedOnly?: boolean; pins?: TierPins | null; share?: TierShare | null; rarity?: Record<string, number> | null }) {
  const state = pathState(tiers);
  const [selected, setSelected] = useState(state.selected);
  const scroller = useRef<ScrollView>(null);
  const index = Math.min(selected, tiers.length - 1);
  const current = tiers[index];
  const history = pathHistory(tiers);
  return (
    <View style={styles.path} testID={`achievement-path-${group.code}`}>
      {!earnedOnly ? <NextStep group={group} tiers={tiers} state={state} /> : null}
      <ScrollView
        ref={scroller}
        horizontal
        showsHorizontalScrollIndicator={false}
        testID={`achievement-path-scroll-${group.code}`}
        // Die gewählte Stufe rückt beim Aufklappen in die Mitte.
        onLayout={(event) => {
          const box = event.nativeEvent.layout.width;
          const x = Math.max(0, state.selected * NODE_W - (box - NODE_W) / 2);
          scroller.current?.scrollTo?.({ x, animated: false });
        }}
      >
        <View style={[styles.track, { width: NODE_W * tiers.length }]}>
          {tiers.length > 1 ? <PathLine tiers={tiers} group={group} fill={state.fill} /> : null}
          {tiers.map((tier, i) => (
            <PathNode
              key={tier.code}
              tier={tier}
              group={group}
              index={i}
              selected={index === i}
              percent={i === state.nextIndex && measurable(tier) ? Math.max(1, Math.round(state.frac * 100)) : 0}
              onSelect={setSelected}
            />
          ))}
        </View>
      </ScrollView>
      {current ? <TierDetail key={current.code} tier={current} group={group} rarityPercent={rarity ? rarity[current.code] : undefined} pins={pins} share={share} /> : null}
      {history.length ? (
        <View style={styles.history} testID={`achievement-history-${group.code}`}>
          <Text style={styles.historyHead}>Verlauf</Text>
          {history.map((tier) => (
            <View key={tier.code} style={styles.historyRow} testID={`achievement-history-${tier.code}`}>
              <View style={[styles.dot, { backgroundColor: tierTone(tier, group) }]} />
              <Text style={[styles.historyLabel, { color: medalTextColor(tierMaterial(tier, group)) }]}>{tierText(tier, group)}</Text>
              <Text style={styles.historyDay}>{tier.earned_at ? fullDay(tier.earned_at) : "Datum unbekannt"}</Text>
              <Text style={styles.historyPoints}>+{Number(tier.points || 0)}</Text>
            </View>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  path: { gap: 10 },
  done: { color: "rgba(255,255,255,0.7)", fontSize: 13 },
  next: { gap: 6 },
  nextLine: { color: "rgba(255,255,255,0.8)", fontSize: 13, lineHeight: 18 },
  nextMeta: { color: colors.muted, fontSize: typeScale.label, fontWeight: "700", fontVariant: ["tabular-nums"] },
  strong: { color: colors.white, fontWeight: "900" },
  meter: { height: 6, borderRadius: 3, backgroundColor: "rgba(255,255,255,0.08)", overflow: "hidden" },
  meterFill: { height: 6, borderRadius: 3, backgroundColor: colors.cyan },
  track: { flexDirection: "row", paddingTop: 4, paddingBottom: 2 },
  line: { position: "absolute", height: 4 },
  lineTrack: { position: "absolute", left: 0, right: 0, top: 0, height: 4, borderRadius: 2, backgroundColor: "rgba(255,255,255,0.08)" },
  lineFill: { position: "absolute", left: 0, top: 0, height: 4 },
  node: { width: NODE_W, alignItems: "center", gap: 2, paddingBottom: 4, borderRadius: radius.sm },
  nodeSelected: { backgroundColor: "rgba(255,255,255,0.04)" },
  nodeLabel: { fontSize: typeScale.label, fontWeight: "900", textTransform: "uppercase", letterSpacing: 0.8, marginTop: 4, maxWidth: NODE_W - 6 },
  nodeAt: { color: colors.white, fontSize: 12, fontWeight: "800", fontVariant: ["tabular-nums"] },
  nodeDate: { color: "rgba(255,255,255,0.6)", fontSize: typeScale.label, fontVariant: ["tabular-nums"] },
  nodeOpen: { color: "rgba(255,255,255,0.35)" },
  detail: { borderWidth: 1, borderColor: "rgba(255,255,255,0.08)", borderLeftWidth: 3, borderRadius: radius.md, padding: 10, gap: 4, backgroundColor: "rgba(255,255,255,0.02)" },
  detailHead: { flexDirection: "row", flexWrap: "wrap", alignItems: "baseline", columnGap: 8, rowGap: 2 },
  detailLabel: { fontSize: typeScale.label, fontWeight: "900", textTransform: "uppercase", letterSpacing: 0.8 },
  detailName: { color: colors.white, fontSize: 15, fontWeight: "800", flexShrink: 1 },
  detailText: { color: "rgba(255,255,255,0.65)", fontSize: 12, lineHeight: 17 },
  detailSide: { flexDirection: "row", flexWrap: "wrap", columnGap: 10, rowGap: 2, marginTop: 2 },
  chip: { color: colors.gold, fontSize: typeScale.label, fontWeight: "900", textTransform: "uppercase", letterSpacing: 0.8, borderWidth: 1, borderColor: "rgba(255,215,0,0.35)", borderRadius: radius.sm, paddingHorizontal: 5, paddingVertical: 1 },
  chipQuiet: { color: colors.muted, borderColor: "rgba(255,255,255,0.1)" },
  points: { color: colors.white, fontSize: 12, fontWeight: "900", fontVariant: ["tabular-nums"] },
  quiet: { color: colors.muted, fontSize: typeScale.label, fontVariant: ["tabular-nums"] },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 4 },
  action: { flexDirection: "row", alignItems: "center", gap: 4, borderWidth: 1, borderColor: "rgba(255,255,255,0.15)", borderRadius: radius.sm, paddingHorizontal: 8, paddingVertical: 5, minHeight: 32 },
  actionOn: { borderColor: "rgba(255,215,0,0.6)", backgroundColor: "rgba(255,215,0,0.1)" },
  actionOff: { opacity: 0.35 },
  actionText: { color: colors.muted, fontSize: typeScale.label, fontWeight: "900", textTransform: "uppercase", letterSpacing: 0.8 },
  history: { gap: 4 },
  historyHead: { color: colors.muted, fontSize: typeScale.label, fontWeight: "900", textTransform: "uppercase", letterSpacing: 1.2 },
  historyRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  dot: { width: 8, height: 8, borderRadius: 4 },
  historyLabel: { fontSize: typeScale.label, fontWeight: "900", textTransform: "uppercase", letterSpacing: 0.8, minWidth: 54 },
  historyDay: { color: "rgba(255,255,255,0.75)", fontSize: 12, flex: 1, minWidth: 0 },
  historyPoints: { color: colors.muted, fontSize: typeScale.label, fontWeight: "800", fontVariant: ["tabular-nums"] },
});

import { Ionicons } from "@expo/vector-icons";
import React, { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { AccessibilityInfo, Image, Modal, Platform, Pressable, ScrollView, StatusBar, StyleSheet, Text, View, useWindowDimensions } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withRepeat, withSequence, withSpring, withTiming } from "react-native-reanimated";
import { Button } from "../../components/Button";
import { LoewenRangFrame } from "../../components/LoewenRangFrame";
import { type AscentMoment, ascentMoment } from "../../lib/loewenAufstieg";
import { openDetail } from "../../navigation/rootNavigation";
import { useSeasonOverlay } from "../../seasons/anchors";
import { colors, radius, typeScale } from "../../theme";
import { Badge } from "../Badge";
import { MATERIAL_LOOKS } from "../badgeArt.generated";
import { lookFor, medalTextColor } from "../badgeArt";
import { MedalBurstLayer, createBurstStore } from "../MedalBurstLayer";
import { appActiveStore } from "../medalMotion";
import { sceneProps } from "../scenes";
import { shareAchievement } from "../share";
import { playAscentHaptics, playHaptics } from "./haptics";
import { playCeremonySound, readCeremonySoundPrefs, writeCeremonyMuted } from "./sounds";
import { CeremonyParticles } from "./particles";
import { HitFlash, LegendBanners, MedalEntrance } from "./stages";
import { type CeremonyItem, type CeremonyPlan, type CeremonyTier, counterText, groupTier, impactAt, itemEyebrow, levelTexts, materialLabel, materialOf, stackTexts } from "./select";
import { useModalGate } from "../../lib/modalGate";

// Erfolge II (E13, #623), neu seit „Erfolge neu, Stufe 4“ (#2742) wie die Verleihung im Web (Stufe 2, #2740):
// - Ein Erfolg: die Medaille schlägt ein (je Material größer, stages.tsx), darunter Stufe, Name, Beschreibung, die Zeile
//   „Wofür“ (reason_text vom Server, fehlt sie, entfällt sie still) und die Punkte.
// - Ab zwei Erfolgen: die Sammel-Verleihung mit allen Medaillen, dazu „Einzeln ansehen“ - dann je Erfolg ein eigener
//   Auftritt mit Zähler („2 von 5“). Die Sammel-Verleihung bleibt offen, bis man tippt; nur „Einzeln ansehen“ blättert
//   von selbst weiter.
// - Legendär: Banner rollen ab, die Medaille schlägt ein, kürzer als früher.
// - Überspringen geht immer (oben rechts, Zurück-Taste), in „Einzeln ansehen“ als „Alle überspringen“.
// Die alten Bewegungen je Kategorie sind weg. Warteschlange und „gesehen“ bleiben unverändert (CeremonyHost, queue, seen).
// „Dezent“ und „Bewegung reduzieren“ lassen nur ruhiges Einblenden übrig. Alles auf dem UI-Thread, nur transform und opacity.

const TOP_INSET = Platform.OS === "android" ? (StatusBar.currentHeight ?? 24) : 48;
const BOTTOM_INSET = Platform.OS === "ios" ? 28 : 16;
const EASE_OUT = Easing.bezier(0.23, 1, 0.32, 1);
const STACK_STAGGER_MS = 70;
/** Teilchen der Ausbrüche in der Verleihung insgesamt - wie PHONE_PARTICLE_CAP. */
const CEREMONY_PARTICLE_CAP = 60;
const TEXT_STEP_MS = 90;

function useEnter(from: number, run: (value: { value: number }) => void) {
  const value = useSharedValue(from);
  useEffect(() => {
    run(value);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return value;
}

/** Text blendet ab dem Aufsetzen der Medaille gestaffelt ein - er steht immer da, ohne Bewegung sofort sichtbar. */
function FadeUp({ delay, reduced, children }: { delay: number; reduced: boolean; children: React.ReactNode }) {
  const t = useEnter(reduced ? 1 : 0, (v) => { if (!reduced) v.value = withDelay(delay, withTiming(1, { duration: 420, easing: EASE_OUT })); });
  const style = useAnimatedStyle(() => ({ opacity: t.value, transform: [{ translateY: 10 * (1 - t.value) }] }));
  return <Animated.View style={[styles.fadeUp, style]}>{children}</Animated.View>;
}

/** Gruppe abgeschlossen: der Sockel wächst, die sieben Stufen leuchten nacheinander auf. */
function GroupPedestal({ plan, reduced }: { plan: CeremonyPlan; reduced: boolean }) {
  const ladder = ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond"];
  const shown = groupTier(plan);
  const grow = useEnter(reduced ? 1 : 0, (v) => { if (!reduced) v.value = withDelay(300, withTiming(1, { duration: 600, easing: EASE_OUT })); });
  const baseStyle = useAnimatedStyle(() => ({ opacity: Math.min(1, 0.2 + grow.value), transform: [{ scaleY: 0.2 + 0.8 * grow.value }] }));
  return (
    <View style={styles.pedestal} testID="ceremony-pedestal">
      <View style={styles.pedestalBadges}>
        {ladder.map((material, i) => <PedestalStep key={material} material={material} delay={reduced ? 0 : 900 + i * 80} art={shown?.art || shown?.group_art} icon={shown?.group_icon || shown?.icon} />)}
      </View>
      <Animated.View style={[styles.pedestalBase, { backgroundColor: `${plan.accent}66`, transformOrigin: "50% 100%" }, baseStyle]} />
    </View>
  );
}

function PedestalStep({ material, delay, art, icon }: { material: string; delay: number; art?: string | null; icon?: string | null }) {
  const t = useEnter(0, (v) => { v.value = withDelay(delay, withTiming(1, { duration: 350, easing: EASE_OUT })); });
  const style = useAnimatedStyle(() => ({ opacity: 0.25 + 0.75 * t.value, transform: [{ translateY: 6 * (1 - t.value) }] }));
  return (
    <Animated.View style={style} testID={`ceremony-pedestal-${material}`}>
      <Badge material={material} art={art} icon={icon} size={30} />
    </Animated.View>
  );
}

/** Level-Aufstieg: die alte Zahl bricht auf, die neue fällt ein; Titel alle fünf Level, Sterne bei Prestige. */
function LevelUpStage({ plan, reduced }: { plan: CeremonyPlan; reduced: boolean }) {
  const levelUp = plan.levelUp || { level: 1 };
  const level = Number(levelUp.level || 1);
  const previous = Number(levelUp.previous || level - 1);
  const [shown, setShown] = useState(reduced ? level : previous);
  useEffect(() => {
    if (reduced) {
      setShown(level);
      return undefined;
    }
    const timer = setTimeout(() => setShown(level), 900);
    return () => clearTimeout(timer);
  }, [level, reduced]);
  const old = String(previous);
  const cut = Math.ceil(old.length / 2);
  return (
    <View style={styles.levelStage} testID="ceremony-levelup">
      <View style={styles.levelNumberBox}>
        {shown === previous && !reduced ? (
          <LevelBreak left={old.slice(0, cut)} right={old.slice(cut)} accent={plan.accent} />
        ) : (
          <LevelDrop level={level} accent={plan.accent} reduced={reduced} />
        )}
      </View>
      {levelUp.titleChanged && levelUp.title ? (
        <Text style={[styles.titleBanner, { borderColor: plan.accent, color: plan.accent }]} testID="ceremony-title-banner">Neuer Titel: {levelUp.title}</Text>
      ) : null}
      {Number(levelUp.prestige || 0) > 0 && levelUp.prestigeGained ? (
        <View style={styles.stars} testID="ceremony-prestige-stars" accessibilityLabel={`Prestige ${levelUp.prestige}`}>
          {Array.from({ length: Math.min(5, Number(levelUp.prestige)) }, (_, i) => <Ionicons key={i} name="star" size={16} color="#FFD700" />)}
        </View>
      ) : null}
    </View>
  );
}

/**
 * Löwen-Rang (#1456): der Aufstiegs-Moment im eigenen Rahmen. Level im Rang - die neuen Rauten springen auf, dazu ein
 * kleiner Moment der Signatur. Rangwechsel - der alte Rahmen blitzt weg, der neue rastet ein, dazu der große Moment
 * und Haptik. „Bewegung reduzieren“ und „dezent“ blenden nur aus und ein.
 */
function AscentStage({ plan, moment, avatar }: { plan: CeremonyPlan; moment: AscentMoment; avatar?: string | null }) {
  const levelUp = plan.levelUp || { level: moment.level };
  return (
    <View style={styles.levelStage} testID="ceremony-levelup">
      <View testID={`loewen-ascent-${moment.kind}`} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        <LoewenRangFrame level={moment.level} size="card" ascent={moment} decorative>
          {avatar ? <Image source={{ uri: avatar }} style={styles.avatar} /> : <Ionicons name="person" size={40} color="rgba(255,255,255,0.25)" />}
        </LoewenRangFrame>
      </View>
      {levelUp.titleChanged && levelUp.title ? (
        <Text style={[styles.titleBanner, { borderColor: plan.accent, color: plan.accent }]} testID="ceremony-title-banner">Neuer Titel: {levelUp.title}</Text>
      ) : null}
    </View>
  );
}

/** Die alte Zahl bricht auf: zwei Hälften kippen auseinander und verblassen, kurz bevor die neue fällt. */
function LevelBreak({ left, right, accent }: { left: string; right: string; accent: string }) {
  const t = useEnter(0, (v) => { v.value = withDelay(480, withTiming(1, { duration: 400, easing: EASE_OUT })); });
  const leftStyle = useAnimatedStyle(() => ({ opacity: 1 - t.value, transform: [{ translateX: -40 * t.value }, { rotate: `${-18 * t.value}deg` }] }));
  const rightStyle = useAnimatedStyle(() => ({ opacity: 1 - t.value, transform: [{ translateX: 40 * t.value }, { rotate: `${18 * t.value}deg` }] }));
  return (
    <View style={styles.levelSplit} testID="ceremony-level-old">
      <Animated.Text style={[styles.levelNumber, { color: accent }, leftStyle]}>{left}</Animated.Text>
      <Animated.Text style={[styles.levelNumber, { color: accent }, rightStyle]}>{right}</Animated.Text>
    </View>
  );
}

function LevelDrop({ level, accent, reduced }: { level: number; accent: string; reduced: boolean }) {
  const y = useEnter(reduced ? 0 : -120, (v) => { if (!reduced) v.value = withSpring(0, { stiffness: 380, damping: 14 }); });
  const opacity = useEnter(0, (v) => { v.value = withTiming(1, { duration: reduced ? 400 : 200 }); });
  const style = useAnimatedStyle(() => ({ opacity: opacity.value, transform: [{ translateY: y.value }] }));
  return (
    <Animated.View style={style}>
      <Text style={[styles.levelNumber, { color: accent }]} testID="ceremony-level-number">{level}</Text>
    </Animated.View>
  );
}

/** Diamant: ein leiser Prisma-Schimmer zieht über den Schirm. Kategorie: eine kurze Farbflut. Nur Versatz und Deckkraft. */
function SpecialLight({ sequence, accent }: { sequence: string; accent: string }) {
  const flood = useEnter(0, (v) => { v.value = withSequence(withTiming(0.55, { duration: 420 }), withTiming(0, { duration: 980 })); });
  const sweep = useEnter(0, (v) => { v.value = withRepeat(withTiming(1, { duration: 4000, easing: Easing.linear }), -1, true); });
  const floodStyle = useAnimatedStyle(() => ({ opacity: flood.value }));
  const prismStyle = useAnimatedStyle(() => ({ transform: [{ translateX: -300 + 600 * sweep.value }, { rotate: "-25deg" }] }));
  return (
    <>
      {sequence === "diamond" ? (
        <Animated.View pointerEvents="none" style={[styles.prism, prismStyle]} testID="ceremony-prism">
          {["#FF7AD9", "#FFE066", "#7AFFB2", "#7AB8FF"].map((color) => <View key={color} style={[styles.prismBand, { backgroundColor: color }]} />)}
        </Animated.View>
      ) : null}
      {sequence === "category" ? <Animated.View pointerEvents="none" style={[StyleSheet.absoluteFill, { backgroundColor: accent }, floodStyle]} testID="ceremony-flood" /> : null}
    </>
  );
}

function Vitrine({ reduced }: { reduced: boolean }) {
  const t = useEnter(reduced ? 1 : 0, (v) => { if (!reduced) v.value = withDelay(300, withTiming(1, { duration: 1200, easing: EASE_OUT })); });
  const style = useAnimatedStyle(() => ({ opacity: t.value, transform: [{ scaleX: 1.15 - 0.15 * t.value }] }));
  return <Animated.View pointerEvents="none" style={[styles.vitrine, style]} testID="ceremony-vitrine" />;
}

/** Sammel-Verleihung: eine Karte je Erfolg mit Medaille, Name, Stufe und „Wofür“ - gestaffelt (70 ms). */
function StackItem({ tier, index, reduced }: { tier: CeremonyTier; index: number; reduced: boolean }) {
  const material = materialOf(tier);
  const t = useEnter(reduced ? 0 : 0, (v) => { v.value = reduced ? withTiming(1, { duration: 150 }) : withDelay(index * STACK_STAGGER_MS, withTiming(1, { duration: 520, easing: EASE_OUT })); });
  const style = useAnimatedStyle(() => ({ opacity: t.value, transform: reduced ? [] : [{ translateY: 14 * (1 - t.value) }, { scale: 0.92 + 0.08 * t.value }] }));
  const why = tier.reason_text || tier.description;
  return (
    <Animated.View style={[styles.item, style]} testID={`ceremony-item-${tier.code}`}>
      <Badge material={material} level={tier.level} art={tier.art || tier.group_art} icon={tier.group_icon || tier.icon} size={64} {...sceneProps(tier)} decorative />
      <Text style={styles.itemName}>{tier.name}</Text>
      <Text style={[styles.itemLabel, { color: medalTextColor(material) }]}>{materialLabel(tier, material)}</Text>
      {why ? <Text style={styles.itemWhy} testID={tier.reason_text ? "ceremony-item-why" : undefined}>{why}</Text> : null}
    </Animated.View>
  );
}

type SoundUser = { ceremony_sound?: boolean | null; ceremony_volume?: number | null; avatar_url?: string | null } | null;

type Mode = "overview" | "single";

export function Ceremony({ plan, onClose, reduced = false, autoClose = true, user = null }: { plan: CeremonyPlan; onClose: () => void; reduced?: boolean; autoClose?: boolean; user?: SoundUser }) {
  useSeasonOverlay("achievement-ceremony", true);
  // Nie zwei Fenster übereinander (#1208): die Frage nach Benachrichtigungen wartet.
  useModalGate("achievement-ceremony", true);
  const { width, height } = useWindowDimensions();
  const isStack = plan.sequence === "stack";
  const isLevelOnly = plan.sequence === "levelup";
  const [mode, setMode] = useState<Mode>(isStack ? "overview" : "single");
  const [index, setIndex] = useState(0);
  const [phase, setPhase] = useState<"badge" | "level">(isLevelOnly ? "level" : "badge");
  // Eigene Ebene im Fenster der Verleihung - höchstens zwei Ausbrüche und 60 Teilchen zugleich (Review #2742).
  const bursts = useMemo(() => createBurstStore({ max: 2, particleCap: CEREMONY_PARTICLE_CAP }), []);
  // Der Aufstiegs-Moment des Löwen-Rangs (#1456) - nicht bei Prestige; ruhig bei reduzierter Bewegung.
  const moment = useMemo(() => ascentMoment(plan.levelUp, { reduced }), [plan.levelUp, reduced]);
  const rankText = moment?.kind === "rank" ? `Neuer Rang: ${moment.to.name}` : null;

  // Die Übersicht gilt nur, solange Abzeichen dran sind - im Level-Aufstieg danach steht dessen Bühne.
  const overview = isStack && mode === "overview" && phase === "badge";
  const oneByOne = isStack && mode === "single";
  const total = isStack ? plan.items.length : 1;
  const last = !oneByOne || index >= total - 1;
  const item: CeremonyItem = oneByOne
    ? plan.items[Math.min(index, total - 1)]
    : { tier: plan.top || {}, sequence: plan.sequence, material: plan.material, entrance: plan.entrance, accent: plan.accent, duration: plan.duration, sound: plan.sound, particles: plan.particles, shareId: plan.shareId };
  const tier = item.tier;
  const showBadge = phase === "badge" && !isLevelOnly;
  const levelPhase = !showBadge;
  const material = item.material;
  const accent = item.accent || plan.accent;
  const sequence = item.sequence;
  const medalSize = Math.min(160, Math.round(width * 0.44));

  // Klang beim Öffnen, einmal je Verleihung; bei „Einzeln ansehen“ klingt jeder Erfolg mit seinem Material.
  const [muted, setMuted] = useState(false);
  useEffect(() => {
    let alive = true;
    void readCeremonySoundPrefs(user).then((prefs) => { if (alive) setMuted(prefs.muted); });
    void playCeremonySound(plan.sound, { user });
    return () => { alive = false; };
    // Einmal je Verleihung, nicht bei jeder neuen Profil-Kopie.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan.id]);
  const soundState = useRef({ muted, user });
  soundState.current = { muted, user };
  const itemSound = oneByOne ? item.sound : null;
  useEffect(() => {
    if (!itemSound || soundState.current.muted) return;
    void playCeremonySound(itemSound, { user: soundState.current.user });
  }, [itemSound, index]);
  const toggleMute = () => {
    const next = !muted;
    setMuted(next);
    void writeCeremonyMuted(next);
    if (!next) void playCeremonySound(item.sound || plan.sound, { user, force: true });
  };

  // Stoß: in der Übersicht und ohne Bewegung beim Öffnen, sonst im Moment des Aufsetzens (stages.tsx, onImpact).
  useEffect(() => {
    if (isLevelOnly && moment) return;
    if (overview || reduced || isLevelOnly) playHaptics(lookFor(plan.material));
    // Einmal je Verleihung.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan.id]);
  const onImpact = useCallback(() => playHaptics(lookFor(material)), [material]);

  // Haptik zum Aufstiegs-Moment, sobald der Rahmen auf der Bühne steht - einmal je Verleihung.
  const momentKind = moment?.kind;
  useEffect(() => {
    if (phase !== "level" || !momentKind) return undefined;
    return playAscentHaptics(momentKind);
  }, [phase, momentKind]);

  // Vorleser: der neue Rang steht nur im Bild - sobald die Level-Bühne steht, wird er angesagt (einmal je Verleihung).
  const rankAnnouncement = moment?.kind === "rank" ? `Level ${moment.level} erreicht. Neuer Rang: ${moment.to.name}` : null;
  useEffect(() => {
    if (phase !== "level" || !rankAnnouncement) return;
    AccessibilityInfo.announceForAccessibility?.(rankAnnouncement);
  }, [phase, rankAnnouncement]);

  // Schließen nur einmal: ein Doppeltipp darf kein zweites „weiter“ an die Warteschlange schicken - sonst gälte das
  // nächste Paket als gesehen, ohne je da gewesen zu sein.
  const closedRef = useRef(false);
  const close = useCallback(() => {
    if (closedRef.current) return;
    closedRef.current = true;
    onClose();
  }, [onClose]);

  // Weiter: zum nächsten Erfolg, dann zum Level-Aufstieg (falls einer dabei ist), dann zu.
  const advance = useCallback(() => {
    if (closedRef.current) return;
    // Obergrenze (Review #2742): Timer und Tippen im selben Moment dürfen nie über den letzten Erfolg hinaus blättern.
    if (phase === "badge" && oneByOne && index < total - 1) { setIndex((i) => Math.min(total - 1, i + 1)); return; }
    if (phase === "badge" && plan.levelUp && !isLevelOnly) { setPhase("level"); return; }
    close();
  }, [phase, oneByOne, index, total, plan.levelUp, isLevelOnly, close]);

  // Automatisch weiter - die Sammel-Verleihung bleibt offen, bis man tippt (Fabian 01.12.): Übersicht, letzter Erfolg und
  // der Aufstieg danach warten, nur „Einzeln ansehen“ blättert von selbst weiter.
  const autoNext = !isStack || (oneByOne && phase === "badge" && index < total - 1);
  const stepDuration = reduced ? Math.min(item.duration, 4500) : item.duration;
  const waitMs = levelPhase && !isLevelOnly ? 6000 : (isLevelOnly || !oneByOne) ? (reduced ? Math.min(plan.duration, 4500) : plan.duration) : stepDuration;
  // Im Hintergrund läuft keine Zeit (Review #2742): sonst gälte etwas als gesehen, ohne gesehen zu sein. Kommt die App
  // zurück, beginnt die Wartezeit von vorn.
  const appActive = useSyncExternalStore(appActiveStore.subscribe, appActiveStore.get, appActiveStore.get);
  useEffect(() => {
    if (!autoClose || !autoNext || !appActive) return undefined;
    const timer = setTimeout(advance, waitMs);
    return () => clearTimeout(timer);
  }, [autoClose, autoNext, appActive, waitMs, advance, mode, index, phase]);

  // Texte: Zeile darüber, Überschrift, Beschreibung, Wofür, Punkte.
  let eyebrow: string;
  let heading: string;
  if (levelPhase) {
    const texts = levelTexts(plan.levelUp);
    eyebrow = isLevelOnly ? rankText || plan.sub || texts.sub : rankText || texts.phaseSub;
    heading = isLevelOnly ? plan.heading || texts.heading : texts.phaseHeading;
  } else if (overview) {
    const copy = stackTexts(plan);
    eyebrow = plan.sub || copy.eyebrow;
    heading = plan.heading || copy.heading;
  } else {
    eyebrow = !oneByOne && plan.sub ? plan.sub : itemEyebrow(tier, sequence, plan);
    heading = (!oneByOne && plan.heading) || tier?.name || MATERIAL_LOOKS[material]?.name || "Erfolg";
  }
  // Nachgeholte Erfolge tragen eine eigene Überschrift - dann steht der Name des Erfolgs darunter.
  const nameLine = showBadge && !overview && !oneByOne && plan.heading && tier?.name ? tier.name : null;
  const description = showBadge && !overview ? tier?.description || null : null;
  const reason = showBadge && !overview ? tier?.reason_text || null : null;
  const points = showBadge ? (overview ? plan.points : Number(tier?.points || 0)) : 0;
  const textFrom = reduced || levelPhase || overview ? 0 : impactAt(material);
  const stageKey = `${plan.id}-${mode}-${index}-${phase}`;
  const legendary = showBadge && !overview && sequence === "legendary";
  const primaryLabel = levelPhase ? "Fertig" : oneByOne && !last ? "Nächster Erfolg" : plan.levelUp && !isLevelOnly ? "Weiter" : "Fertig";
  const skipLabel = oneByOne || (levelPhase && isStack) ? "Alle überspringen" : "Überspringen";
  const eyebrowColor = overview ? colors.cyan : medalTextColor(levelPhase ? plan.material : material);
  const levelParticles = levelPhase && !moment && !reduced;
  const flameParticles = legendary && !reduced;
  const shareId = item.shareId;
  const share = () => {
    if (!shareId) return;
    void shareAchievement({ awardId: shareId, name: String(tier?.name || "Erfolg"), materialName: tier ? materialLabel(tier) : null });
  };
  const toAchievements = () => {
    close();
    // Die eigenen Erfolge stehen im eigenen Profil (#1149, #1150) - seit Mein Bereich (#2059) eine Seite über dem Tab.
    openDetail("OwnProfile", { tab: "achievements" });
  };

  return (
    <Modal visible transparent animationType="fade" onRequestClose={close} statusBarTranslucent>
      <View style={styles.root} testID="ceremony-root" accessibilityViewIsModal accessibilityLabel={levelPhase || overview ? heading : `Neuer Erfolg: ${heading}`}>
        {/* Ein Tipp ins Leere schließt wie bisher - auf Text, Medaillen und Knöpfe nicht. */}
        <Pressable style={[StyleSheet.absoluteFill, styles.backdrop, legendary && styles.backdropLegend]} onPress={close} accessible={false} testID="achievement-unlock-overlay" />
        {legendary && !reduced ? <LegendBanners key={`${stageKey}-banners`} top={TOP_INSET + 56} sceneId={tier?.scene_id} /> : null}
        {showBadge && !overview && !reduced && (sequence === "diamond" || sequence === "category") ? <SpecialLight key={`${stageKey}-light`} sequence={sequence} accent={accent} /> : null}
        {showBadge && !overview && !reduced && item.entrance === "impact" ? <HitFlash key={`${stageKey}-flash`} material={material} color={accent} /> : null}
        {levelParticles ? <CeremonyParticles key={`${stageKey}-particles`} kind="glint" count={plan.particles} width={width} height={height} origin={{ x: width / 2, y: height * 0.34 }} /> : null}
        {flameParticles ? <DelayedParticles key={`${stageKey}-flames`} delay={impactAt("legendary")} kind="flame" count={item.particles} width={width} height={height} /> : null}

        <View style={[styles.top, { paddingTop: TOP_INSET + 8 }]} testID="ceremony-topbar" pointerEvents="box-none">
          <View style={styles.topLeft}>
            {oneByOne && showBadge ? <Text style={styles.count} testID="ceremony-counter">{counterText(index, total)}</Text> : null}
            <Pressable style={styles.icon} onPress={toggleMute} hitSlop={6} testID="achievement-unlock-mute" accessibilityRole="button" accessibilityLabel={muted ? "Ton einschalten" : "Ton ausschalten"}>
              <Ionicons name={muted ? "volume-mute" : "volume-high"} size={20} color="rgba(255,255,255,0.6)" />
            </Pressable>
          </View>
          <Pressable style={styles.skip} onPress={close} hitSlop={6} testID="achievement-unlock-close" accessibilityRole="button" accessibilityLabel={skipLabel}>
            <Text style={styles.skipText}>{skipLabel}</Text>
          </Pressable>
        </View>

        <ScrollView style={styles.scroll} contentContainerStyle={styles.scrollContent} testID="ceremony-body">
          <Pressable style={styles.body} onPress={close} accessible={false}>
            {overview ? (
              <View style={styles.overview} key={stageKey} testID="ceremony-overview" onStartShouldSetResponder={() => true}>
                <View style={styles.texts}>
                  <Text style={[styles.eyebrow, { color: eyebrowColor }]} testID="ceremony-sub">{eyebrow}</Text>
                  <Text style={styles.heading} testID="ceremony-heading">{heading}</Text>
                  {points > 0 ? <Text style={styles.points} testID="ceremony-points">+{points} Punkte</Text> : null}
                </View>
                <View style={styles.grid} testID="ceremony-grid">
                  {plan.tiers.map((t, i) => <StackItem key={t.code || i} tier={t} index={i} reduced={reduced} />)}
                </View>
                {plan.firstEver ? (
                  <Text style={styles.firstText} testID="ceremony-first-text">
                    Das sind deine ersten Erfolge. Jeder Erfolg bringt Punkte und Erfahrung, hebt dein Level und schmückt dein Profil – alle Ziele und wie du sie schaffst stehen bei deinen Erfolgen.
                  </Text>
                ) : null}
              </View>
            ) : (
              <View style={styles.single} onStartShouldSetResponder={() => true}>
                <View style={[styles.stage, { height: Math.max(190, medalSize + 60) }, moment && levelPhase && styles.stageAscent]} testID="ceremony-stage" key={stageKey}>
                  {showBadge && sequence === "category" ? <Vitrine reduced={reduced} /> : null}
                  {showBadge ? (
                    <MedalEntrance tier={tier} material={material} size={medalSize} reduced={reduced} bursts={bursts} onImpact={onImpact} />
                  ) : moment ? (
                    <AscentStage plan={plan} moment={moment} avatar={user?.avatar_url} />
                  ) : (
                    <LevelUpStage plan={plan} reduced={reduced} />
                  )}
                </View>
                <View style={styles.texts} key={`${stageKey}-text`}>
                  <FadeUp delay={textFrom} reduced={reduced}>
                    <Text style={[styles.eyebrow, { color: eyebrowColor }]} testID="ceremony-sub">{eyebrow}</Text>
                  </FadeUp>
                  <FadeUp delay={textFrom + TEXT_STEP_MS} reduced={reduced}>
                    <Text style={[styles.heading, legendary && { color: MATERIAL_LOOKS.legendary.ink }]} testID="ceremony-heading">{heading}</Text>
                  </FadeUp>
                  {nameLine ? (
                    <FadeUp delay={textFrom + TEXT_STEP_MS} reduced={reduced}>
                      <Text style={styles.nameLine} testID="ceremony-name">{nameLine}</Text>
                    </FadeUp>
                  ) : null}
                  {description ? (
                    <FadeUp delay={textFrom + 2 * TEXT_STEP_MS} reduced={reduced}>
                      <Text style={styles.description} testID="ceremony-description">{description}</Text>
                    </FadeUp>
                  ) : null}
                  {reason ? (
                    <FadeUp delay={textFrom + 300} reduced={reduced}>
                      <View style={[styles.why, { borderLeftColor: eyebrowColor }]} testID="ceremony-why">
                        <Text style={styles.whyText}>{reason}</Text>
                      </View>
                    </FadeUp>
                  ) : null}
                  {points > 0 ? (
                    <FadeUp delay={textFrom + 420} reduced={reduced}>
                      <Text style={styles.points} testID="ceremony-points">+{points} Punkte</Text>
                    </FadeUp>
                  ) : null}
                  {sequence === "first" && showBadge ? (
                    <FadeUp delay={textFrom + 5 * TEXT_STEP_MS} reduced={reduced}>
                      <Text style={styles.firstText} testID="ceremony-first-text">
                        Das war dein erster Erfolg. Jeder Erfolg bringt Punkte und Erfahrung, hebt dein Level und schmückt dein Profil – alle Ziele und wie du sie schaffst stehen bei deinen Erfolgen.
                      </Text>
                    </FadeUp>
                  ) : null}
                </View>
                {sequence === "group" && showBadge ? <GroupPedestal plan={plan} reduced={reduced} /> : null}
              </View>
            )}
          </Pressable>
        </ScrollView>

        <View style={[styles.actions, { paddingBottom: BOTTOM_INSET + 12 }]}>
          {overview ? <Button label="Einzeln ansehen" variant="secondary" compact onPress={() => { setMode("single"); setIndex(0); }} testID="ceremony-one-by-one" /> : null}
          {(sequence === "first" || (overview && plan.firstEver)) && showBadge ? <Button label="Zu deinen Erfolgen" variant="quiet" compact onPress={toAchievements} testID="ceremony-showcase-link" /> : null}
          {legendary && shareId ? <Button label="Teilen" variant="secondary" compact icon="share-social" onPress={share} testID="ceremony-share" /> : null}
          {/* Der Hauptknopf - mit Pfeil nur, wenn es weitergeht. */}
          <Button label={primaryLabel} compact arrow={primaryLabel !== "Fertig"} onPress={advance} testID="ceremony-continue" />
        </View>

        <MedalBurstLayer store={bursts} />
      </View>
    </Modal>
  );
}

/** Flammen über der Bühne, erst wenn die legendäre Medaille aufsetzt. */
function DelayedParticles({ delay, kind, count, width, height }: { delay: number; kind: string; count: number; width: number; height: number }) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setOn(true), delay);
    return () => clearTimeout(timer);
  }, [delay]);
  if (!on) return null;
  return <CeremonyParticles kind={kind} count={count} width={width} height={height} origin={{ x: width / 2, y: height * 0.36 }} />;
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  backdrop: { backgroundColor: "rgba(0,0,0,0.92)" },
  backdropLegend: { backgroundColor: "rgba(20,4,2,0.94)" },
  top: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 16, zIndex: 3 },
  topLeft: { flexDirection: "row", alignItems: "center", gap: 6 },
  count: { color: colors.white, fontSize: 12, fontWeight: "800", letterSpacing: 1.6, borderWidth: 1, borderColor: "rgba(255,255,255,0.18)", borderRadius: 3, backgroundColor: "rgba(0,0,0,0.6)", paddingHorizontal: 10, paddingVertical: 7, fontVariant: ["tabular-nums"] },
  icon: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  skip: { minHeight: 44, paddingHorizontal: 14, justifyContent: "center", borderRadius: 3, borderWidth: 1, borderColor: "rgba(255,255,255,0.18)", backgroundColor: "rgba(0,0,0,0.85)" },
  skipText: { color: "rgba(255,255,255,0.85)", fontSize: 12, fontWeight: "900", letterSpacing: 1.4, textTransform: "uppercase" },
  scroll: { flex: 1, zIndex: 1 },
  scrollContent: { flexGrow: 1 },
  body: { flexGrow: 1, alignItems: "center", justifyContent: "center", paddingHorizontal: 16, paddingVertical: 8 },
  single: { width: "100%", maxWidth: 460, alignItems: "center" },
  overview: { width: "100%", maxWidth: 560, alignItems: "center", gap: 14 },
  stage: { width: "100%", alignItems: "center", justifyContent: "center" },
  stageAscent: { height: 236 },
  avatar: { width: "100%", height: "100%" },
  texts: { width: "100%", alignItems: "center", gap: 6 },
  fadeUp: { width: "100%", alignItems: "center" },
  eyebrow: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 3, textTransform: "uppercase", textAlign: "center" },
  heading: { color: colors.white, fontSize: 24, fontWeight: "900", textAlign: "center" },
  nameLine: { color: "rgba(255,255,255,0.85)", fontSize: 16, fontWeight: "800", textAlign: "center" },
  description: { color: "rgba(255,255,255,0.68)", fontSize: 13, textAlign: "center", lineHeight: 19 },
  why: { alignSelf: "center", maxWidth: 420, marginTop: 4, paddingHorizontal: 14, paddingVertical: 8, borderLeftWidth: 2, borderRadius: 2, backgroundColor: "rgba(255,255,255,0.05)" },
  whyText: { color: colors.white, fontSize: 13, lineHeight: 19 },
  points: { color: colors.white, fontSize: 20, fontWeight: "800", letterSpacing: 1, fontVariant: ["tabular-nums"] },
  firstText: { color: "rgba(255,255,255,0.68)", fontSize: 13, textAlign: "center", marginTop: 8, lineHeight: 19, maxWidth: 420 },
  grid: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 8, width: "100%" },
  item: { width: "48%", alignItems: "center", gap: 4, paddingVertical: 14, paddingHorizontal: 10, borderWidth: 1, borderColor: "rgba(255,255,255,0.10)", borderRadius: 5, backgroundColor: "rgba(255,255,255,0.03)" },
  itemName: { color: colors.white, fontSize: 14, fontWeight: "700", textAlign: "center" },
  itemLabel: { fontSize: typeScale.label, fontWeight: "900", letterSpacing: 1.4, textTransform: "uppercase" },
  itemWhy: { color: "rgba(255,255,255,0.6)", fontSize: 12, textAlign: "center", lineHeight: 17 },
  actions: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", justifyContent: "center", gap: 8, paddingHorizontal: 16, paddingTop: 12, zIndex: 2 },
  vitrine: { position: "absolute", top: 8, bottom: 8, left: "15%", right: "15%", borderWidth: 1, borderColor: "rgba(255,255,255,0.25)", borderRadius: 6, backgroundColor: "rgba(255,255,255,0.05)" },
  pedestal: { height: 70, width: "100%", alignItems: "center", justifyContent: "flex-end", marginTop: 8 },
  pedestalBadges: { flexDirection: "row", gap: 5, marginBottom: 4 },
  pedestalBase: { width: 260, height: 26, borderTopLeftRadius: 4, borderTopRightRadius: 4 },
  levelStage: { alignItems: "center", justifyContent: "center" },
  levelNumberBox: { height: 100, alignItems: "center", justifyContent: "center" },
  levelSplit: { flexDirection: "row" },
  levelNumber: { fontSize: 84, fontWeight: "900", lineHeight: 96 },
  titleBanner: { marginTop: 6, paddingHorizontal: 14, paddingVertical: 4, borderWidth: 1, borderRadius: radius.sm, fontSize: typeScale.label, fontWeight: "900", letterSpacing: 3.5, textTransform: "uppercase" },
  stars: { flexDirection: "row", gap: 4, marginTop: 8 },
  // Ein leiser Schimmer wie im Web - am Handy ohne Mischmodus etwas zurückgenommen.
  prism: { position: "absolute", top: -200, bottom: -200, left: "20%", width: 420, flexDirection: "row", opacity: 0.11 },
  prismBand: { flex: 1 },
});

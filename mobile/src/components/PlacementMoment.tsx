import { Ionicons } from "@expo/vector-icons";
import * as Haptics from "expo-haptics";
import React, { useEffect } from "react";
import { Modal, Pressable, StyleSheet, Text, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withSequence, withTiming } from "react-native-reanimated";
import { useModalGate } from "../lib/modalGate";
import type { Metal, Placement } from "../lib/placementMoment";
import { sharePage } from "../lib/share";
import { playMoment } from "../lib/tournamentHaptics";
import { vibrateNotify } from "../lib/vibration";
import { openDetail, openRouteId } from "../navigation/rootNavigation";
import { useSeasonOverlay } from "../seasons/anchors";
import { colors, motion, radius, roles } from "../theme";
import { Button } from "./Button";

// Sieger-Moment (#1180) in der App - wie im Web (components/tls/podium/PlacementMoment.jsx): nach dem Ende einmal je Gerät
// die Karte für Platz 1 bis 3, feierlich, aber ruhig. Gold mit Pokal, Silber und Bronze mit Medaille; Metall nur an Kante,
// Symbol und Ziffer (#1339). Kein Konfetti (wie im Web). Läuft über die Zeremonie-Warteschlange (CeremonyHost) - nie
// zugleich mit einem Erfolg, und vor einem dabei freigeschalteten Erfolg.
// Bewegung (Detail-Runde): der Hintergrund blendet ein, die Karte hebt sich weich herein (12 px, 0,97 → 1), die Ziffer
// schwingt kaum merklich über, die Zeilen folgen im Abstand von 60 ms, über das Symbol läuft einmal ein Glanz. Platz 1
// vibriert wie ein Turniersieg, Platz 2 und 3 einmal leise (Schalter „Vibration“). „Bewegung reduzieren“ oder
// „Zeremonien dezent“: nur Einblenden.

const EASE_OUT = Easing.bezier(0.23, 1, 0.32, 1);
const LINE_GAP_MS = 60;

export const METAL_COLORS: Record<Metal, string> = { gold: roles.honor, silver: roles.silver, bronze: roles.bronze };

function useRise(reduced: boolean, delay: number, distance: number) {
  const shown = useSharedValue(reduced ? 1 : 0);
  useEffect(() => {
    if (reduced) {
      shown.set(1);
      return;
    }
    shown.set(withDelay(delay, withTiming(1, { duration: motion.slow, easing: EASE_OUT })));
  }, [delay, reduced, shown]);
  return useAnimatedStyle(() => ({ opacity: shown.get(), transform: [{ translateY: (1 - shown.get()) * distance }] }));
}

function Line({ index, reduced, children }: { index: number; reduced: boolean; children: React.ReactNode }) {
  const style = useRise(reduced, motion.mid + index * LINE_GAP_MS, 8);
  return <Animated.View style={style}>{children}</Animated.View>;
}

export function PlacementMoment({ placement, onClose, reduced = false }: { placement: Placement; onClose: () => void; reduced?: boolean }) {
  useSeasonOverlay("placement-moment", true);
  // Nie zwei Fenster übereinander (#1208).
  useModalGate("placement-moment", true);
  const metal = METAL_COLORS[placement.metal] || roles.honor;
  const icon = placement.rank === 1 ? "trophy" : "medal";

  // Einmal beim Erscheinen - im selben Moment, in dem die Karte kommt.
  useEffect(() => {
    if (placement.rank === 1) return playMoment("win");
    vibrateNotify(Haptics.NotificationFeedbackType.Success);
    return undefined;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [placement.key]);

  const backdrop = useSharedValue(reduced ? 1 : 0);
  const card = useSharedValue(reduced ? 1 : 0);
  const digit = useSharedValue(1);
  const shine = useSharedValue(0);
  useEffect(() => {
    if (reduced) {
      backdrop.set(withTiming(1, { duration: motion.mid }));
      card.set(1);
      return;
    }
    backdrop.set(withTiming(1, { duration: motion.mid, easing: EASE_OUT }));
    card.set(withTiming(1, { duration: motion.slow, easing: EASE_OUT }));
    // Die Ziffer schwingt kaum merklich über (3 %), wenn die Karte steht.
    digit.set(withDelay(motion.slow - 80, withSequence(withTiming(1.03, { duration: motion.fast, easing: EASE_OUT }), withTiming(1, { duration: motion.mid, easing: EASE_OUT }))));
    // Ein Glanz läuft einmal über das Symbol.
    shine.set(withDelay(motion.slow + 120, withTiming(1, { duration: 700, easing: Easing.bezier(0.77, 0, 0.175, 1) })));
  }, [backdrop, card, digit, reduced, shine]);
  const backdropStyle = useAnimatedStyle(() => ({ opacity: backdrop.get() }));
  const cardStyle = useAnimatedStyle(() => (reduced
    ? { opacity: card.get() }
    : { opacity: card.get(), transform: [{ translateY: (1 - card.get()) * 12 }, { scale: 0.97 + 0.03 * card.get() }] }));
  const digitStyle = useAnimatedStyle(() => ({ transform: [{ scale: digit.get() }] }));
  const shineStyle = useAnimatedStyle(() => ({ opacity: 0.45 * Math.sin(Math.PI * shine.get()), transform: [{ translateX: -60 + 140 * shine.get() }, { rotate: "20deg" }] }));

  const lines = [
    <Text key="label" style={[styles.label, { color: metal }]} testID="placement-moment-label">{placement.label}</Text>,
    <Text key="title" style={styles.title} accessibilityRole="header" testID="placement-moment-title">{placement.title}</Text>,
    <Text key="name" style={styles.name} testID="placement-moment-name">{placement.name}{placement.team ? " · mit deinem Team" : ""}</Text>,
    placement.tournamentTitle ? <Text key="tournament" style={styles.tournament}>{placement.tournamentTitle}</Text> : null,
  ].filter(Boolean) as React.ReactElement[];

  const share = () => {
    void sharePage({ kind: "tournament", id: placement.tournamentSlug || placement.tournamentId, title: placement.tournamentTitle || "Turnier", detail: `${placement.label} · ${placement.title}` });
  };
  const toBracket = () => {
    onClose();
    // Ist die Turnierseite schon offen (mit UUID statt Slug geöffnet), dorthin zurück - keine zweite Seite darüber.
    const id = openRouteId("TournamentDetail", [placement.tournamentId, placement.tournamentSlug]) || placement.tournamentSlug || placement.tournamentId;
    openDetail("TournamentDetail", { id, tab: "bracket", tabAt: Date.now() });
  };

  return (
    <Modal visible transparent animationType="none" onRequestClose={onClose} statusBarTranslucent>
      <Animated.View style={[styles.fill, backdropStyle]}>
        <Pressable
          style={styles.backdrop}
          onPress={onClose}
          testID="placement-moment"
          accessibilityViewIsModal
          accessibilityLabel={`${placement.title}: ${placement.tournamentTitle || "Turnier"}`}
        >
          <Animated.View style={[styles.card, { borderColor: metal }, cardStyle]} onStartShouldSetResponder={() => true} testID={`placement-moment-card-${placement.metal}`}>
            <View style={[styles.edge, { backgroundColor: metal }]} />
            <Pressable style={styles.close} onPress={onClose} hitSlop={12} accessibilityRole="button" accessibilityLabel="Schließen" testID="placement-moment-close">
              <Ionicons name="close" size={22} color="rgba(255,255,255,0.6)" />
            </Pressable>
            <View style={styles.stage} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
              <View style={[styles.iconBox, { borderColor: metal }]}>
                <Ionicons name={icon} size={38} color={metal} />
                {!reduced ? <Animated.View pointerEvents="none" style={[styles.shine, shineStyle]} /> : null}
              </View>
              <Animated.View style={digitStyle}>
                <Text style={[styles.digit, { color: metal }]}>{placement.rank}</Text>
              </Animated.View>
            </View>
            <View style={styles.text}>
              {lines.map((line, index) => <Line key={String(line.key)} index={index} reduced={reduced}>{line}</Line>)}
            </View>
            <Line index={lines.length} reduced={reduced}>
              <View style={styles.actions}>
                <Button compact variant="secondary" icon="share-social-outline" arrow={false} label="Teilen" onPress={share} testID="placement-moment-share" />
                <Button compact variant="secondary" icon="git-branch-outline" arrow={false} label="Turnierbaum" onPress={toBracket} testID="placement-moment-bracket" />
              </View>
            </Line>
          </Animated.View>
        </Pressable>
      </Animated.View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  backdrop: { alignItems: "center", backgroundColor: "rgba(0,0,0,0.86)", flex: 1, justifyContent: "center", padding: 16 },
  card: { backgroundColor: "#101012", borderRadius: radius.lg, borderWidth: 1, gap: 18, maxWidth: 420, overflow: "hidden", paddingBottom: 22, paddingHorizontal: 22, paddingTop: 28, width: "100%" },
  edge: { height: 3, left: 0, position: "absolute", right: 0, top: 0 },
  close: { position: "absolute", right: 12, top: 12, zIndex: 10 },
  stage: { alignItems: "center", flexDirection: "row", gap: 16, justifyContent: "center" },
  iconBox: { alignItems: "center", borderRadius: 999, borderWidth: 1, height: 72, justifyContent: "center", overflow: "hidden", width: 72 },
  shine: { backgroundColor: colors.white, height: 120, position: "absolute", width: 18 },
  digit: { fontSize: 64, fontVariant: ["tabular-nums"], fontWeight: "900", lineHeight: 70 },
  text: { alignItems: "center", gap: 4 },
  label: { fontSize: 12, fontWeight: "900", letterSpacing: 1.5, textAlign: "center", textTransform: "uppercase" },
  title: { color: colors.white, fontSize: 30, fontWeight: "900", textAlign: "center" },
  name: { color: "rgba(255,255,255,0.88)", fontSize: 16, fontWeight: "800", textAlign: "center" },
  tournament: { color: roles.muted, fontSize: 14, textAlign: "center" },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 10, justifyContent: "center" },
});

import React, { useEffect, useRef } from "react";
import { Animated, Pressable, StyleSheet, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { Button } from "../Button";
import { Card } from "../Card";
import { Body, Heading, Muted } from "../Text";
import { useReduceMotion } from "../motion";
import { motionEasing } from "../../lib/motion";
import { KEYPAD_KEYS, queueRowLine, type FastLapQueue, type FastLapQueueRow } from "../../lib/fastLapEvent";
import { colors, motion, numeric, radius } from "../../theme";

// Fast Lap vor Ort in der App (#1637, wie FastLapQueuePanel und FastLapQuickEntry im Web aus #1585):
// - FastLapQueueCard: „Am Start / Als Nächstes“ für alle - die Leitung startet den Ersten, holt den Nächsten an dieselbe
//   Station oder startet jemanden aus der Liste. Kommt jemand neu an den Start, hebt sich sein Block einmal leicht an
//   (nur transform, ruhig in MOTION.slow); mit „Bewegung reduzieren“ steht er still.
// - FastLapKeypad: der große Ziffernblock der Schnelleingabe - dieselben Tasten wie auf der Website.

const LIFT = -6;

/** Hebt den Block einmal leicht an, wenn `lift` wahr wird - nie beim ersten Zeichnen, nur über transform. */
function LiftOnce({ lift, children, testID }: { lift: boolean; children: React.ReactNode; testID?: string }) {
  const reduce = useReduceMotion();
  const offset = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (!lift || reduce) return undefined;
    const run = Animated.sequence([
      Animated.timing(offset, { toValue: LIFT, duration: motion.mid, easing: motionEasing, useNativeDriver: true }),
      Animated.timing(offset, { toValue: 0, duration: motion.slow, easing: motionEasing, useNativeDriver: true }),
    ]);
    run.start();
    return () => run.stop();
  }, [lift, offset, reduce]);
  return <Animated.View style={{ transform: [{ translateY: offset }] }} testID={testID}>{children}</Animated.View>;
}

function QueueRow({ row, max, onTrack }: { row: FastLapQueueRow; max?: number | null; onTrack?: boolean }) {
  return (
    <View style={styles.rowText}>
      <View style={styles.nameLine}>
        {row.is_guest ? <Muted style={styles.guest}>Gast</Muted> : null}
        <Body style={[styles.strong, styles.shrink]}>{row.display_name || "Fahrer"}</Body>
      </View>
      <Muted style={onTrack ? styles.brandText : undefined}>{queueRowLine(row, max)}</Muted>
    </View>
  );
}

export function FastLapQueueCard({
  queue,
  onTrack,
  waiting,
  canLead,
  busy,
  lifted,
  onFirst,
  onNext,
  onStart,
}: {
  queue: FastLapQueue | null;
  onTrack: FastLapQueueRow[];
  waiting: FastLapQueueRow[];
  canLead: boolean;
  busy: boolean;
  /** Wer gerade neu am Start ist - dessen Block hebt sich einmal. */
  lifted: string[];
  onFirst: () => void;
  onNext: (row: FastLapQueueRow) => void;
  onStart: (row: FastLapQueueRow) => void;
}) {
  if (!onTrack.length && !waiting.length && !canLead) return null;
  const max = queue?.max_attempts ?? null;
  return (
    <Card style={styles.card} testID="fastlap-queue">
      <Heading>Am Start / Als Nächstes</Heading>
      <Muted style={styles.label}>Am Start</Muted>
      {onTrack.length ? onTrack.map((row) => (
        <LiftOnce key={row.id} lift={lifted.includes(row.id)} testID={`fastlap-queue-ontrack-${row.id}`}>
          <View style={[styles.row, styles.rowOnTrack]}>
            <QueueRow row={row} max={max} onTrack />
            {canLead ? <Button label="Nächster" variant="secondary" compact arrow={false} icon="play-skip-forward-outline" disabled={busy} onPress={() => onNext(row)} accessibilityLabel={`${row.display_name || "Fahrer"} fertig, nächster Fahrer`} testID={`fastlap-queue-next-${row.id}`} /> : null}
          </View>
        </LiftOnce>
      )) : <Muted style={styles.empty}>Niemand am Start.</Muted>}
      <Muted style={styles.label}>Als Nächstes</Muted>
      {waiting.length ? waiting.map((row, index) => (
        <View key={row.id} style={styles.row} testID={`fastlap-queue-waiting-${row.id}`}>
          <Body style={styles.position}>{index + 1}</Body>
          <QueueRow row={row} max={max} />
          {canLead ? <Button label="Starten" variant="quiet" compact arrow={false} icon="play-outline" disabled={busy} onPress={() => onStart(row)} accessibilityLabel={`${row.display_name || "Fahrer"} starten`} testID={`fastlap-queue-start-${row.id}`} /> : null}
        </View>
      )) : <Muted style={styles.empty}>Niemand wartet.</Muted>}
      {canLead && waiting.length > 0 && onTrack.length === 0 ? (
        <Button label="Ersten starten" variant="secondary" arrow={false} icon="play-outline" disabled={busy} onPress={onFirst} testID="fastlap-queue-first" />
      ) : null}
      {canLead ? <Muted>In die Liste setzen geht auf der Website.</Muted> : null}
    </Card>
  );
}

export function FastLapKeypad({ onKey, disabled = false }: { onKey: (key: string) => void; disabled?: boolean }) {
  const keyId = (key: string) => (key === ":" ? "colon" : key === "," ? "comma" : key);
  return (
    <View style={styles.keypad} accessibilityLabel="Ziffernblock" testID="fastlap-keypad">
      {KEYPAD_KEYS.map((key) => (
        <Pressable key={key} accessibilityRole="button" accessibilityLabel={key === ":" ? "Doppelpunkt" : key === "," ? "Komma" : key} disabled={disabled} onPress={() => onKey(key)} style={({ pressed }) => [styles.cellKey, pressed && styles.cellKeyPressed]} testID={`fastlap-key-${keyId(key)}`}>
          <Body style={styles.keyText}>{key}</Body>
        </Pressable>
      ))}
      <Pressable accessibilityRole="button" accessibilityLabel="Letzte Ziffer löschen" disabled={disabled} onPress={() => onKey("back")} style={({ pressed }) => [styles.cellKey, styles.cellWide, pressed && styles.cellKeyPressed]} testID="fastlap-key-back">
        <Ionicons name="backspace-outline" color={colors.white} size={24} />
      </Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel="Leeren" disabled={disabled} onPress={() => onKey("clear")} style={({ pressed }) => [styles.cellKey, styles.cellWide, pressed && styles.cellKeyPressed]} testID="fastlap-key-clear">
        <Muted style={styles.clearText}>Leeren</Muted>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: 8,
    marginHorizontal: 18,
  },
  label: {
    fontWeight: "800",
    letterSpacing: 1,
    marginTop: 4,
  },
  row: {
    alignItems: "center",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  rowOnTrack: {
    backgroundColor: "rgba(35,170,225,0.07)",
    borderColor: "rgba(35,170,225,0.35)",
  },
  rowText: {
    flex: 1,
    minWidth: 0,
  },
  nameLine: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6,
  },
  guest: {
    borderColor: colors.border,
    borderRadius: radius.sm,
    borderWidth: 1,
    paddingHorizontal: 4,
  },
  strong: {
    fontWeight: "800",
  },
  shrink: {
    flexShrink: 1,
  },
  brandText: {
    color: colors.cyan,
  },
  position: {
    ...numeric,
    color: colors.muted,
    fontWeight: "800",
    minWidth: 18,
  },
  empty: {
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderStyle: "dashed",
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  keypad: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  cellKey: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.05)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexBasis: "30%",
    flexGrow: 1,
    justifyContent: "center",
    minHeight: 58,
  },
  cellKeyPressed: {
    backgroundColor: "rgba(35,170,225,0.16)",
  },
  cellWide: {
    flexBasis: "45%",
  },
  keyText: {
    ...numeric,
    fontSize: 26,
    fontWeight: "800",
  },
  clearText: {
    fontWeight: "800",
    letterSpacing: 1,
  },
});

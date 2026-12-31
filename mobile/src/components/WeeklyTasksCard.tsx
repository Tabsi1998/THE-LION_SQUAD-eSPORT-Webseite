import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useRef, useState } from "react";
import { Animated, StyleSheet, View } from "react-native";
import Svg, { Circle } from "react-native-svg";
import { Card } from "./Card";
import { CountUp } from "./motion/CountUp";
import { useReduceMotion } from "./motion/useReduceMotion";
import { Body, Label, Muted } from "./Text";
import { api } from "../lib/api";
import { motionEasing } from "../lib/motion";
import {
  RING_RADIUS, RING_SIZE, justAwardedXp, progressLabel, ringSegments, summaryLine, taskXp, weekRange,
  type WeeklyTask, type WeeklyTasksView,
} from "../lib/weeklyTasks";
import { colors } from "../theme";

// Wochen-Aufgaben (#1669) auf „Start“ und im Profil - wie im Web: drei Aufgaben der Wiener Woche mit Ring, Haken und
// Extra-XP. Ruhig: die erreichten Bögen blenden sanft ein, nur ein frischer Abschluss (`just_awarded`) setzt den Haken
// mit Bewegung und zählt die Extra-XP hoch. Nur Deckkraft und Größe, mit „Bewegung reduzieren“ steht alles sofort da.
// Ohne Antwort (Fehler, alte Website) bleibt der Platz leer.

const FADE_MS = 420;

function Ring({ task, reduce }: { task: WeeklyTask; reduce: boolean }) {
  const segments = ringSegments(task.progress, task.target);
  const fill = useRef(new Animated.Value(reduce ? 1 : 0)).current;
  const check = useRef(new Animated.Value(reduce || !task.just_awarded ? 1 : 0)).current;
  useEffect(() => {
    if (reduce) {
      fill.setValue(1);
      check.setValue(1);
      return undefined;
    }
    const run = Animated.sequence([
      Animated.timing(fill, { toValue: 1, duration: FADE_MS, easing: motionEasing, useNativeDriver: true }),
      Animated.timing(check, { toValue: 1, duration: FADE_MS, easing: motionEasing, useNativeDriver: true }),
    ]);
    run.start();
    return () => run.stop();
  }, [fill, check, reduce]);
  const center = RING_SIZE / 2;
  const arcs = (filled: boolean) => segments.filter((segment) => !filled || segment.filled).map((segment) => (
    <Circle
      key={segment.key}
      cx={center}
      cy={center}
      r={RING_RADIUS}
      fill="none"
      stroke={filled ? (task.done ? colors.success : colors.gold) : "rgba(255,255,255,0.14)"}
      strokeWidth={4}
      strokeDasharray={segment.dash}
      strokeLinecap="butt"
      transform={`rotate(${segment.rotate} ${center} ${center})`}
    />
  ));
  return (
    <View style={styles.ring} testID={`weekly-task-ring-${task.id}`} accessible={false}>
      <Svg width={RING_SIZE} height={RING_SIZE}>{arcs(false)}</Svg>
      <Animated.View style={[StyleSheet.absoluteFill, { opacity: fill }]} testID={`weekly-task-fill-${task.id}`}>
        <Svg width={RING_SIZE} height={RING_SIZE}>{arcs(true)}</Svg>
      </Animated.View>
      {task.done ? (
        <Animated.View
          style={[StyleSheet.absoluteFill, styles.check, {
            opacity: check,
            transform: [{ scale: check.interpolate({ inputRange: [0, 1], outputRange: [0.6, 1] }) }],
          }]}
          testID={`weekly-task-check-${task.id}`}
        >
          <Ionicons name="checkmark" size={20} color={colors.success} />
        </Animated.View>
      ) : null}
    </View>
  );
}

export function WeeklyTasksCardView({ view }: { view: WeeklyTasksView }) {
  const reduce = useReduceMotion();
  const earned = Number(view.bonus_earned || 0);
  const fresh = justAwardedXp(view) > 0;
  return (
    <Card style={styles.card} testID="weekly-tasks">
      <View style={styles.head} testID="weekly-tasks-head">
        <Label style={styles.eyebrow}>Wochen-Aufgaben</Label>
        <Muted style={styles.range} testID="weekly-tasks-range">{weekRange(view.starts, view.ends)}</Muted>
      </View>
      <Body testID="weekly-tasks-summary">{summaryLine(view)}</Body>
      {view.tasks.map((task) => (
        <View
          key={task.id}
          style={styles.row}
          testID={`weekly-task-${task.id}`}
          accessible
          accessibilityLabel={`${task.title}: ${task.done ? "geschafft" : progressLabel(task)}, ${taskXp(task)} Extra-XP`}
        >
          <Ring task={task} reduce={reduce} />
          <View style={styles.text}>
            <Body style={styles.title}>{task.title}</Body>
            {task.description ? <Muted>{task.description}</Muted> : null}
            <Muted>{progressLabel(task)}</Muted>
          </View>
          <Muted style={[styles.bonus, task.awarded ? styles.ok : null]} testID={`weekly-task-bonus-${task.id}`}>
            {`${task.awarded ? "✓ " : ""}+${taskXp(task)} XP`}
          </Muted>
        </View>
      ))}
      {earned > 0 ? (
        <View style={styles.earned} testID="weekly-tasks-earned">
          <Muted style={styles.ok}>+</Muted>
          <CountUp value={earned} play={fresh} flash={false} tone="ok" variant="muted" style={styles.ok} testID="weekly-tasks-earned-count" />
          <Muted style={styles.ok}> XP im Löwen-Rang</Muted>
        </View>
      ) : null}
    </Card>
  );
}

/** Lädt die eigenen Aufgaben der Woche. `onAwarded` meldet frisch gutgeschriebene Extra-XP - der Rang lädt dann nach.
 * Ändert sich `reloadKey` (die Seite hat nachgeladen, etwa nach einem bestätigten Ergebnis), lädt die Karte mit. */
export function WeeklyTasksCard({ onAwarded, reloadKey = 0 }: { onAwarded?: (xp: number) => void; reloadKey?: number }) {
  const [view, setView] = useState<WeeklyTasksView | null>(null);
  const awarded = useRef(onAwarded);
  awarded.current = onAwarded;
  useEffect(() => {
    let alive = true;
    // Über ein Promise: auch ein fehlender Abruf heißt nur „nichts zeigen“.
    Promise.resolve()
      .then(() => api.get<WeeklyTasksView>("/me/weekly-tasks"))
      .then((response) => {
        if (!alive) return;
        const next = response?.data?.tasks ? response.data : null;
        setView(next);
        const fresh = justAwardedXp(next);
        if (fresh > 0) awarded.current?.(fresh);
      })
      .catch(() => {}); // Fehler: der letzte Stand bleibt stehen (beim ersten Laden: nichts).
    return () => { alive = false; };
  }, [reloadKey]);
  if (!view || !view.tasks.length) return null;
  return <WeeklyTasksCardView view={view} />;
}

const styles = StyleSheet.create({
  card: { gap: 10 },
  // Umbrechen statt hinausragen: über den Jahreswechsel ist der Zeitraum lang („Mo 28. Dezember 2026 – So 3. Jänner 2027“).
  head: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "baseline", columnGap: 8, rowGap: 2 },
  range: { flexShrink: 1 },
  eyebrow: { color: colors.gold },
  row: { flexDirection: "row", alignItems: "center", gap: 12 },
  ring: { width: RING_SIZE, height: RING_SIZE },
  check: { alignItems: "center", justifyContent: "center" },
  text: { flex: 1, gap: 2 },
  title: { fontWeight: "700" },
  bonus: { fontVariant: ["tabular-nums"] },
  ok: { color: colors.success },
  earned: { flexDirection: "row", alignItems: "baseline" },
});

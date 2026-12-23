import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useRef } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withTiming } from "react-native-reanimated";
import { currentLabel, currentPlace, nextMatchText } from "../../lib/leagueCurrent";
import { ZONE_COLORS } from "../../lib/leagueTeam";
import { rankShift, taskDetail, taskLabel, type MyLeagueRow, type MyLeagueTask } from "../../lib/myLeagues";
import { colors, motion, roles } from "../../theme";
import { Card } from "../Card";
import { InternalTag } from "../InternalTag";
import { useReduceMotion } from "../motion";
import { Body, Muted } from "../Text";
import { CrestBadge } from "./LeagueCrest";

// Meine Ligen (#1643): eine Karte je laufender Staffel - Wappen, Liga N · Staffel, Co-Team, Platz und Zone, nächstes Spiel und darunter
// die offenen Aufgaben der eigenen Seite (Termin, Ergebnis, Veto, Ready-Check). Ein Platzwechsel gleitet ruhig an seinen Ort
// (nur Verschieben und Deckkraft); mit „Bewegung reduzieren“ steht der neue Platz sofort da.

const ease = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

function PlaceText({ rank, text, testID }: { rank?: number | null; text: string; testID?: string }) {
  const reduce = useReduceMotion();
  const previous = useRef(rank);
  const offset = useSharedValue(0);
  useEffect(() => {
    const shift = rankShift(previous.current, rank);
    previous.current = rank;
    if (!shift || reduce) return;
    // Besser geworden: der Platz kommt von unten herauf, schlechter: von oben herab.
    offset.value = -shift;
    offset.value = withTiming(0, { duration: motion.slow, easing: ease });
  }, [rank, reduce, offset]);
  const animated = useAnimatedStyle(() => ({ opacity: 1 - Math.abs(offset.value) * 0.6, transform: [{ translateY: offset.value * 10 }] }));
  return (
    <Animated.View style={animated}>
      <Text style={styles.place} testID={testID}>{text}</Text>
    </Animated.View>
  );
}

export function MyLeagueCard({ row, onOpenMatch, onOpenLeague }: {
  row: MyLeagueRow;
  onOpenMatch: (matchId: string) => void;
  onOpenLeague?: (row: MyLeagueRow) => void;
}) {
  const id = `my-league-${row.registration_id}`;
  const label = currentLabel(row);
  const name = row.squad_name || row.display_name || "";
  const where = [row.league?.name, row.season?.name].filter(Boolean).join(" · ");
  const place = currentPlace(row);
  const zone = row.zone && row.zone_label ? row.zone_label : "";
  const next = nextMatchText(row.next_match);
  const nextId = (row.next_match as { match_id?: string | null } | null | undefined)?.match_id || null;
  const tasks: MyLeagueTask[] = row.tasks || [];
  return (
    <Card style={styles.card} testID={id}>
      <Pressable
        onPress={onOpenLeague && row.link ? () => onOpenLeague(row) : undefined}
        disabled={!onOpenLeague || !row.link}
        accessibilityRole={row.link ? "link" : undefined}
        accessibilityLabel={`${label}: ${name}${where ? `, ${where}` : ""}, ${place}${zone ? `, ${zone}` : ""}`}
        style={({ pressed }) => [styles.head, pressed && styles.pressed]}
        testID={`${id}-head`}
      >
        <CrestBadge badge={row.badge} size={44} testID={`${id}-badge`} />
        <View style={styles.main}>
          <View style={styles.labelLine}>
            <Text style={styles.label} testID={`${id}-label`}>{label}</Text>
            {row.internal ? <InternalTag testID={`${id}-internal`} /> : null}
            {row.can_act ? <Text style={styles.role} testID={`${id}-captain`}>Verantwortlich</Text> : null}
          </View>
          <Body style={styles.name} testID={`${id}-name`}>{name}</Body>
          {where ? <Muted style={styles.small}>{where}</Muted> : null}
          <View style={styles.facts}>
            <PlaceText rank={row.rank} text={place} testID={`${id}-place`} />
            {zone ? (
              <View style={styles.inline} testID={`${id}-zone`}>
                <View style={[styles.zoneDot, { backgroundColor: ZONE_COLORS[String(row.zone)] || roles.muted }]} />
                <Text style={styles.small}>{zone}</Text>
              </View>
            ) : null}
          </View>
        </View>
        {row.link && onOpenLeague ? <Ionicons name="chevron-forward" size={16} color={roles.muted} /> : null}
      </Pressable>

      {next ? (
        <Pressable
          onPress={nextId ? () => onOpenMatch(nextId) : undefined}
          disabled={!nextId}
          accessibilityRole={nextId ? "button" : undefined}
          accessibilityLabel={`Nächstes Spiel: ${next}`}
          style={({ pressed }) => [styles.line, pressed && styles.pressed]}
          testID={`${id}-next`}
        >
          <Ionicons name="calendar-outline" size={15} color={roles.brand} />
          <View style={styles.main}>
            <Muted style={styles.caption}>Nächstes Spiel</Muted>
            <Text style={styles.lineText}>{next}</Text>
          </View>
          {nextId ? <Ionicons name="chevron-forward" size={16} color={roles.muted} /> : null}
        </Pressable>
      ) : null}

      {tasks.length ? (
        <View style={styles.tasks} testID={`${id}-tasks`}>
          {tasks.map((task, index) => {
            const detail = taskDetail(task);
            const matchId = task.match_id || null;
            return (
              <Pressable
                key={`${task.kind}-${matchId || index}`}
                onPress={matchId ? () => onOpenMatch(matchId) : undefined}
                disabled={!matchId}
                accessibilityRole="button"
                accessibilityLabel={`${taskLabel(task)}${detail ? `, ${detail}` : ""}`}
                style={({ pressed }) => [styles.task, pressed && styles.pressed]}
                testID={`${id}-task-${task.kind}`}
              >
                <View style={styles.taskDot} />
                <View style={styles.main}>
                  <Text style={styles.taskLabel}>{taskLabel(task)}</Text>
                  {detail ? <Text style={styles.small}>{detail}</Text> : null}
                </View>
                <Ionicons name="chevron-forward" size={16} color={roles.muted} />
              </Pressable>
            );
          })}
        </View>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 10 },
  head: { alignItems: "center", flexDirection: "row", gap: 12 },
  pressed: { opacity: 0.7 },
  main: { flex: 1, gap: 2, minWidth: 0 },
  labelLine: { alignItems: "center", columnGap: 8, flexDirection: "row", flexWrap: "wrap", rowGap: 4 },
  label: { color: roles.brand, fontSize: 12, fontWeight: "900" },
  role: { color: colors.gold, fontSize: 12, fontWeight: "800" },
  name: { fontWeight: "800" },
  small: { color: roles.muted, fontSize: 12 },
  caption: { fontSize: 12, fontWeight: "800" },
  facts: { alignItems: "center", columnGap: 12, flexDirection: "row", flexWrap: "wrap", marginTop: 2, rowGap: 2 },
  place: { color: "rgba(255,255,255,0.9)", fontSize: 14, fontVariant: ["tabular-nums"], fontWeight: "700" },
  inline: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: 4 },
  zoneDot: { borderRadius: 4, height: 8, width: 8 },
  line: { alignItems: "center", borderTopColor: colors.border, borderTopWidth: 1, flexDirection: "row", gap: 10, paddingTop: 10 },
  lineText: { color: "rgba(255,255,255,0.9)", fontSize: 13 },
  tasks: { borderTopColor: colors.border, borderTopWidth: 1, gap: 2, paddingTop: 6 },
  task: { alignItems: "center", flexDirection: "row", gap: 10, minHeight: 44, paddingVertical: 6 },
  taskDot: { backgroundColor: colors.gold, borderRadius: 4, height: 8, width: 8 },
  taskLabel: { color: colors.white, fontSize: 14, fontWeight: "700" },
});

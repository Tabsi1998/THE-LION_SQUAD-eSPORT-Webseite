import React, { useCallback, useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withSequence, withTiming } from "react-native-reanimated";
import { Ionicons } from "@expo/vector-icons";
import { Card } from "../Card";
import { Body, Heading, Muted } from "../Text";
import { Glow, useReduceMotion } from "../motion";
import { MatchClock } from "./MatchClock";
import { api } from "../../lib/api";
import { idSegment } from "../../lib/apiIds";
import { myQueueLine, queueWhat, queueWhen, stationWho, stationsNowNext, calledLine, type LiveQueue, type QueueEntry, type QueueLineTone } from "../../lib/liveQueue";
import { vibrateImpact } from "../../lib/vibration";
import { useLiveRefresh } from "../../realtime/LiveChangesProvider";
import { colors, motion, radius, roles } from "../../theme";

// Live vor Ort für Spieler und Zuschauer in der App (#1637, wie LiveQueueStatus und StationNowNext im Web aus #1556):
// oben die eigene Zeile („Du bist als Nächstes an Station 2 · ca. 18:40“, GET /tournaments/<id>/live-queue/me), darunter
// je Station „Jetzt“ und „Als Nächstes“ aus der öffentlichen Warteschlange (GET …/live-queue). Online-Turniere
// (`applies: false`), ohne Station oder wenn der Server die Warteschlange nicht kennt: nichts.
// Ruhig-edel: Wird man aufgerufen, hebt sich die eigene Zeile einmal leicht an (nur transform), leuchtet einmal auf und
// das Handy gibt einen leichten Stoß - nie beim Öffnen. Mit „Bewegung reduzieren“ steht alles still.

type MyQueue = { applies?: boolean; entries?: QueueEntry[] };

const TONE: Record<QueueLineTone, { border: string; background: string; icon: keyof typeof Ionicons.glyphMap; color: string }> = {
  live: { border: "rgba(255,59,48,0.4)", background: "rgba(255,59,48,0.1)", icon: "radio-outline", color: colors.live },
  call: { border: "rgba(35,170,225,0.6)", background: "rgba(35,170,225,0.1)", icon: "notifications", color: roles.brand },
  next: { border: "rgba(35,170,225,0.4)", background: "rgba(35,170,225,0.05)", icon: "time-outline", color: roles.brand },
  later: { border: colors.border, background: "rgba(255,255,255,0.03)", icon: "time-outline", color: colors.muted },
};
const ease = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

export function LiveQueuePlayerCard({ tournamentId, signedIn }: { tournamentId: string; signedIn: boolean }) {
  const [queue, setQueue] = useState<LiveQueue | null>(null);
  const [mine, setMine] = useState<QueueEntry | null>(null);
  const reduce = useReduceMotion();
  const lift = useSharedValue(0);
  const [ready, setReady] = useState(false);
  const lastCall = useRef<string | null | undefined>(undefined);

  const load = useCallback(async () => {
    if (!tournamentId) return;
    const base = `/tournaments/${idSegment(tournamentId)}/live-queue`;
    const [all, own] = await Promise.allSettled([
      api.get<LiveQueue>(base),
      signedIn ? api.get<MyQueue>(`${base}/me`) : Promise.resolve({ data: null as MyQueue | null }),
    ]);
    if (all.status === "fulfilled") {
      const data = all.value?.data;
      setQueue(data && typeof data === "object" && !Array.isArray(data) ? data : null);
    }
    if (own.status === "fulfilled") {
      const data = own.value?.data;
      setMine(data?.applies ? (data.entries || [])[0] || null : null);
    }
    setReady(true);
  }, [signedIn, tournamentId]);

  useEffect(() => { void load(); }, [load]);
  // Die Prognose wandert mit der Zeit - vor Ort zusätzlich jede Minute. Online oder ohne Warteschlange fragt niemand
  // im Takt nach (wie bei Fast Lap), auch der Ersatz-Takt ohne Verbindung nicht.
  const onSite = Boolean(queue?.applies || mine);
  useLiveRefresh(load, ["tournaments", "matches-v2", "stations"], { enabled: onSite, fallbackMs: 30000, pollMs: 60000 });

  // Aufgerufen (#1637): einmal anheben und ein leichter Stoß - beim ersten geladenen Stand nicht. Gemerkt wird der Aufruf
  // selbst (Spiel und Zeitpunkt), nicht nur der Zustand: auch „kein Spiel offen“ → aufgerufen und ein fertiges
  // aufgerufenes Spiel, auf das gleich das nächste aufgerufene folgt, zählen als neuer Aufruf.
  const call = mine?.state === "called" ? `${mine.match_id}:${mine.called_at || ""}` : null;
  useEffect(() => {
    if (!ready) return;
    const before = lastCall.current;
    lastCall.current = call;
    if (before === undefined || !call || before === call) return;
    vibrateImpact();
    if (!reduce) lift.value = withSequence(withTiming(-6, { duration: motion.mid, easing: ease }), withTiming(0, { duration: motion.slow, easing: ease }));
  }, [call, lift, ready, reduce]);
  const lifted = useAnimatedStyle(() => ({ transform: [{ translateY: lift.value }] }));

  const stations = stationsNowNext(queue);
  const line = myQueueLine(mine);
  if (!line && !stations.length) return null;
  const tone = line ? TONE[line.tone] : null;

  return (
    <Card style={styles.card} testID="live-queue-player">
      <Heading>Jetzt / Als Nächstes</Heading>
      {line && tone ? (
        <Animated.View style={[styles.mine, { borderColor: tone.border, backgroundColor: tone.background }, lifted]} accessibilityRole="summary" accessibilityLiveRegion="polite" testID="live-queue-mine" accessibilityLabel={[line.title, line.detail].filter(Boolean).join(", ")}>
          <Glow trigger={mine?.state === "called" ? mine.called_at || mine.match_id : null} tone="brand" peak={0.18} radius={radius.md} testID="live-queue-mine-glow" />
          <Ionicons name={tone.icon} size={20} color={tone.color} />
          <View style={styles.grow}>
            <Body style={styles.strong}>{line.title}</Body>
            {line.detail ? <Muted>{line.detail}</Muted> : null}
          </View>
        </Animated.View>
      ) : null}
      {stations.map((station) => (
        <View key={station.id} style={styles.station} testID={`live-queue-station-${station.id}`}>
          <Body style={styles.strong}>{station.station_text || station.name || "Station"}</Body>
          {station.running ? (
            <View style={styles.block}>
              <Muted style={styles.liveLabel}>Jetzt</Muted>
              <Muted>{queueWhat(station.running)}</Muted>
              <Body style={styles.strong}>{stationWho(station.running)}</Body>
              <MatchClock startedAt={station.running.started_at} durationMinutes={station.running.duration_minutes} pausedAt={station.running.paused_at} pausedSeconds={station.running.paused_seconds} testID={`live-queue-clock-${station.running.match_id}`} />
            </View>
          ) : null}
          {station.next ? (
            <View style={[styles.block, station.running ? styles.blockAfter : null]}>
              <Muted style={station.next.state === "called" ? styles.calledLabel : styles.label}>Als Nächstes</Muted>
              <Muted>{queueWhat(station.next)}</Muted>
              <Body style={styles.strong}>{stationWho(station.next)}</Body>
              {station.next.state === "called" || queueWhen(station.next) ? (
                <Muted style={station.next.state === "called" ? styles.calledText : undefined}>{station.next.state === "called" ? calledLine(station.next) : queueWhen(station.next)}</Muted>
              ) : null}
            </View>
          ) : null}
        </View>
      ))}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: 10,
  },
  mine: {
    alignItems: "flex-start",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  grow: {
    flex: 1,
    minWidth: 0,
  },
  strong: {
    fontWeight: "800",
  },
  station: {
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 8,
    padding: 12,
  },
  block: {
    gap: 2,
  },
  blockAfter: {
    borderColor: colors.border,
    borderTopWidth: 1,
    paddingTop: 8,
  },
  liveLabel: {
    color: colors.live,
    fontWeight: "800",
  },
  label: {
    fontWeight: "800",
  },
  calledLabel: {
    color: roles.brand,
    fontWeight: "800",
  },
  calledText: {
    color: roles.brand,
  },
});

import { Ionicons } from "@expo/vector-icons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { EmptyState, SkeletonList } from "../../components/ListState";
import { Screen } from "../../components/Screen";
import { Body, Heading, Muted, Title } from "../../components/Text";
import { formatAgo } from "../../lib/format";
import { notificationKindLabel } from "../../lib/notificationKinds";
import type { MoreStackParamList } from "../../navigation/types";
import { useNotifications } from "../../notifications/NotificationContext";
import { colors, radius } from "../../theme";

type Props = NativeStackScreenProps<MoreStackParamList, "Notifications">;
type NotificationFilter = "all" | "unread";

export function NotificationsScreen({ navigation }: Props) {
  const { items, load, markAllRead, openNotification } = useNotifications();
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<NotificationFilter>("all");
  // „vor 12 Min.“ altert mit (#1307): bleibt die Liste offen, zeichnet sie sich jede Minute neu.
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60 * 1000);
    return () => clearInterval(timer);
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      await load();
    } finally {
      setLoading(false);
    }
  }, [load]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await load();
    } finally {
      setRefreshing(false);
    }
  }, [load]);

  useEffect(() => {
    const unsubscribe = navigation.addListener("focus", refresh);
    refresh();
    return unsubscribe;
  }, [navigation, refresh]);

  const unread = useMemo(() => items.filter((item) => !item.read).length, [items]);
  const visibleItems = useMemo(
    () => (filter === "unread" ? items.filter((item) => !item.read) : items),
    [filter, items]
  );
  const latestLabel = items[0]?.created_at ? formatAgo(items[0].created_at, { now }) : "Keine Einträge";

  return (
    <Screen padded={false}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl tintColor={colors.cyan} refreshing={refreshing} onRefresh={onRefresh} />}
      >
        <View style={styles.header}>
          <Muted>LionsAPP</Muted>
          <Title>Benachrichtigungen</Title>
          <Muted>{unread ? `${unread} ungelesen` : "Alles gelesen"} · {items.length} gesamt</Muted>
        </View>

        <View style={styles.stats}>
          <StatCard icon="notifications" label="Ungelesen" value={String(unread)} accent={colors.cyan} />
          <StatCard icon="time" label="Letzte Meldung" value={latestLabel} accent={colors.gold} compact />
        </View>

        <View style={styles.filterRow}>
          <FilterButton active={filter === "all"} label="Alle" onPress={() => setFilter("all")} />
          <FilterButton active={filter === "unread"} label="Ungelesen" onPress={() => setFilter("unread")} />
        </View>

        {items.length ? <Button label="Alle als gelesen markieren" onPress={markAllRead} variant="secondary" /> : null}
        {loading ? <SkeletonList count={4} hasImage={false} /> : null}
        {!loading && !items.length ? (
          <EmptyState
            icon="notifications-outline"
            title="Keine Benachrichtigungen"
            detail="Erinnerungen, Erwähnungen, Nachrichten und Match-Updates erscheinen hier. Was ankommt, stellst du unter Einstellungen → Benachrichtigungen ein."
          />
        ) : null}
        {!loading && items.length > 0 && !visibleItems.length ? (
          <EmptyState icon="checkmark-done-outline" title="Alles gelesen" detail="Neue ungelesene Meldungen landen automatisch wieder hier." />
        ) : null}
        {visibleItems.map((item) => (
          <Pressable key={item.id} onPress={() => openNotification(item)} style={({ pressed }) => [pressed && styles.pressed]}>
            <Card style={[styles.note, !item.read && styles.unread]}>
              <View style={styles.noteHead}>
                <Heading style={styles.noteTitle}>{item.title}</Heading>
                {!item.read ? <View style={styles.dot} /> : null}
              </View>
              {item.body ? <Body>{item.body}</Body> : null}
              <View style={styles.meta}>
                {item.kind ? <Muted style={styles.kind}>{notificationKindLabel(item.kind, item.meta)}</Muted> : null}
                {item.created_at ? <Muted>{formatAgo(item.created_at, { now })}</Muted> : null}
                <Muted style={styles.openHint}>Öffnen</Muted>
              </View>
            </Card>
          </Pressable>
        ))}
      </ScrollView>
    </Screen>
  );
}

function StatCard({
  icon,
  label,
  value,
  accent,
  compact = false,
}: {
  icon: keyof typeof Ionicons.glyphMap;
  label: string;
  value: string;
  accent: string;
  compact?: boolean;
}) {
  return (
    <Card style={styles.statCard}>
      <View style={[styles.statIcon, { borderColor: accent }]}>
        <Ionicons name={icon} color={accent} size={18} />
      </View>
      <Muted>{label}</Muted>
      <Heading numberOfLines={compact ? 2 : 1} adjustsFontSizeToFit minimumFontScale={0.7} style={[styles.statValue, compact && styles.statValueCompact]}>
        {value}
      </Heading>
    </Card>
  );
}

function FilterButton({ active, label, onPress }: { active: boolean; label: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
      onPress={onPress}
      style={({ pressed }) => [styles.filterButton, active && styles.filterButtonActive, pressed && styles.pressed]}
    >
      <Body style={[styles.filterLabel, active && styles.filterLabelActive]}>{label}</Body>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: 12,
    padding: 18,
    paddingBottom: 30,
  },
  header: {
    gap: 4,
  },
  stats: {
    flexDirection: "row",
    gap: 10,
  },
  statCard: {
    flex: 1,
    gap: 6,
    minHeight: 116,
  },
  statIcon: {
    alignItems: "center",
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 34,
    justifyContent: "center",
    width: 34,
  },
  statValue: {
    fontSize: 20,
  },
  statValueCompact: {
    fontSize: 15,
    lineHeight: 20,
  },
  filterRow: {
    backgroundColor: colors.cardAlt,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 6,
    padding: 4,
  },
  filterButton: {
    alignItems: "center",
    borderRadius: radius.lg,
    flex: 1,
    justifyContent: "center",
    minHeight: 48,
  },
  filterButtonActive: {
    backgroundColor: colors.cyan,
  },
  filterLabel: {
    color: colors.muted,
    fontSize: 14,
    fontWeight: "900",
  },
  filterLabelActive: {
    color: colors.black,
  },
  note: {
    gap: 8,
  },
  unread: {
    borderColor: "rgba(35,170,225,0.5)",
  },
  noteHead: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10,
  },
  noteTitle: {
    flex: 1,
    fontSize: 17,
  },
  dot: {
    backgroundColor: colors.cyan,
    borderRadius: 5,
    height: 10,
    width: 10,
  },
  meta: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  // Die Art in Worten, normal geschrieben (#1296).
  kind: {
    color: colors.cyan,
    fontWeight: "800",
  },
  openHint: {
    color: colors.gold,
    fontWeight: "900",
    textTransform: "uppercase",
  },
  pressed: {
    opacity: 0.72,
  },
});

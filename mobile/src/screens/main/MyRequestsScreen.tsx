import { Ionicons } from "@expo/vector-icons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useState } from "react";
import { Linking, Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { EmptyState, ErrorState, PartialLoadNotice, SkeletonList, loadProblem, type LoadProblem } from "../../components/ListState";
import { Screen } from "../../components/Screen";
import { Body, Heading, Muted } from "../../components/Text";
import { api } from "../../lib/api";
import { formatDateTime } from "../../lib/format";
import type { AppStackParamList } from "../../navigation/types";
import { colors, radius } from "../../theme";

// Meine Anfragen (#2252): dieselbe Liste wie im Web unter Einstellungen → Rechnungen & Unterlagen → Anfragen - die
// eigenen Anfragen aus dem Kontaktformular und aus `/ticket` im Discord, mit Stand und Verlauf. Ein offenes Ticket im
// Discord öffnet sich über den Knopf.

type Props = NativeStackScreenProps<AppStackParamList, "MyRequests">;

export type OwnRequest = {
  id: string;
  topic_label?: string;
  subject?: string;
  message?: string;
  status?: string;
  created_at?: string;
  replies?: Array<{ text?: string; at?: string; team?: boolean; author?: string }>;
  ticket?: { state?: string; url?: string; claimed_by_name?: string; deleted_at?: string | null } | null;
};

export const REQUEST_STATUS: Record<string, string> = {
  new: "Eingegangen",
  in_progress: "In Bearbeitung",
  answered: "Beantwortet",
  closed: "Geschlossen",
};

export function statusLabel(status?: string): string {
  return REQUEST_STATUS[String(status || "")] || REQUEST_STATUS.new;
}

/** Der Raum im Discord in einem Satz - wie im Web (MyRequestsPage.roomText). */
export function roomText(ticket: OwnRequest["ticket"]): string | null {
  if (!ticket || ticket.deleted_at) return null;
  if (ticket.state === "open") return ticket.claimed_by_name ? `Ticket im Discord – übernommen von ${ticket.claimed_by_name}` : "Ticket im Discord";
  if (ticket.state === "closed") return "Ticket im Discord geschlossen – den Verlauf schickt dir der Bot per Direktnachricht, wenn du sie erlaubst";
  return null;
}

export function MyRequestsScreen(_props: Props) {
  const [items, setItems] = useState<OwnRequest[] | null>(null);
  const [problem, setProblem] = useState<LoadProblem | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get<{ items?: OwnRequest[] }>("/tickets/mine");
      setItems(Array.isArray(data?.items) ? data.items : []);
      setProblem(null);
    } catch (error) {
      // Ein Ladefehler ist keine leere Liste: der alte Stand bleibt, darüber der Hinweis mit „Nochmal versuchen“.
      setProblem(loadProblem(error));
      setItems((current) => current ?? []);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const retry = useCallback(() => {
    void load();
  }, [load]);

  if (!items) {
    return (
      <Screen>
        <SkeletonList count={3} hasImage={false} />
      </Screen>
    );
  }

  return (
    <Screen padded={false}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} tintColor={colors.gold} />}
      >
        <View style={styles.header}>
          <Heading>Meine Anfragen</Heading>
          <Muted>Deine Anfragen an das Team – aus dem Kontaktformular und mit /ticket im Discord. Antworten stehen hier, im Ticket im Discord oder kommen per Mail.</Muted>
        </View>
        {problem && items.length ? <PartialLoadNotice problem={problem} onRetry={retry} testID="my-requests-error" /> : null}
        {problem && !items.length ? <ErrorState problem={problem} onRetry={retry} testID="my-requests-error" /> : null}

        {items.length ? items.map((item) => {
          const room = roomText(item.ticket);
          const url = item.ticket?.state === "open" ? item.ticket?.url || "" : "";
          return (
            <View key={item.id} style={styles.card} testID={`my-request-${item.id}`}>
              <Muted testID={`my-request-status-${item.id}`}>{[statusLabel(item.status), item.topic_label, item.created_at ? formatDateTime(item.created_at) : ""].filter(Boolean).join(" · ")}</Muted>
              {item.subject ? <Body style={styles.title}>{item.subject}</Body> : null}
              {item.message ? <Body>{item.message}</Body> : null}
              {(item.replies || []).map((reply, index) => (
                <View key={`${reply.at}-${index}`} style={styles.reply} testID={`my-request-reply-${item.id}-${index}`}>
                  <Muted>{[reply.team ? reply.author || "Team" : "Du", reply.at ? formatDateTime(reply.at) : ""].filter(Boolean).join(" · ")}</Muted>
                  <Body>{reply.text}</Body>
                </View>
              ))}
              {room ? <Muted testID={`my-request-room-${item.id}`}>{room}</Muted> : null}
              {url ? (
                <Pressable
                  onPress={() => { void Linking.openURL(url).catch(() => undefined); }}
                  accessibilityRole="link"
                  accessibilityLabel="Ticket im Discord öffnen"
                  testID={`my-request-open-${item.id}`}
                  style={({ pressed }) => [styles.open, pressed && styles.pressed]}
                >
                  <Ionicons name="open-outline" color={colors.cyan} size={16} />
                  <Body style={styles.openText}>Im Discord öffnen</Body>
                </Pressable>
              ) : null}
            </View>
          );
        }) : problem ? null : (
          <View testID="my-requests-empty">
            <EmptyState title="Noch keine Anfragen" detail="Eine Frage an das Team? Schreib uns über das Kontaktformular auf der Website oder mit /ticket im Discord." />
          </View>
        )}
      </ScrollView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { gap: 12, padding: 18, paddingBottom: 32 },
  header: { gap: 6 },
  card: { backgroundColor: colors.surface, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 6, padding: 12 },
  title: { fontWeight: "900" },
  reply: { borderLeftColor: colors.border, borderLeftWidth: 2, gap: 2, paddingLeft: 10 },
  open: { alignItems: "center", alignSelf: "flex-start", flexDirection: "row", gap: 6, minHeight: 44 },
  openText: { color: colors.cyan, fontWeight: "700" },
  pressed: { opacity: 0.72 },
});

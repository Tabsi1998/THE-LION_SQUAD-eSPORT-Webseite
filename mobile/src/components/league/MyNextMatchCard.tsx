import { Ionicons } from "@expo/vector-icons";
import React, { useCallback, useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { api } from "../../lib/api";
import { nextMatchLine, normalizeMyLeagues, openTaskCount, type MyLeaguesData } from "../../lib/myLeagues";
import { useLiveRefresh } from "../../realtime/LiveChangesProvider";
import { colors, roles } from "../../theme";
import { Button } from "../Button";
import { Card } from "../Card";
import { Heading, Muted } from "../Text";
import { CrestBadge } from "./LeagueCrest";

// „Mein nächstes Spiel“ auf Home (#1643): das früheste angesetzte Liga-Spiel über alle eigenen Ligen und wie viele Aufgaben offen
// sind - mit dem Weg zu „Meine Ligen“. Ohne laufende Liga (oder bei einem älteren Server) steht hier nichts.

export function MyNextMatchCard({ onOpen, onOpenMatch }: { onOpen: () => void; onOpenMatch: (id: string) => void }) {
  const [data, setData] = useState<MyLeaguesData | null>(null);
  const load = useCallback(async () => {
    try {
      const response = await api.get("/mobile/leagues");
      setData(normalizeMyLeagues(response.data));
    } catch {
      // Ein Fehler hier blendet nur die Karte aus - Home bleibt nutzbar.
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  useLiveRefresh(load, ["matches"]);

  if (!data?.leagues.length) return null;
  const next = data.next_match;
  const line = nextMatchLine(next);
  const tasks = openTaskCount(data.leagues);
  const matchId = next?.match_id || null;
  return (
    <Card style={styles.card} testID="my-next-match-card">
      <View style={styles.titleRow}>
        <Ionicons name="trophy-outline" size={18} color={roles.brand} />
        <Heading>Mein nächstes Spiel</Heading>
      </View>
      {line ? (
        <Pressable
          onPress={matchId ? () => onOpenMatch(matchId) : undefined}
          disabled={!matchId}
          accessibilityRole={matchId ? "button" : undefined}
          accessibilityLabel={`Mein nächstes Spiel: ${line}`}
          style={({ pressed }) => [styles.row, pressed && styles.pressed]}
          testID="my-next-match"
        >
          <CrestBadge badge={next?.badge} size={34} />
          <Text style={styles.line} testID="my-next-match-line">{line}</Text>
          {matchId ? <Ionicons name="chevron-forward" size={16} color={roles.muted} /> : null}
        </Pressable>
      ) : <Muted testID="my-next-match-none">Noch kein Termin angesetzt.</Muted>}
      {tasks ? (
        <Text style={styles.tasks} testID="my-next-match-tasks">
          {tasks === 1 ? "1 offene Aufgabe in deinen Ligen" : `${tasks} offene Aufgaben in deinen Ligen`}
        </Text>
      ) : null}
      <Button label="Meine Ligen" variant="secondary" onPress={onOpen} testID="my-next-match-open" />
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 10 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
  row: { alignItems: "center", flexDirection: "row", gap: 10 },
  pressed: { opacity: 0.7 },
  line: { color: colors.white, flex: 1, fontSize: 14, fontWeight: "700" },
  tasks: { color: colors.gold, fontSize: 13, fontWeight: "700" },
});

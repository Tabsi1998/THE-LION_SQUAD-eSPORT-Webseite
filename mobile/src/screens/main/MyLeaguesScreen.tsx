import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useState } from "react";
import { RefreshControl, ScrollView, StyleSheet, useWindowDimensions } from "react-native";
import { MyLeagueCard } from "../../components/league/MyLeagueCard";
import { EmptyState, SkeletonList } from "../../components/ListState";
import { StaggerIn } from "../../components/motion";
import { Screen } from "../../components/Screen";
import { Muted } from "../../components/Text";
import { api } from "../../lib/api";
import { EMPTY_MY_LEAGUES, normalizeMyLeagues, openTaskCount, type MyLeaguesData } from "../../lib/myLeagues";
import { openLink } from "../../lib/openLink";
import { openTab } from "../../navigation/rootNavigation";
import type { AppStackParamList } from "../../navigation/types";
import { useLiveRefresh } from "../../realtime/LiveChangesProvider";
import { colors } from "../../theme";

// Meine Ligen (#1643): alles, was Spieler und Captains in ihren Ligen gerade brauchen - je laufender Staffel eine Karte mit Wappen,
// Platz und Zone, nächstem Spiel und den offenen Aufgaben der eigenen Seite. Mehrere Ligen und Co-Teams stehen untereinander, beste
// Liga N oben (der Server sortiert); auf dem Tablet in zwei Spalten. Die Karten erscheinen gestaffelt, ein Platzwechsel gleitet.
// Live-Änderungen an Spielen und Turnieren laden still nach; Home zeigt daraus „Mein nächstes Spiel“.

type Props = NativeStackScreenProps<AppStackParamList, "MyLeagues">;

const LIVE_RESOURCES = ["matches", "tournaments", "teams"];
const WIDE = 720;

export function MyLeaguesScreen({ navigation }: Props) {
  const [data, setData] = useState<MyLeaguesData>(EMPTY_MY_LEAGUES);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [failed, setFailed] = useState(false);
  const { width } = useWindowDimensions();
  const wide = width >= WIDE;

  const load = useCallback(async () => {
    try {
      const response = await api.get("/mobile/leagues");
      setData(normalizeMyLeagues(response.data));
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  useLiveRefresh(load, LIVE_RESOURCES);

  const tasks = openTaskCount(data.leagues);
  const openMatch = (id: string) => navigation.navigate("MatchDetail", { id });

  return (
    <Screen padded={false}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} tintColor={colors.cyan} />}
        testID="my-leagues"
      >
        {loading ? <SkeletonList count={2} hasImage={false} /> : null}
        {!loading && failed && !data.leagues.length ? <Muted testID="my-leagues-error">Deine Ligen konnten gerade nicht geladen werden.</Muted> : null}
        {!loading && !failed && !data.leagues.length ? (
          <EmptyState
            title="Gerade keine Liga"
            detail="Sobald eines deiner Teams in einer laufenden Liga spielt, siehst du hier Platz, nächstes Spiel und was zu tun ist."
            action={{ label: "Turniere und Ligen ansehen", onPress: () => openTab("TournamentList"), testID: "my-leagues-empty-open" }}
            testID="my-leagues-empty"
          />
        ) : null}
        {data.leagues.length ? (
          <Muted testID="my-leagues-summary">
            {tasks ? `${tasks === 1 ? "1 offene Aufgabe" : `${tasks} offene Aufgaben`} in deinen Ligen.` : "Gerade nichts zu tun – alles erledigt."}
          </Muted>
        ) : null}
        {data.leagues.length ? (
          <StaggerIn style={wide ? styles.grid : styles.list} itemStyle={wide ? styles.half : undefined} testID="my-leagues-list">
            {data.leagues.map((row) => (
              <MyLeagueCard key={row.registration_id} row={row} onOpenMatch={openMatch} onOpenLeague={(item) => { if (item.link) openLink(item.link); }} />
            ))}
          </StaggerIn>
        ) : null}
      </ScrollView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { gap: 14, padding: 18, paddingBottom: 32 },
  list: { gap: 14 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 14 },
  half: { flexBasis: "48%", flexGrow: 1 },
});

import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";
import { api } from "../../lib/api";
import { applyApiPath, type ApplyView } from "../../lib/leagueApply";
import { openSeasons, teamCanApply, type HomeLeagueRow, type OpenSeason } from "../../lib/leagueOpenSeasons";
import { afterStartLine, windowLine } from "../../lib/leagueTeam";
import { roles } from "../../theme";
import { Button } from "../Button";
import { Card } from "../Card";
import { StaggerIn } from "../motion";
import { Body, Heading, Muted } from "../Text";

// „Offene Anmeldungen“ an der Teamseite (#2590; Web: LeagueApplicationPanel.jsx auf der Ligaseite): Die App hat keine Ligaseite, also
// stehen hier die Seasons mit offenem Fenster, in die sich ein Co-Team dieses Teams anmelden kann (Captain, Vertreter - der Server sagt
// es mit `can_apply`). „Mit Co-Team anmelden“ führt zu den vier Schritten. Kommt nichts oder schlägt ein Abruf fehl: kein Block.

const MAX_SEASONS = 5;

export function TeamOpenApplicationsCard({ teamId, squadIds, enabled, onApply, testID = "team-open-applications" }: {
  teamId: string;
  squadIds: Array<string | null | undefined>;
  enabled: boolean;
  onApply: (target: { league: string; season: string }) => void;
  testID?: string;
}) {
  const [rows, setRows] = useState<OpenSeason[]>([]);
  const squadKey = squadIds.filter(Boolean).join(",");
  useEffect(() => {
    setRows([]);
    if (!enabled || !teamId || !squadKey) return undefined;
    let active = true;
    (async () => {
      try {
        const { data } = await api.get<{ leagues?: HomeLeagueRow[] }>("/home");
        const open = openSeasons(data?.leagues).slice(0, MAX_SEASONS);
        const ids = squadKey.split(",");
        const checked = await Promise.all(open.map(async (season) => {
          try {
            const { data: view } = await api.get<ApplyView>(applyApiPath(season.target.league, season.target.season));
            return teamCanApply(view, teamId, ids) ? season : null;
          } catch {
            return null;
          }
        }));
        if (active) setRows(checked.filter((season): season is OpenSeason => Boolean(season)));
      } catch {
        /* ein Teil der Teamseite - kommt er nicht, steht er nicht da */
      }
    })();
    return () => { active = false; };
  }, [enabled, squadKey, teamId]);
  if (!enabled || !rows.length) return null;
  return (
    <StaggerIn>
      <Card style={styles.card} testID={testID}>
        <View style={styles.titleRow}>
          <Ionicons name="clipboard-outline" size={18} color={roles.brand} />
          <Heading accessibilityRole="header">Offene Anmeldungen</Heading>
        </View>
        {rows.map(({ row, target }) => {
          const window = windowLine(row.application);
          const after = afterStartLine(row.application);
          return (
            <View key={row.id} style={styles.row} testID={`${testID}-row-${row.id}`}>
              <Body style={styles.title}>{row.title}</Body>
              {window ? <Muted testID={`${testID}-window-${row.id}`}>{window}</Muted> : null}
              {after ? <Muted>{after}</Muted> : null}
              <Button compact icon="clipboard-outline" label="Mit Co-Team anmelden" onPress={() => onApply(target)} testID={`${testID}-apply-${row.id}`} />
            </View>
          );
        })}
      </Card>
    </StaggerIn>
  );
}

const styles = StyleSheet.create({
  card: { gap: 12 },
  row: { gap: 4 },
  title: { fontWeight: "800" },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
});

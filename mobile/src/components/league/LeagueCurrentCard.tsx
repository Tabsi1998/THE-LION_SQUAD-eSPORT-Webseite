import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { currentLabel, currentPlace, nextMatchText, type LeagueCurrentRow } from "../../lib/leagueCurrent";
import { ZONE_COLORS } from "../../lib/leagueTeam";
import { openLink } from "../../lib/openLink";
import { colors, roles } from "../../theme";
import { Card } from "../Card";
import { InternalTag } from "../InternalTag";
import { StaggerIn } from "../motion";
import { Body, Heading, Muted } from "../Text";
import { CrestBadge } from "./LeagueCrest";

// Aktuelle Ligen (#2590, Web: components/tls/league/LeagueCurrent.jsx, #1630): je Co-Team in einer laufenden Staffel eine Zeile mit
// Liga-Wappen, Liga N · Staffel, Name, Liga · Season, Platz von N, Zone und nächstem Spiel - im Personenprofil („Aktuelle Ligen“) und
// auf der Teamseite („Liga“). Der Server sortiert (beste Liga N oben) und entscheidet, was der Betrachter sieht; `internal` trägt das
// Etikett „Vereinsintern“. Antippen öffnet die Ligaseite bzw. das Staffel-Turnier.

const defaultName = (row: LeagueCurrentRow) => row.squad_name || row.display_name || "";

export function LeagueCurrentCard({ rows, title = "Aktuelle Ligen", nameOf = defaultName, testID = "league-current" }: {
  rows?: LeagueCurrentRow[] | null;
  title?: string;
  nameOf?: (row: LeagueCurrentRow) => string | null | undefined;
  testID?: string;
}) {
  if (!rows?.length) return null;
  return (
    <Card style={styles.card} testID={testID}>
      <View style={styles.titleRow}>
        <Ionicons name="list-outline" size={18} color={roles.brand} />
        <Heading>{title}</Heading>
      </View>
      <StaggerIn style={styles.list}>
        {rows.map((row) => {
          const id = `${testID}-${row.registration_id}`;
          const label = currentLabel(row);
          const name = nameOf(row) || "";
          const where = [row.league?.name, row.season?.name].filter(Boolean).join(" · ");
          const place = currentPlace(row);
          const zone = row.zone && row.zone_label ? row.zone_label : "";
          const next = nextMatchText(row.next_match);
          const speech = `${label}: ${name}${where ? `, ${where}` : ""}, ${place}${zone ? `, ${zone}` : ""}${next ? `, Nächstes Spiel: ${next}` : ""}`;
          return (
            <Pressable
              key={row.registration_id}
              onPress={row.link ? () => { openLink(row.link as string); } : undefined}
              disabled={!row.link}
              accessibilityRole={row.link ? "link" : undefined}
              accessibilityLabel={speech}
              style={({ pressed }) => [styles.row, pressed && styles.pressed]}
              testID={id}
            >
              <CrestBadge badge={row.badge} size={30} testID={`${id}-badge`} />
              <View style={styles.main}>
                <View style={styles.labelLine}>
                  <Text style={styles.label} testID={`${id}-label`} maxFontSizeMultiplier={1.4}>{label}</Text>
                  {row.internal ? <InternalTag testID={`${id}-internal`} /> : null}
                </View>
                <Body style={styles.name} testID={`${id}-name`}>{name}</Body>
                {where ? <Muted style={styles.small}>{where}</Muted> : null}
                <View style={styles.facts}>
                  <Text style={styles.place} testID={`${id}-place`}>{place}</Text>
                  {zone ? (
                    <View style={styles.inline} testID={`${id}-zone`}>
                      <View style={[styles.zoneDot, { backgroundColor: ZONE_COLORS[String(row.zone)] || roles.muted }]} />
                      <Text style={styles.small}>{zone}</Text>
                    </View>
                  ) : null}
                  {next ? (
                    <View style={styles.inline} testID={`${id}-next`}>
                      <Ionicons name="calendar-outline" size={13} color={roles.muted} />
                      <Text style={[styles.small, styles.shrink]}>{next}</Text>
                    </View>
                  ) : null}
                </View>
              </View>
              {row.link ? <Ionicons name="chevron-forward" size={16} color={roles.muted} /> : null}
            </Pressable>
          );
        })}
      </StaggerIn>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 10 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
  list: { gap: 0 },
  row: { alignItems: "center", borderTopColor: colors.border, borderTopWidth: 1, flexDirection: "row", gap: 10, paddingVertical: 10 },
  pressed: { opacity: 0.7 },
  main: { flex: 1, gap: 2, minWidth: 0 },
  labelLine: { alignItems: "center", columnGap: 8, flexDirection: "row", flexWrap: "wrap", rowGap: 4 },
  label: { color: roles.brand, fontSize: 12, fontWeight: "900", letterSpacing: 0.6, textTransform: "uppercase" },
  name: { fontWeight: "800" },
  small: { color: roles.muted, fontSize: 12 },
  facts: { columnGap: 12, flexDirection: "row", flexWrap: "wrap", marginTop: 2, rowGap: 2 },
  place: { color: "rgba(255,255,255,0.85)", fontSize: 13, fontVariant: ["tabular-nums"] },
  inline: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: 4 },
  shrink: { flexShrink: 1 },
  zoneDot: { borderRadius: 4, height: 8, width: 8 },
});

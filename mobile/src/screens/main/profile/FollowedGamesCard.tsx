import React from "react";
import { StyleSheet, View } from "react-native";
import { Card } from "../../../components/Card";
import { FilterChip } from "../../../components/references/parts";
import { Body, Muted } from "../../../components/Text";
import { followableGames, toggleFollowed } from "../../../lib/followedGames";
import type { GameChoice } from "../../../lib/gameLabels";
import { profileStyles } from "./parts";

// Neue Turniere (#3298): „Benachrichtige mich bei neuen Turnieren für …“ wie im Web (Profil → Gaming). Ein Tipp wählt oder
// wählt ab; gespeichert wird über die Warteschlange der Einstellungen. Ohne Spielekatalog (Netz, älterer Server) steht nichts da.

export function FollowedGamesCard({ games, value, onChange }: { games: GameChoice[] | null; value: string[]; onChange: (next: string[]) => void }) {
  const options = followableGames(games, value);
  if (!options.length) return null;
  return (
    <Card style={styles.card} testID="settings-followed-games">
      <Body style={profileStyles.strong} accessibilityRole="header">Neue Turniere</Body>
      <Muted>Benachrichtige mich bei neuen Turnieren für …</Muted>
      <View style={styles.chips}>
        {options.map((option) => (
          <FilterChip
            key={option.value}
            label={option.label}
            selected={value.includes(option.value)}
            onPress={() => onChange(toggleFollowed(value, option.value))}
            testID={`settings-followed-game-${option.value}`}
          />
        ))}
      </View>
      <Muted testID="settings-followed-games-hint">
        {value.length
          ? "Öffnet für eines davon eine Anmeldung, sagen wir dir Bescheid – wie, stellst du oben unter „Neue Turniere“ ein."
          : "Wähl deine Spiele – dann sagen wir dir Bescheid, sobald dafür eine Anmeldung öffnet."}
      </Muted>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 10 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
});

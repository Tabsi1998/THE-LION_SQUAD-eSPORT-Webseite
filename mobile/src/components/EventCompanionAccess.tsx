import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { StyleSheet, View } from "react-native";
import { COMPANION_STATUS_TEXT } from "../lib/eventCompanions";
import type { EventCompanionAccess as Access } from "../types";
import { colors, radius } from "../theme";
import { Body, Muted } from "./Text";

// Die Sicht einer Begleitperson (#2615) in der App - wie im Web (components/tls/EventCompanionAccess.jsx): Wer mit dem
// verknüpften Konto kommt, liest hier, mit wem sie dabei ist - nur den eigenen Eintrag, nie die anderen Begleitungen.
// Den persönlichen Link selbst öffnet die Website (dort wird er auch verknüpft); die App kennt die Begleitung über das Konto.

export function EventCompanionAccess({ access }: { access?: Access | null }) {
  if (!access) return null;
  return (
    <View style={styles.box} testID="event-companion-access">
      <View style={styles.head} testID="event-companion-status">
        <Ionicons name="checkmark-circle-outline" size={16} color={colors.success} />
        <Muted style={styles.status}>{COMPANION_STATUS_TEXT[access.status || ""] || "Du bist als Begleitung eingetragen"}</Muted>
      </View>
      <Body testID="event-companion-name">
        Eingetragen als <Body style={styles.strong}>{access.name}</Body>{access.registrant_name ? ` · mit ${access.registrant_name}` : ""}
      </Body>
      <Muted>
        {access.account_linked
          ? "Dein Konto ist verknüpft. Abstimmen geht hier, solange die Abstimmung für Begleitpersonen offen ist."
          : "Dein persönlicher Link gilt nur für dich und nur für dieses Event. Gib ihn nicht weiter."}
      </Muted>
      {!access.account_linked ? (
        <Muted testID="event-companion-vote-hint">Zum Abstimmen melde dich an und verknüpfe deinen Link mit deinem Konto.</Muted>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { backgroundColor: "rgba(31,208,142,0.1)", borderColor: "rgba(31,208,142,0.3)", borderRadius: radius.lg, borderWidth: 1, gap: 6, padding: 12 },
  head: { alignItems: "center", flexDirection: "row", gap: 6 },
  status: { color: colors.success, fontSize: 12, fontWeight: "900", letterSpacing: 0.6, textTransform: "uppercase" },
  strong: { fontWeight: "900" },
});

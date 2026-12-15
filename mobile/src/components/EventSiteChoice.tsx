import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { StyleSheet, View } from "react-native";
import { activeSites, offersSiteChoice, siteLabel, siteTimeLine, toggleSite } from "../lib/eventSites";
import type { EventLocation } from "../types";
import { colors, radius, typeScale } from "../theme";
import { Press, selectFeedback } from "./motion";
import { Body, Muted } from "./Text";

// „Wo bist du dabei?“ (#2636) in der App - wie im Web (components/tls/EventSiteChoice.jsx): Die Anmeldung gilt für das
// ganze Event; wer will, nimmt einzelne Standorte ab. Begleitpersonen folgen der Auswahl. Über die Pläne eines Standorts
// stimmt nur ab, wer dort dabei ist. Ein Standort bleibt immer gewählt. Nur bei mindestens zwei Standorten, die
// stattfinden - sonst gibt es nichts zu wählen.

export function EventSiteChoice({ sites, skipped = [], onChange, disabled = false, testID = "event-site-choice" }: {
  sites: EventLocation[] | null | undefined;
  skipped?: string[];
  onChange: (next: string[]) => void;
  disabled?: boolean;
  testID?: string;
}) {
  if (!offersSiteChoice(sites)) return null;
  const list = activeSites(sites).filter((site) => site.key);
  const out = new Set(skipped);
  const chosen = list.filter((site) => !out.has(String(site.key)));
  return (
    <View style={styles.box} testID={testID} accessibilityRole="none">
      <Muted style={styles.legend}>Wo bist du dabei?</Muted>
      <Muted>Die Anmeldung gilt für das ganze Event. Kommst du nur zu einem Teil, nimm den Haken weg – deine Begleitung zählt mit dir.</Muted>
      {list.map((site, index) => {
        const key = String(site.key);
        const on = !out.has(key);
        // Mindestens einer bleibt: der letzte gewählte Standort lässt sich nicht abwählen.
        const last = on && chosen.length === 1;
        const time = siteTimeLine(site);
        return (
          <Press
            key={key}
            disabled={disabled || last}
            onPress={() => {
              const next = toggleSite(sites, skipped, key, !on);
              if (!next) return;
              selectFeedback();
              onChange(next);
            }}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: on, disabled: disabled || last }}
            accessibilityLabel={`${siteLabel(site, index)}${time ? `, ${time}` : ""}`}
            accessibilityHint={last ? "Ein Standort bleibt immer gewählt." : undefined}
            style={[styles.row, last && styles.rowLast]}
            testID={`${testID}-${key}`}
          >
            <View style={[styles.checkbox, on && styles.checkboxOn]}>
              {on ? <Ionicons name="checkmark" size={14} color={colors.black} /> : null}
            </View>
            <Body style={styles.flex}>
              <Body style={styles.strong}>{siteLabel(site, index)}</Body>
              {time ? <Muted> · {time}</Muted> : null}
            </Body>
          </Press>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 6, padding: 12 },
  legend: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 1, textTransform: "uppercase" },
  row: { alignItems: "center", flexDirection: "row", gap: 10, minHeight: 44 },
  rowLast: { opacity: 0.7 },
  checkbox: { alignItems: "center", backgroundColor: colors.black, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, height: 22, justifyContent: "center", width: 22 },
  checkboxOn: { backgroundColor: colors.cyan, borderColor: colors.cyan },
  flex: { flex: 1, minWidth: 0 },
  strong: { fontWeight: "900" },
});

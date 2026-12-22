import { Ionicons } from "@expo/vector-icons";
import { useFocusEffect } from "@react-navigation/native";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { AppState, Linking, StyleSheet, View } from "react-native";
import { api } from "../lib/api";
import { platformLinkUrl } from "../lib/platformLinks";
import { colors, radius } from "../theme";
import { Button } from "./Button";
import { Body, Muted } from "./Text";

// „Discord verknüpfen“ in Mein Bereich (#2240) - wie im Web: nur solange das Konto kein Discord verknüpft hat und die Website
// Discord anbietet; das sagt der Server (`/me/discord-link-hint`). Verknüpft wird auf der Website (lib/platformLinks.ts);
// zurück in der App fragt die Karte neu und ist dann weg. Ausblenden merkt der Server für 30 Tage, in Web und App gleich.
// Eben verknüpft, kommt statt der Karte einmal die Bestätigung (`confirm`), was jetzt im Discord passiert.
export function DiscordLinkHint() {
  const [mode, setMode] = useState<"" | "hint" | "confirm">("");
  const run = useRef(0);
  const linking = useRef(false);

  const load = useCallback(() => {
    const nr = ++run.current;
    api.get<{ show?: boolean; confirm?: boolean }>("/me/discord-link-hint")
      .then(({ data }) => { if (nr === run.current) setMode(data?.confirm ? "confirm" : data?.show ? "hint" : ""); })
      .catch(() => {});
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));
  useEffect(() => {
    const subscription = AppState.addEventListener("change", (next) => {
      if (next !== "active" || !linking.current) return;
      linking.current = false;
      load();
    });
    return () => subscription?.remove?.();
  }, [load]);

  if (!mode) return null;

  const link = () => {
    linking.current = true;
    Linking.openURL(platformLinkUrl("discord")).catch(() => {});
  };
  const dismiss = () => {
    run.current += 1;
    setMode("");
    // Geht das Merken schief, steht die Karte beim nächsten Besuch eben noch einmal da.
    api.post("/me/discord-link-hint/close").catch(() => {});
  };

  if (mode === "confirm") {
    return (
      <View style={[styles.card, styles.confirm]} testID="discord-link-confirm">
        <View style={styles.head}>
          <Ionicons name="checkmark-circle" size={22} color={colors.success} />
          <Body style={styles.title} accessibilityRole="header">Discord ist verknüpft</Body>
        </View>
        <Muted>
          Vergibt der Server Rang-Rollen, bekommst du deine in den nächsten Minuten. Ab jetzt zählen deine Nachrichten für Erfolge und XP, und
          zu Turnieren und Events meldest du dich direkt im Discord an.
        </Muted>
        <View style={styles.actions}>
          <Button compact variant="quiet" label="Ausblenden" onPress={dismiss} testID="discord-link-confirm-close" />
        </View>
      </View>
    );
  }

  return (
    <View style={styles.card} testID="discord-link-hint">
      <View style={styles.head}>
        <Ionicons name="logo-discord" size={22} color={colors.cyan} />
        <Body style={styles.title} accessibilityRole="header">Discord verknüpfen</Body>
      </View>
      <Muted>
        Ein Tipp, und unser Discord kennt dich: deine Rang-Rolle am Server, Erfolge fürs Mitmachen und die Anmeldung zu Turnieren
        und Events direkt im Discord.
      </Muted>
      <View style={styles.actions}>
        <Button compact label="Discord verknüpfen" onPress={link} testID="discord-link-hint-link" />
        <Button compact variant="quiet" label="Für 30 Tage ausblenden" onPress={dismiss} testID="discord-link-hint-close" />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  card: {
    backgroundColor: colors.surface,
    borderColor: "rgba(35,170,225,0.35)",
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 10,
    padding: 14,
  },
  confirm: { borderColor: "rgba(31,208,142,0.4)" },
  head: { alignItems: "center", flexDirection: "row", gap: 10 },
  title: { flex: 1, fontWeight: "900" },
});

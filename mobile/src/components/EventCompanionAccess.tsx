import { Ionicons } from "@expo/vector-icons";
import React, { useState } from "react";
import { StyleSheet, View } from "react-native";
import { api, errorMessage } from "../lib/api";
import { idSegment } from "../lib/apiIds";
import { COMPANION_STATUS_TEXT } from "../lib/eventCompanions";
import type { EventCompanionAccess as Access } from "../types";
import { colors, radius, roles } from "../theme";
import { Button } from "./Button";
import { Body, Muted } from "./Text";

// Die Sicht einer Begleitperson (#2615) in der App - wie im Web (components/tls/EventCompanionAccess.jsx): Wer über den
// persönlichen Link (Android öffnet /events/<slug>?access=… in der App) oder das verknüpfte Konto kommt, liest hier, mit
// wem sie dabei ist - nur den eigenen Eintrag, nie die anderen Begleitungen. Mit Konto lässt sich der Link einmal
// verknüpfen (POST /events/{id}/companion/account?access=…); danach braucht es ihn nicht mehr. Abgestimmt wird nur mit
// verknüpftem Konto. Der Zugang lebt nur als Parameter des Screens im Speicher.

export function EventCompanionAccess({ access, eventId, accessToken = "", signedIn, onSignIn, onChanged }: {
  access?: Access | null;
  eventId: string;
  accessToken?: string;
  signedIn: boolean;
  onSignIn: () => void;
  onChanged?: () => Promise<unknown> | void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  if (!access) return null;

  const claim = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await api.post(`/events/${idSegment(eventId)}/companion/account`, null, accessToken ? { params: { access: accessToken } } : undefined);
      setDone("Dein Konto ist verknüpft – das Event findest du ab jetzt auch ohne Link.");
      await onChanged?.();
    } catch (err) {
      setError(errorMessage(err, "Das Konto konnte nicht verknüpft werden."));
    } finally {
      setBusy(false);
    }
  };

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
      {done ? <Muted style={styles.ok} accessibilityLiveRegion="polite" testID="event-companion-claimed">{done}</Muted> : null}
      {access.can_link_account && accessToken ? (
        <Button variant="secondary" icon="person-add-outline" arrow={false} label="Mit meinem Konto verknüpfen" onPress={() => { void claim(); }} busy={busy}
          style={styles.start} testID="event-companion-claim" />
      ) : !signedIn && !access.account_linked ? (
        <View style={styles.login} testID="event-companion-login">
          <Muted>Du hast ein Konto bei uns? Anmelden und danach hier verknüpfen. Zum Ansehen brauchst du kein Konto.</Muted>
          <Button compact variant="secondary" arrow={false} label="Anmelden" onPress={onSignIn} style={styles.start} testID="event-companion-sign-in" />
        </View>
      ) : null}
      {error ? <Muted style={styles.warn} accessibilityLiveRegion="polite" testID="event-companion-error">{error}</Muted> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { backgroundColor: "rgba(31,208,142,0.1)", borderColor: "rgba(31,208,142,0.3)", borderRadius: radius.lg, borderWidth: 1, gap: 6, padding: 12 },
  head: { alignItems: "center", flexDirection: "row", gap: 6 },
  status: { color: colors.success, fontSize: 12, fontWeight: "900", letterSpacing: 0.6, textTransform: "uppercase" },
  strong: { fontWeight: "900" },
  start: { alignSelf: "flex-start" },
  login: { gap: 8 },
  ok: { color: colors.success, fontWeight: "800" },
  warn: { color: roles.warn, fontWeight: "800" },
});

import { Ionicons } from "@expo/vector-icons";
import * as Clipboard from "expo-clipboard";
import React, { useState } from "react";
import { Alert, Platform, Share, StyleSheet, View } from "react-native";
import { api, errorMessage } from "../lib/api";
import { idSegment } from "../lib/apiIds";
import { companionStateText } from "../lib/eventCompanions";
import { WEB_BASE_URL } from "../lib/siteUrls";
import type { EventCompanion, EventRegistration } from "../types";
import { colors, radius, roles, typeScale } from "../theme";
import { Button } from "./Button";
import { Glow } from "./motion";
import { Body, Muted } from "./Text";

// Deine Begleitpersonen (#2615) im Kasten „Dein Event“ - wie im Web (components/tls/EventCompanionList.jsx): je Person der
// Stand (Link, Mail, Konto) und der persönliche Link. Der Link steht nur einmal da - der Server speichert nur seinen
// Prüfwert; ein neuer ersetzt den alten. Eine Mail an die Begleitung geht nur über „Per Mail schicken“, nie von selbst.
// Hat ein Konto den Link verknüpft, lässt sich das lösen. In der App kommt zum Kopieren das Teilen des Handys dazu.

/** Der Link zum Weitergeben - immer ganz: schickt der Server nur den Pfad, kommt die Adresse der Website davor. */
export function absoluteLink(data?: { absolute_url?: string | null; url?: string | null } | null): string {
  const full = String(data?.absolute_url || "").trim();
  if (full) return full;
  const path = String(data?.url || "").trim();
  if (!path) return "";
  return /^https?:\/\//i.test(path) ? path : `${WEB_BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
}

type Confirm = { title: string; description: string; confirmLabel: string; danger?: boolean };

/** Die Rückfrage als Promise - „Abbrechen“ heißt nein. */
function ask({ title, description, confirmLabel, danger }: Confirm): Promise<boolean> {
  return new Promise((resolve) => {
    Alert.alert(title, description, [
      { text: "Abbrechen", style: "cancel", onPress: () => resolve(false) },
      { text: confirmLabel, style: danger ? "destructive" : "default", onPress: () => resolve(true) },
    ], { cancelable: true, onDismiss: () => resolve(false) });
  });
}

function CompanionRow({ eventId, companion, onChanged }: { eventId: string; companion: EventCompanion; onChanged?: () => Promise<unknown> | void }) {
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Erst beim Aufruf geprüft (#1512): eine kaputte Kennung wird zur Fehlermeldung, nicht zum Absturz des Screens.
  const base = () => `/events/${idSegment(eventId)}/registrations/me/companions/${idSegment(companion.id)}`;

  const make = async (sendMail: boolean) => {
    setError("");
    setNotice("");
    let unlinkAccount = false;
    if (companion.account_linked) {
      // Mit Konto gilt ein neuer Link nur mit diesem Konto - die Frage ist also: Verknüpfung lösen?
      const ok = await ask({
        title: "Verknüpfung lösen?",
        description: `${companion.name} ist mit einem Konto verknüpft. Der neue Link löst diese Verknüpfung – das Konto sieht das Event danach nicht mehr und seine Stimme als Begleitung fällt weg.`,
        confirmLabel: "Lösen und neuer Link",
        danger: true,
      });
      if (!ok) return;
      unlinkAccount = true;
    } else if (companion.has_link && !link) {
      const ok = await ask({ title: "Neuen Link erstellen?", description: `Der bisherige Link von ${companion.name} gilt danach nicht mehr.`, confirmLabel: "Neuer Link" });
      if (!ok) return;
    }
    setBusy(true);
    try {
      const { data } = await api.post<{ absolute_url?: string; url?: string }>(`${base()}/link`, { send_mail: sendMail, ...(unlinkAccount ? { unlink_account: true } : {}) });
      setLink(absoluteLink(data));
      setNotice(sendMail ? `Der Link ist per Mail an ${companion.name} unterwegs.` : "Der Link ist bereit – kopiere ihn und gib ihn weiter.");
      await onChanged?.();
    } catch (err) {
      setError(errorMessage(err, "Der Link konnte nicht erstellt werden."));
    } finally {
      setBusy(false);
    }
  };

  const unlink = async () => {
    setError("");
    setNotice("");
    const ok = await ask({
      title: "Verknüpfung lösen?",
      description: `Das Konto, das den Link von ${companion.name} verknüpft hat, sieht das Event danach nicht mehr. ${companion.name} bekommt von dir einen neuen Link.`,
      confirmLabel: "Lösen",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await api.delete(`${base()}/account`);
      setLink("");
      setNotice("Verknüpfung gelöst.");
      await onChanged?.();
    } catch (err) {
      setError(errorMessage(err, "Die Verknüpfung ließ sich nicht lösen."));
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    try {
      await Clipboard.setStringAsync(link);
      setNotice("Link kopiert.");
    } catch {
      setError("Kopieren ging nicht – markiere den Link und kopiere ihn selbst.");
    }
  };

  const share = async () => {
    try {
      // iOS hängt `url` selbst an - mit `message` stünde der Link doppelt da; Android kennt nur `message`.
      await Share.share(Platform.OS === "ios" ? { url: link } : { message: link });
    } catch {
      // Abbrechen ist kein Fehler.
    }
  };

  return (
    <View style={styles.row} testID={`event-companion-${companion.id}`}>
      <View style={styles.head}>
        <Body style={[styles.name, styles.flex]}>{companion.name}</Body>
        <Muted testID={`event-companion-${companion.id}-state`}>{companionStateText(companion)}</Muted>
      </View>
      {link ? (
        <View style={styles.linkBox}>
          {/* Der frische Link leuchtet einmal auf - er steht nur jetzt da. */}
          <Glow active tone="brand" radius={radius.lg} />
          <Body selectable numberOfLines={2} style={styles.linkText} accessibilityLabel={`Persönlicher Link von ${companion.name}`} testID={`event-companion-${companion.id}-url`}>{link}</Body>
          <View style={styles.actions}>
            <Button compact variant="secondary" icon="copy-outline" arrow={false} label="Link kopieren" onPress={() => { void copy(); }} testID={`event-companion-${companion.id}-copy`} />
            <Button compact variant="secondary" icon="share-outline" arrow={false} label="Teilen" onPress={() => { void share(); }} testID={`event-companion-${companion.id}-share`} />
          </View>
        </View>
      ) : null}
      <View style={styles.actions}>
        <Button compact variant="quiet" icon="link-outline" arrow={false} label={companion.has_link || link ? "Neuen Link erstellen" : "Link erstellen"}
          onPress={() => { void make(false); }} disabled={busy} testID={`event-companion-${companion.id}-link`} />
        {companion.email ? (
          <Button compact variant="quiet" icon="mail-outline" arrow={false} label="Per Mail schicken" onPress={() => { void make(true); }} disabled={busy} testID={`event-companion-${companion.id}-mail`} />
        ) : null}
        {companion.account_linked ? (
          <Button compact variant="quiet" icon="unlink-outline" arrow={false} label="Verknüpfung lösen" onPress={() => { void unlink(); }} disabled={busy} testID={`event-companion-${companion.id}-unlink`} />
        ) : null}
      </View>
      {notice ? <Muted style={styles.ok} accessibilityLiveRegion="polite" testID={`event-companion-${companion.id}-notice`}>{notice}</Muted> : null}
      {error ? <Muted style={styles.warn} accessibilityLiveRegion="polite" testID={`event-companion-${companion.id}-error`}>{error}</Muted> : null}
    </View>
  );
}

/** Die Begleitpersonen der eigenen Anmeldung - nichts, wenn sie ohne Namen ist (ältere Anmeldung). */
export function EventCompanionList({ eventId, own, onChanged }: { eventId: string; own?: EventRegistration | null; onChanged?: () => Promise<unknown> | void }) {
  const companions = Array.isArray(own?.companions) ? own.companions : [];
  if (!companions.length) return null;
  return (
    <View style={styles.wrap} testID="event-companions-own">
      <View style={styles.title}>
        <Ionicons name="people-outline" size={16} color={colors.muted} />
        <Muted style={styles.label}>Deine Begleitung</Muted>
      </View>
      <Muted>
        Mit ihrem persönlichen Link sieht deine Begleitung dieses Event. Abstimmen kann sie, wenn sie den Link mit ihrem eigenen Konto verknüpft.
        Der Link endet, wenn du dich abmeldest oder sie entfernst, spätestens eine Woche nach dem Event.
      </Muted>
      {companions.map((companion) => <CompanionRow key={companion.id} eventId={eventId} companion={companion} onChanged={onChanged} />)}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 8 },
  title: { alignItems: "center", flexDirection: "row", gap: 6 },
  label: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 1, textTransform: "uppercase" },
  row: { borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 8, padding: 12 },
  head: { alignItems: "baseline", flexDirection: "row", flexWrap: "wrap", gap: 8 },
  name: { fontWeight: "900" },
  flex: { flex: 1, minWidth: 0 },
  linkBox: { backgroundColor: colors.black, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 8, padding: 10 },
  linkText: { color: colors.cyan, fontSize: 13 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  ok: { color: colors.success, fontWeight: "800" },
  warn: { color: roles.warn, fontWeight: "800" },
});

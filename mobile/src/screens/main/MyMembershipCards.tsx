import React, { useState } from "react";
import { Alert, StyleSheet, TextInput } from "react-native";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Heading, Muted } from "../../components/Text";
import { api, errorMessage } from "../../lib/api";
import { applicationCard, simpleExitLine, type ExitRequest, type OwnApplication } from "../../lib/membershipOwn";
import { openLink } from "../../lib/openLink";
import { validWishedDay } from "../../lib/selfService";
import { Toggle, WEB_BASE_URL } from "./profile/parts";
import { colors, radius, typeScale } from "../../theme";

// Eigene Mitgliedschaft ohne Dolibarr in der App (#2173 Teil 2, wie im Web aus #2125): dieselben Routen und Texte wie
// frontend/src/pages/user/MyMembershipPage.jsx (NumberVisibilityCard, SimpleExitCard) und MembershipApplyPage.jsx.

/** Ob die Mitgliedsnummer auf dem öffentlichen Profil steht, entscheidet das Mitglied selbst. Standard: nein. */
export function NumberVisibilityCard({ isPublic, onChanged }: { isPublic: boolean; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const change = async (next: boolean) => {
    if (busy) return;
    setBusy(true);
    try {
      await api.put("/membership/me/number-visibility", { public: next });
      Alert.alert("Gespeichert", next ? "Deine Mitgliedsnummer steht jetzt auf deinem öffentlichen Profil." : "Deine Mitgliedsnummer ist nicht mehr öffentlich.");
      onChanged();
    } catch (err) {
      Alert.alert("Das hat nicht geklappt", errorMessage(err, "Die Einstellung wurde nicht gespeichert."));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card style={styles.card} testID="membership-number-card">
      <Toggle first label="Mitgliedsnummer öffentlich zeigen" detail="Auf deinem öffentlichen Profil. Das entscheidest nur du." value={isPublic} onValueChange={change} testID="membership-number-switch" />
    </Card>
  );
}

/**
 * Einfache Austrittserklärung: die Mitgliedschaft läuft weiter, bis der Vorstand sie beendet - bis dahin lässt sich die
 * Erklärung zurücknehmen. Eine Kündigungsfrist rechnet hier niemand, das entscheidet der Vorstand.
 */
export function SimpleExitCard({ exitRequest, onChanged }: { exitRequest?: ExitRequest | null; onChanged: () => void }) {
  const [wishedDay, setWishedDay] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (action: () => Promise<unknown>, title: string, message: string) => {
    setBusy(true);
    try {
      await action();
      Alert.alert(title, message);
      setWishedDay("");
      onChanged();
    } catch (err) {
      Alert.alert("Das hat nicht geklappt", errorMessage(err, "Das hat nicht geklappt."));
    } finally {
      setBusy(false);
    }
  };
  const declare = () => {
    if (busy) return;
    const day = wishedDay.trim();
    if (!validWishedDay(day)) {
      Alert.alert("Wunschtermin", "Bitte als JJJJ-MM-TT eintragen, z. B. 2026-12-31.");
      return;
    }
    Alert.alert(
      "Austritt aus dem Verein erklären?",
      "Die Erklärung geht an den Vorstand. Du bleibst Mitglied, bis er die Mitgliedschaft beendet; bis dahin kannst du die Erklärung zurücknehmen.",
      [
        { text: "Abbrechen", style: "cancel" },
        { text: "Austritt erklären", style: "destructive", onPress: () => { run(() => api.post("/membership/me/exit", day ? { wished_last_day: day } : {}), "Austritt eingegangen", "Dein Austritt ist beim Vorstand eingegangen."); } },
      ],
    );
  };
  const withdraw = () => {
    if (busy) return;
    run(() => api.delete("/membership/me/exit"), "Zurückgenommen", "Du hast die Erklärung zurückgenommen.");
  };
  return (
    <Card style={styles.card} testID="membership-exit-card">
      <Heading>Austritt</Heading>
      {exitRequest?.declared_at ? (
        <>
          <Muted testID="membership-exit-declared">{simpleExitLine(exitRequest)} Der Vorstand beendet deine Mitgliedschaft und meldet sich, wenn Fragen offen sind.</Muted>
          <Button label="Erklärung zurücknehmen" variant="secondary" onPress={withdraw} disabled={busy} testID="membership-exit-withdraw" />
        </>
      ) : (
        <>
          <Muted style={styles.label}>Wunschtermin (optional, JJJJ-MM-TT)</Muted>
          <TextInput
            style={styles.input}
            placeholder="2026-12-31"
            placeholderTextColor={colors.muted}
            value={wishedDay}
            onChangeText={setWishedDay}
            autoCapitalize="none"
            testID="membership-exit-date"
          />
          <Button label="Austritt erklären" variant="secondary" onPress={declare} disabled={busy} testID="membership-exit-button" />
        </>
      )}
    </Card>
  );
}

/** Der eigene Antrag: Stand und „Zurückziehen“, solange der Verein nicht entschieden hat. Gestellt wird er auf der Website. */
export function ApplicationStateCard({ application, onChanged }: { application?: OwnApplication | null; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const card = applicationCard(application);
  if (!card) return null;
  const send = async () => {
    setBusy(true);
    try {
      await api.post("/membership/apply/withdraw");
      Alert.alert("Zurückgezogen", "Dein Antrag ist zurückgezogen.");
    } catch (err) {
      Alert.alert("Das hat nicht geklappt", errorMessage(err, "Zurückziehen hat nicht geklappt."));
    } finally {
      setBusy(false);
      onChanged();
    }
  };
  const withdraw = () => {
    if (busy) return;
    Alert.alert(
      "Antrag zurückziehen?",
      "Der Verein sieht den Antrag dann nicht mehr. Du kannst später einen neuen stellen.",
      [{ text: "Abbrechen", style: "cancel" }, { text: "Zurückziehen", style: "destructive", onPress: () => { send(); } }],
    );
  };
  return (
    <Card style={styles.card} testID={card.testID}>
      <Heading>{card.title}</Heading>
      <Muted>{card.body}</Muted>
      {card.canWithdraw ? (
        <Button label="Antrag zurückziehen" variant="secondary" onPress={withdraw} disabled={busy} testID="membership-application-withdraw" />
      ) : (
        <Button label="Neuen Antrag stellen" variant="secondary" onPress={() => { openLink(`${WEB_BASE_URL}/membership/apply`); }} testID="membership-application-new" />
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: 10,
  },
  label: {
    fontSize: typeScale.label,
    letterSpacing: 1,
    textTransform: "uppercase",
  },
  input: {
    backgroundColor: "rgba(255,255,255,0.05)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    color: colors.white,
    fontSize: 15,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
});

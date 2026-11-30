import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { StyleSheet, View } from "react-native";
import { COMPANION_NAME_MAX, COMPANION_PRIVACY_NOTICE, emptyCompanion, type CompanionRow } from "../lib/eventCompanions";
import { colors, radius } from "../theme";
import { Button } from "./Button";
import { FadeIn } from "./FadeIn";
import { FormInput } from "./FormInput";
import { Body, Muted } from "./Text";

// Begleitpersonen mit Namen (#2615) in der App - wie im Web (components/tls/EventCompanionsField.jsx): je Person eine
// Zeile mit Name (Pflicht) und E-Mail (freiwillig). Die Zahl der Plätze ergibt sich aus den Zeilen - ein Zahlenfeld gibt
// es nicht mehr. Unter den Zeilen steht der freigegebene Hinweis zu Daten Dritter (lib/eventCompanions.ts). Eine neue
// Zeile steigt leise auf (FadeIn, mit „Bewegung reduzieren“ sofort da).

export function EventCompanionsField({ rows, onChange, max = 0, disabled = false, testID = "event-companions" }: {
  rows: CompanionRow[];
  onChange: (rows: CompanionRow[]) => void;
  max?: number;
  disabled?: boolean;
  testID?: string;
}) {
  const list = Array.isArray(rows) ? rows : [];
  const update = (index: number, patch: Partial<CompanionRow>) => onChange(list.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  return (
    <View style={styles.wrap} testID={testID}>
      <Muted style={styles.legend}>Begleitpersonen</Muted>
      {list.map((row, index) => (
        <FadeIn key={row.key}>
          <View style={styles.row} testID={`${testID}-row-${index}`}>
            <View style={styles.rowHead}>
              <Body style={styles.rowTitle}>Begleitperson {index + 1}</Body>
              <Button
                compact
                variant="quiet"
                icon="close"
                arrow={false}
                label="Entfernen"
                accessibilityLabel={`Begleitperson ${index + 1} entfernen`}
                onPress={() => onChange(list.filter((_, i) => i !== index))}
                disabled={disabled}
                testID={`${testID}-remove-${index}`}
              />
            </View>
            {/* Der Name ist Pflicht (wie `aria-required` im Web): der Bildschirmleser sagt es mit. */}
            <FormInput
              label="Name"
              value={row.name}
              onChangeText={(name) => update(index, { name })}
              editable={!disabled}
              maxLength={COMPANION_NAME_MAX}
              autoComplete="off"
              autoCapitalize="words"
              autoCorrect={false}
              accessibilityLabel={`Begleitperson ${index + 1}: Name, Pflichtfeld`}
              accessibilityHint="Bitte den Namen der Begleitperson eintragen."
              testID={`${testID}-name-${index}`}
            />
            <FormInput
              label="E-Mail optional"
              value={row.email}
              onChangeText={(email) => update(index, { email })}
              editable={!disabled}
              maxLength={320}
              autoComplete="off"
              autoCorrect={false}
              keyboardType="email-address"
              accessibilityLabel={`Begleitperson ${index + 1}: E-Mail optional`}
              testID={`${testID}-email-${index}`}
            />
          </View>
        </FadeIn>
      ))}
      <Button
        compact
        variant="quiet"
        icon="add"
        arrow={false}
        label="Begleitperson hinzufügen"
        onPress={() => onChange([...list, emptyCompanion()])}
        disabled={disabled || list.length >= max}
        style={styles.start}
        testID={`${testID}-add`}
      />
      <Muted>Maximal {max} pro Anmeldung. Mit der E-Mail-Adresse kannst du deiner Begleitung später ihren persönlichen Link schicken.</Muted>
      {list.length ? (
        <View style={styles.privacy} testID={`${testID}-privacy`}>
          <Ionicons name="shield-checkmark-outline" size={16} color={colors.cyan} />
          <Muted style={styles.flex}>{COMPANION_PRIVACY_NOTICE}</Muted>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 8 },
  legend: { color: colors.white, fontSize: 13, fontWeight: "700" },
  row: { borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 10, padding: 12 },
  rowHead: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  rowTitle: { fontWeight: "800" },
  start: { alignSelf: "flex-start" },
  privacy: { alignItems: "flex-start", flexDirection: "row", gap: 8 },
  flex: { flex: 1, minWidth: 0 },
});

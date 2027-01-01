import React, { useState } from "react";
import { StyleSheet, View } from "react-native";
import { PAY_IN_AMOUNTS, PAY_IN_MAX_CENTS, amountCents, euro } from "../lib/eventTally";
import { colors, numeric, radius, roles } from "../theme";
import { Button } from "./Button";
import { FormInput } from "./FormInput";
import { Press } from "./motion";
import { Body, Muted } from "./Text";

// Selbst einzahlen an der Getränke-Strichliste (#3317), auf Vertrauen - wie CashTiles im Web (components/tls/TallyCash.jsx):
// Geld in die Kassa werfen, Betrag antippen. „Passend“ steht nur da, wenn etwas offen ist; alles darüber ist Guthaben für
// die nächsten Getränke. Ein Tipp bucht sofort - vertippt nimmt man es gleich danach zurück.

type Props = {
  balanceCents: number;
  busy: boolean;
  /** Bucht den Betrag; `true`, wenn er angekommen ist (dann leert sich das Feld). */
  onPay: (cents: number) => Promise<boolean>;
  testID: string;
};

export function TallyCash({ balanceCents, busy, onPay, testID }: Props) {
  const [own, setOwn] = useState("");
  const cents = amountCents(own);
  const submit = async () => {
    if (cents && await onPay(cents)) setOwn("");
  };
  return (
    <View style={styles.wrap} testID={testID}>
      {balanceCents > 0 ? (
        <Press
          onPress={() => { void onPay(balanceCents); }}
          disabled={busy}
          scale={0.97}
          accessibilityRole="button"
          accessibilityLabel={`${euro(balanceCents)} eingeworfen – passend, alles, was offen ist`}
          accessibilityState={{ disabled: busy }}
          style={[styles.tile, busy && styles.dim]}
          testID={`${testID}-exact`}
        >
          <Body style={styles.amount}>{euro(balanceCents)}</Body>
          <Muted>Passend – alles, was offen ist</Muted>
        </Press>
      ) : null}
      <View style={styles.row} accessibilityLabel="Beträge">
        {PAY_IN_AMOUNTS.map((amount) => (
          <Press
            key={amount}
            onPress={() => { void onPay(amount); }}
            disabled={busy}
            scale={0.97}
            accessibilityRole="button"
            accessibilityLabel={`${amount / 100} € eingeworfen`}
            accessibilityState={{ disabled: busy }}
            style={[styles.tile, styles.fixed, busy && styles.dim]}
            testID={`${testID}-${amount}`}
          >
            <Body style={styles.amount}>{amount / 100} €</Body>
          </Press>
        ))}
      </View>
      <View style={styles.ownRow}>
        <View style={styles.field}>
          <FormInput
            label="Anderer Betrag"
            value={own}
            onChangeText={setOwn}
            keyboardType="decimal-pad"
            autoComplete="off"
            placeholder="z. B. 7,50"
            onSubmitEditing={() => { void submit(); }}
            style={styles.input}
            testID={`${testID}-own`}
          />
        </View>
        <Button
          compact
          arrow={false}
          label="Eintragen"
          onPress={() => { void submit(); }}
          disabled={busy || !cents}
          testID={`${testID}-own-pay`}
        />
      </View>
      {own.trim() && !cents ? (
        <Muted style={styles.warn} accessibilityLiveRegion="polite" testID={`${testID}-own-hint`}>
          Betrag wie 7,50 eingeben, höchstens {PAY_IN_MAX_CENTS / 100} €.
        </Muted>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 10 },
  row: { flexDirection: "row", gap: 8 },
  tile: { alignItems: "center", backgroundColor: "rgba(255,255,255,0.04)", borderColor: "rgba(255,255,255,0.14)", borderRadius: radius.lg, borderWidth: 1, gap: 2, justifyContent: "center", minHeight: 56, paddingHorizontal: 8, paddingVertical: 8 },
  fixed: { flex: 1, minWidth: 0 },
  dim: { opacity: 0.45 },
  amount: { color: colors.white, fontSize: 18, fontWeight: "900", ...numeric },
  ownRow: { alignItems: "flex-end", flexDirection: "row", gap: 10 },
  field: { flex: 1, minWidth: 0 },
  input: { ...numeric },
  warn: { color: roles.warn, fontWeight: "800" },
});

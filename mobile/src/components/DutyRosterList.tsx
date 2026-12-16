import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { api } from "../lib/api";
import { rosterLine, rosterRows, rosterTarget, type DutyRosterRow } from "../lib/dutyRoster";
import { upperDe } from "../lib/format";
import { colors, radius, roles, typeScale } from "../theme";
import { Press } from "./motion";
import { Body, Muted } from "./Text";

// „Mein Dienst“ in Mein Bereich (#2635 Stufe 3): der Weg zum Dienst ohne Benachrichtigung - wie „Mein Dienst“ im Benutzermenü
// des Webs (RosterDutyList). Je Event mit veröffentlichtem eigenem Dienst eine Zeile: nächster Dienst, wie viele, „Neu für
// dich“, solange der Stand ungesehen ist, und „Abgesagt“. Ein Tipp öffnet „Mein Dienst“ des Events. Geladen wird nur, wenn der
// Server die Person als eingeteilt kennt (`has_duty_roster` aus /auth/me); ohne Dienste steht hier nichts.

/** Lädt die Dienstpläne aus GET /users/me/duty - nur mit `enabled`, neu bei jedem neuen `refreshKey`. */
export function useDutyRosters(enabled: boolean, refreshKey: unknown): DutyRosterRow[] {
  const [rows, setRows] = useState<DutyRosterRow[]>([]);
  useEffect(() => {
    let alive = true;
    if (!enabled) {
      setRows([]);
      return undefined;
    }
    api.get<unknown>("/users/me/duty")
      .then(({ data }) => { if (alive) setRows(rosterRows(data)); })
      // Ein Fehler lässt den letzten Stand stehen - der Weg über die Benachrichtigung bleibt.
      .catch(() => undefined);
    return () => { alive = false; };
  }, [enabled, refreshKey]);
  return rows;
}

export function DutyRosterList({ rows, onOpen, titleStyle }: {
  rows: DutyRosterRow[];
  onOpen: (eventKey: string) => void;
  /** Der Stil der Abschnittstitel des Screens (Mein Bereich). */
  titleStyle?: object;
}) {
  if (!rows.length) return null;
  return (
    <View style={styles.section} testID="mein-dienst">
      <Muted style={titleStyle} accessibilityRole="header">Mein Dienst</Muted>
      {rows.map((row) => {
        const line = rosterLine(row);
        const label = [row.title, row.unseen ? "neu für dich" : "", row.cancelled ? "abgesagt" : "", line].filter(Boolean).join(", ");
        return (
          <Press key={row.id} onPress={() => onOpen(rosterTarget(row))} accessibilityRole="button" accessibilityLabel={label}
            accessibilityHint="Öffnet deinen Dienst beim Event" style={[styles.row, row.unseen && styles.rowUnseen]} testID={`mein-dienst-${row.id}`}>
            <View style={styles.icon}><Ionicons name="time-outline" color={colors.cyan} size={18} /></View>
            <View style={styles.flex}>
              <Body style={styles.title}>{row.title}</Body>
              {row.unseen || row.cancelled ? (
                <View style={styles.chips}>
                  {row.unseen ? <Chip label="Neu für dich" tone="brand" testID={`mein-dienst-${row.id}-neu`} /> : null}
                  {row.cancelled ? <Chip label="Abgesagt" tone="quiet" testID={`mein-dienst-${row.id}-abgesagt`} /> : null}
                </View>
              ) : null}
              <Muted testID={`mein-dienst-${row.id}-zeile`}>{line}</Muted>
            </View>
            <Ionicons name="chevron-forward" color={colors.muted} size={16} />
          </Press>
        );
      })}
    </View>
  );
}

function Chip({ label, tone, testID }: { label: string; tone: "brand" | "quiet"; testID: string }) {
  return (
    <View style={[styles.chip, tone === "brand" ? styles.chipBrand : styles.chipQuiet]} testID={testID}>
      <Text style={[styles.chipText, { color: tone === "brand" ? roles.brand : roles.quiet }]} maxFontSizeMultiplier={1.5}>{upperDe(label)}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: 10 },
  row: {
    alignItems: "center", backgroundColor: colors.surface, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1,
    flexDirection: "row", gap: 12, minHeight: 64, paddingHorizontal: 14, paddingVertical: 12, width: "100%",
  },
  rowUnseen: { borderColor: "rgba(35,170,225,0.4)" },
  icon: {
    alignItems: "center", backgroundColor: colors.black, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, height: 40,
    justifyContent: "center", width: 40,
  },
  flex: { flex: 1, gap: 2, minWidth: 0 },
  title: { fontWeight: "800" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  chip: { borderRadius: 3, paddingHorizontal: 6, paddingVertical: 1 },
  chipBrand: { backgroundColor: "rgba(35,170,225,0.12)" },
  chipQuiet: { backgroundColor: "rgba(255,255,255,0.06)" },
  chipText: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 0.6 },
});

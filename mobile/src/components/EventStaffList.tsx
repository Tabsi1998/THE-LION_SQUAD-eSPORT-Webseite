import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { AccessibilityInfo, Pressable, StyleSheet, View } from "react-native";
import { companionNamesText } from "../lib/eventCompanions";
import { seatsOf } from "../lib/eventParticipants";
import { STAFF_SEARCH_FROM, checkInText, matchesSearch } from "../lib/eventSeats";
import { formatStatus } from "../lib/format";
import { colors } from "../theme";
import type { EventRegistration } from "../types";
import { Button } from "./Button";
import { FormInput } from "./FormInput";
import { StatusBadge } from "./StatusBadge";
import { Body, Heading, Muted } from "./Text";

// „Anmeldungen & Einlass“ auf der Event-Seite (#397, #2127 EV14/EV15, #2676): alle Stände mit Einchecken, Hinweis und interner
// Notiz - für die Verwaltung. Am Einlass mit vielen Menschen zählt jede Millisekunde (Nachprüfung #2676): Jede Zeile ist gemerkt
// und hält ihren Notiz-Entwurf selbst - ein Tastendruck zeichnet nur die eigene Zeile neu. Ab mehr als 30 Anmeldungen steht ein
// Suchfeld nach Namen darüber, wie auf der Leitungsseite im Web. „Rückgängig“ steht an der Zeile, die man gerade eingecheckt hat.

export type StaffUndo = { id: string; name: string; previous: string } | null;

type RowActions = {
  onCheckIn: (entry: EventRegistration) => void;
  onUndo: () => void;
  /** Speichert die Notiz (leer löscht sie) - `true`, wenn es geklappt hat; dann gilt der Entwurf als erledigt. */
  onSaveNote: (entryId: string, value: string) => Promise<boolean>;
};

function placesLabel(count: number): string {
  return `${count} ${count === 1 ? "Platz" : "Plätze"}`;
}

function companionsLabel(count: number): string {
  return `${count} ${count === 1 ? "Begleitperson" : "Begleitpersonen"}`;
}

/** Wie lange der Vorleser-Fokus nach dem Einchecken wartet - derselbe Wert wie beim Anker (Anker.tsx). */
export const UNDO_FOCUS_DELAY_MS = 450;

/**
 * „Paula B. ist da.“ mit „Rückgängig“ - an der Zeile oder, ist sie nicht zu sehen, oben über der Liste. Angesagt wird der Satz
 * einmal je Check-in von der Liste (announceForAccessibility, auch auf iOS) - darum hier keine Live-Region, sonst hörte man ihn
 * auf Android doppelt.
 */
export function UndoBar({ name, disabled, onUndo, inline = false, buttonRef }: {
  name: string;
  disabled: boolean;
  onUndo: () => void;
  inline?: boolean;
  buttonRef?: React.MutableRefObject<View | null>;
}) {
  return (
    <View style={[styles.undoBar, inline && styles.undoInline]} testID="event-checkin-undo">
      <Body style={styles.flex}>{checkInText(name, "checked_in")}</Body>
      <Button compact variant="secondary" icon="arrow-undo" arrow={false} label="Rückgängig" accessibilityLabel={`Check-in von ${name || "der Person"} zurücknehmen`}
        disabled={disabled} onPress={onUndo} focusRef={buttonRef} testID="event-checkin-undo-button" />
    </View>
  );
}

const StaffRow = React.memo(function StaffRow({ entry, canCheckIn, busy, working, undoName, undoButton, onCheckIn, onUndo, onSaveNote }: RowActions & {
  /** Der Knopf „Rückgängig“ - die Liste setzt den Fokus des Vorlesers darauf. Fest über alle Zeichnungen. */
  undoButton: React.MutableRefObject<View | null>;
  entry: EventRegistration;
  canCheckIn: boolean;
  /** Irgendeine Zeile speichert gerade - dann warten alle Knöpfe. */
  busy: boolean;
  /** Diese Zeile speichert gerade. */
  working: boolean;
  /** Gerade eingecheckt: der Name für „… ist da.“ mit „Rückgängig“ - sonst null. */
  undoName: string | null;
}) {
  const id = String(entry.id || "");
  // Der Entwurf gehört der Zeile (null: unverändert) - Tippen zeichnet nur sie neu.
  const [draft, setDraft] = useState<string | null>(null);
  const saved = String(entry.internal_note || "");
  const hasNote = Boolean(id) && Object.prototype.hasOwnProperty.call(entry, "internal_note");
  return (
    <View style={styles.row} testID={`event-staff-row-${id}`}>
      <View style={styles.head}>
        <Body style={[styles.strong, styles.flex]}>{entry.display_name || "Teilnehmer"}</Body>
        <StatusBadge label={formatStatus(entry.status)} status={entry.status} />
      </View>
      <Muted>
        {placesLabel(seatsOf(entry))}
        {entry.companion_count ? `, davon ${companionsLabel(entry.companion_count)}` : ""}
        {entry.email ? ` · ${entry.email}` : ""}
      </Muted>
      {/* Nur in der Liste der Verwaltung (#2615): die öffentliche Liste bekommt die Namen nie vom Server. */}
      {entry.companions?.length ? <Muted testID={`event-staff-row-${id}-companions`}>mit {companionNamesText(entry.companions)}</Muted> : null}
      {entry.note ? <Muted>Hinweis: {entry.note}</Muted> : null}
      {/* Interne Notiz (EV15): leer gespeichert löscht sie. Nur, wenn der Server sie mitschickt (Schlüssel da, auch leer): Der
          Vereinsverwaltung ohne Turnierleitung nimmt er sie weg - dann gibt es kein Feld, sonst überschriebe Speichern eine Notiz,
          die man nicht sieht. */}
      {hasNote ? (
        <>
          <FormInput
            label="Interne Notiz"
            value={draft ?? saved}
            multiline
            maxLength={500}
            autoCapitalize="sentences"
            onChangeText={setDraft}
            testID={`event-internal-note-${id}`}
          />
          {draft !== null && draft.trim() !== saved.trim() ? (
            <Button compact variant="secondary" arrow={false} label={working ? "Speichert ..." : "Notiz speichern"} disabled={busy}
              onPress={() => { void onSaveNote(id, draft).then((ok) => { if (ok) setDraft(null); }); }} testID={`event-internal-note-save-${id}`} />
          ) : null}
        </>
      ) : entry.internal_note ? <Muted>Intern: {entry.internal_note}</Muted> : null}
      {canCheckIn && entry.status === "registered" && id && undoName === null ? (
        <Button
          label={working ? "Wird eingecheckt ..." : "Einchecken"}
          variant="secondary"
          onPress={() => onCheckIn(entry)}
          disabled={busy}
          testID={`event-checkin-${id}`}
        />
      ) : null}
      {undoName !== null ? <UndoBar name={undoName} disabled={busy} onUndo={onUndo} inline buttonRef={undoButton} /> : null}
    </View>
  );
});

export function EventStaffList({ rows, expanded, onToggle, canCheckIn, checkingIn, undo, message, onCheckIn, onUndo, onSaveNote }: RowActions & {
  rows: EventRegistration[];
  expanded: boolean;
  onToggle: () => void;
  canCheckIn: boolean;
  /** Kennung der Anmeldung, die gerade gespeichert wird - leer, wenn nichts läuft. */
  checkingIn: string;
  undo: StaffUndo;
  message: string;
}) {
  const [query, setQuery] = useState("");
  const searchable = rows.length > STAFF_SEARCH_FROM;
  const shown = useMemo(() => (searchable && query.trim() ? rows.filter((row) => matchesSearch(row, query)) : rows), [query, rows, searchable]);
  const undoAtRow = Boolean(expanded && undo && shown.some((entry) => entry.id === undo.id));
  // Nach dem Einchecken (Nachprüfung #2676): der Satz „… ist da.“ wird angesagt - auch auf iOS -, und der Fokus des Vorlesers springt
  // auf „Rückgängig“, sobald der Knopf steht. Wie beim Anker mit kurzer Wartezeit und ohne Absturz, wo das Gerät nicht kann.
  const undoButton = useRef<View | null>(null);
  useEffect(() => {
    if (!undo) return undefined;
    try {
      AccessibilityInfo.announceForAccessibility(checkInText(undo.name, "checked_in"));
    } catch {
      // ohne Ansage weiter - der Satz steht trotzdem da
    }
    const timer = setTimeout(() => {
      const node = undoButton.current;
      if (!node) return;
      try {
        AccessibilityInfo.sendAccessibilityEvent(node, "focus");
      } catch {
        // ohne Vorleser-Fokus weiter
      }
    }, UNDO_FOCUS_DELAY_MS);
    return () => clearTimeout(timer);
  }, [undo]);
  return (
    <View style={styles.list} testID="event-staff-list">
      {message ? <Muted style={styles.success} accessibilityLiveRegion="polite" testID="event-staff-message">{message}</Muted> : null}
      {undo && !undoAtRow ? <UndoBar name={undo.name} disabled={Boolean(checkingIn)} onUndo={onUndo} buttonRef={undoButton} /> : null}
      <Pressable onPress={onToggle} style={styles.toggleRow} accessibilityRole="button" accessibilityState={{ expanded }} testID="event-participants-toggle">
        <Heading style={styles.flex}>{"Anmeldungen & Einlass"}</Heading>
        <Ionicons name={expanded ? "chevron-up" : "chevron-down"} color={colors.muted} size={18} />
      </Pressable>
      {expanded && searchable ? (
        <FormInput label="Name suchen" value={query} onChangeText={setQuery} placeholder="Name suchen …" autoCorrect={false}
          returnKeyType="search" testID="event-staff-search" />
      ) : null}
      {expanded && searchable && query.trim() && !shown.length ? (
        <Muted testID="event-staff-search-empty">{`Niemand mit „${query.trim()}“ in dieser Liste.`}</Muted>
      ) : null}
      {expanded ? shown.map((entry) => (
        <StaffRow
          key={String(entry.id)}
          entry={entry}
          canCheckIn={canCheckIn}
          busy={Boolean(checkingIn)}
          working={checkingIn === entry.id}
          undoName={undoAtRow && undo && undo.id === entry.id ? undo.name : null}
          undoButton={undoButton}
          onCheckIn={onCheckIn}
          onUndo={onUndo}
          onSaveNote={onSaveNote}
        />
      )) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 10 },
  // Dieselben Werte wie bisher in EventDetailScreen.
  toggleRow: { alignItems: "center", flexDirection: "row", gap: 10 },
  row: { borderTopColor: colors.border, borderTopWidth: 1, gap: 6, paddingTop: 10 },
  head: { alignItems: "center", flexDirection: "row", gap: 8 },
  strong: { fontWeight: "900" },
  flex: { flex: 1, gap: 2, minWidth: 0 },
  success: { color: colors.success, fontWeight: "900" },
  undoBar: {
    alignItems: "center", backgroundColor: "rgba(41,182,232,0.1)", borderColor: "rgba(41,182,232,0.35)", borderRadius: 2, borderWidth: 1,
    flexDirection: "row", flexWrap: "wrap", gap: 10, padding: 10,
  },
  undoInline: { marginTop: 4 },
});

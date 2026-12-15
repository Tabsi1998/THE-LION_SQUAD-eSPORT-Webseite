import React, { useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";
import { api, errorMessage } from "../lib/api";
import { idSegment } from "../lib/apiIds";
import { companionRows, companionRowsError, companionsChanged, companionsPayload, type CompanionPayload, type CompanionRow } from "../lib/eventCompanions";
import { formatCents, quoteTotal } from "../lib/eventPrice";
import { skippedChanged, skippedPayload } from "../lib/eventSites";
import type { ClubEvent, EventRegistration } from "../types";
import { colors, radius, roles, typeScale } from "../theme";
import { Button } from "./Button";
import { EventCompanionsField } from "./EventCompanionsField";
import { EventSiteChoice } from "./EventSiteChoice";
import { FadeIn } from "./FadeIn";
import { FormInput } from "./FormInput";
import { Body, Muted } from "./Text";

// Die eigene Event-Anmeldung ändern (#2113) in der App - wie im Web (components/tls/EventRegistrationEdit.jsx):
// Begleitpersonen mit Namen (#2615) und Hinweis. Der Server sagt mit `can_edit`, ob es noch geht (bis zum Beginn, nicht
// nach dem Check-in), und prüft Plätze und Rechnung selbst. Eine Anmeldung aus der Zeit davor (nur eine Zahl) bekommt so
// viele leere Zeilen - erst mit Namen wird daraus eine Liste.

/** So lange steht „Anmeldung geändert.“ da. */
export const SAVED_MS = 5000;

type Changes = { note?: string; companion_count?: number; companions?: CompanionPayload[]; skipped_locations?: string[] };

export function EventRegistrationEdit({ event, own, onSaved }: {
  event: Pick<ClubEvent, "id" | "allow_companions" | "max_companions_per_registration" | "offer" | "locations">;
  own: EventRegistration;
  onSaved?: () => Promise<unknown> | void;
}) {
  const [open, setOpen] = useState(false);
  const [rows, setRows] = useState<CompanionRow[]>(() => companionRows(own));
  const [note, setNote] = useState(own?.note || "");
  // „Komme nur zu …“ (#2636): die abgewählten Standorte.
  const [skipped, setSkipped] = useState<string[]>(() => own?.skipped_locations || []);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  // „Anmeldung geändert.“ steht nur kurz da - und verschwindet sofort, sobald man wieder ändert.
  useEffect(() => {
    if (!saved) return undefined;
    const timer = setTimeout(() => setSaved(""), SAVED_MS);
    return () => clearTimeout(timer);
  }, [saved]);
  const maxCompanions = event.allow_companions ? Number(event.max_companions_per_registration || 0) : 0;
  const touched = companionsChanged(rows, own);
  // Neue Summe vor dem Speichern: nur, wenn es schon einen Preis gibt - ohne ihn rechnet die Turnierleitung.
  const count = touched ? rows.length : Number(own?.companion_count || 0);
  const seatsNow = 1 + count;
  const chosen = (own?.price?.positions || []).filter((line) => line.optional).map((line) => line.key);
  const offer = own?.price && event.offer?.enabled ? event.offer : null;
  const total = offer ? quoteTotal(offer, seatsNow, chosen) : 0;
  const seatsChanged = count !== Number(own?.companion_count || 0);

  if (!own?.can_edit) return null;

  const start = () => {
    setRows(companionRows(own));
    setNote(own.note || "");
    setSkipped(own.skipped_locations || []);
    setError("");
    setSaved("");
    setOpen(true);
  };

  const save = async () => {
    if (busy) return;
    setError("");
    const changes: Changes = {};
    if ((note.trim() || null) !== (own.note || null)) changes.note = note.trim();
    // Nur Standorte, die gerade stattfinden (#2636) - wie bei der Anmeldung.
    if (skippedChanged(skipped, own.skipped_locations)) changes.skipped_locations = skippedPayload(event.locations, skipped);
    const legacyCount = !Array.isArray(own.companions) && rows.every((row) => !String(row.name || "").trim());
    if (maxCompanions && touched && legacyCount) {
      // Ältere Anmeldung ohne Namen: nur die Zahl, wie bisher.
      changes.companion_count = rows.length;
    } else if (maxCompanions && touched) {
      const problem = companionRowsError(rows, maxCompanions);
      if (problem) {
        setError(problem);
        return;
      }
      changes.companions = companionsPayload(rows);
      changes.companion_count = rows.length;
    }
    if (!Object.keys(changes).length) {
      setOpen(false);
      return;
    }
    setBusy(true);
    try {
      await api.patch(`/events/${idSegment(event.id)}/registrations/me`, changes);
      setOpen(false);
      setSaved("Anmeldung geändert.");
      await onSaved?.();
    } catch (err) {
      setError(errorMessage(err, "Die Anmeldung konnte nicht geändert werden."));
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <View style={styles.closed}>
        {saved ? <Muted style={styles.ok} accessibilityLiveRegion="polite" testID="event-edit-saved">{saved}</Muted> : null}
        <Button compact variant="quiet" icon="create-outline" arrow={false} label="Anmeldung ändern" onPress={start} style={styles.start} testID="event-edit-link" />
      </View>
    );
  }

  return (
    <FadeIn>
      <View style={styles.form} testID="event-edit-form">
        <Muted style={styles.label}>Anmeldung ändern</Muted>
        <EventSiteChoice sites={event.locations} skipped={skipped} disabled={busy} testID="event-edit-sites" onChange={(next) => { setSkipped(next); setError(""); }} />
        {maxCompanions > 0 ? (
          <EventCompanionsField rows={rows} max={maxCompanions} disabled={busy} testID="event-edit-companions" onChange={(next) => { setRows(next); setError(""); }} />
        ) : null}
        {seatsChanged && offer && total > 0 ? (
          <View style={styles.quote} testID="event-edit-quote">
            <Muted style={styles.flex}>Neue Summe für {seatsNow} Person{seatsNow === 1 ? "" : "en"}</Muted>
            <Body style={styles.strong}>{formatCents(total, offer.currency || "EUR")}</Body>
          </View>
        ) : null}
        <FormInput
          label="Hinweis optional"
          value={note}
          multiline
          numberOfLines={3}
          maxLength={500}
          autoCapitalize="sentences"
          style={styles.noteInput}
          onChangeText={(text) => { setNote(text); setError(""); }}
          placeholder="z.B. komme etwas später"
          testID="event-edit-note"
        />
        {error ? <Muted style={styles.warn} accessibilityLiveRegion="polite" testID="event-edit-error">{error}</Muted> : null}
        <View style={styles.actions}>
          <Button compact variant="quiet" arrow={false} label="Abbrechen" onPress={() => setOpen(false)} disabled={busy} testID="event-edit-cancel" />
          <Button compact arrow={false} label={busy ? "Speichere…" : "Speichern"} onPress={() => { void save(); }} busy={busy} testID="event-edit-save" />
        </View>
      </View>
    </FadeIn>
  );
}

const styles = StyleSheet.create({
  closed: { gap: 6 },
  start: { alignSelf: "flex-start" },
  form: { backgroundColor: colors.black, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 12, padding: 12 },
  label: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 1, textTransform: "uppercase" },
  quote: { alignItems: "baseline", borderColor: "rgba(255,255,255,0.15)", borderRadius: radius.lg, borderWidth: 1, flexDirection: "row", gap: 10, padding: 10 },
  flex: { flex: 1, minWidth: 0 },
  strong: { fontWeight: "900" },
  noteInput: { minHeight: 92, textAlignVertical: "top" },
  warn: { color: roles.warn, fontWeight: "800" },
  ok: { color: colors.success, fontWeight: "800" },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8, justifyContent: "flex-end" },
});

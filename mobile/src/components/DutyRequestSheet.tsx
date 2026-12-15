import { Ionicons } from "@expo/vector-icons";
import React, { useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, TextInput, View } from "react-native";
import {
  REASON_MAX, dayLabel, rangeText, requestKindsFor, requestPayload,
  type DutyArea, type DutyBlock, type DutyEventDay, type RequestForm, type SwapOption,
} from "../lib/dutyRoster";
import { useSeasonOverlay } from "../seasons/anchors";
import { colors, numeric, radius } from "../theme";
import { Button } from "./Button";
import { FormInput } from "./FormInput";
import { Body, Heading, Muted } from "./Text";

// „Änderung wünschen“ in „Mein Dienst“ (#2635 Stufe 3, Web: pages/public/duty/DutyRequestSheet.jsx): andere Zeit, anderer Bereich,
// Tausch mit einer Person, kann nicht, Sonstiges - mit Grund (bei „kann nicht“ und „Sonstiges“ Pflicht). Die App prüft nur, ob alles
// da ist; Tag, Nacht und Zeitumstellung rechnet der Server und sagt Fehler in einem Satz - das Blatt zeigt ihn unten.

type Props = {
  block: DutyBlock | null;
  area?: DutyArea;
  areas: DutyArea[];
  days: DutyEventDay[];
  swaps: SwapOption[];
  busy: boolean;
  onClose: () => void;
  /** Schickt den Wunsch - gibt den Fehlersatz zurück oder null, wenn es geklappt hat. */
  onSubmit: (payload: Record<string, string | null>) => Promise<string | null>;
};

const blank = (block: DutyBlock): RequestForm => ({
  kind: requestKindsFor(block)[0].key, event_day: String(block.event_day || ""), start: String(block.start || ""), end: String(block.end || ""),
  area_id: "", swap_shift_id: "", reason: "",
});

export function DutyRequestSheet({ block, ...rest }: Props) {
  useSeasonOverlay("duty-request-sheet", Boolean(block));
  return (
    <Modal animationType="slide" onRequestClose={rest.onClose} transparent visible={Boolean(block)}>
      {/* Je Block ein frisches Formular - der Schlüssel setzt es beim nächsten Block zurück. */}
      {block ? <RequestBody key={block.id} block={block} {...rest} /> : null}
    </Modal>
  );
}

function RequestBody({ block, area, areas, days, swaps, busy, onClose, onSubmit }: Props & { block: DutyBlock }) {
  const kinds = requestKindsFor(block);
  const [form, setForm] = useState<RequestForm>(() => blank(block));
  const [problem, setProblem] = useState("");
  const set = (key: keyof RequestForm, value: string) => { setForm((current) => ({ ...current, [key]: value })); setProblem(""); };
  const kind = kinds.find((row) => row.key === form.kind) || kinds[0];
  const otherAreas = areas.filter((row) => row.id !== block.area_id);
  const areaNames = Object.fromEntries(areas.map((row) => [row.id, row.name]));
  const pause = block.kind === "break";

  const submit = async () => {
    const { payload, problem: missing } = requestPayload(block, form);
    if (!payload) {
      setProblem(missing || "");
      return;
    }
    const error = await onSubmit(payload);
    if (error) setProblem(error);
  };

  return (
    <View style={styles.backdrop}>
      <View style={styles.sheet} testID="duty-request-sheet">
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <View style={styles.top}>
            <View style={styles.flex}>
              <Heading accessibilityRole="header">Änderung wünschen</Heading>
              <Muted testID="duty-request-block">{dayLabel(block.event_day)} · {rangeText(block.start_at, block.end_at)} · {pause ? "Pause" : area?.name || "Bereich"}</Muted>
            </View>
            <Pressable onPress={onClose} accessibilityRole="button" accessibilityLabel="Schließen" hitSlop={10} testID="duty-request-close">
              <Ionicons name="close" size={22} color={colors.muted} />
            </Pressable>
          </View>

          <Muted style={styles.label}>Was wünschst du dir?</Muted>
          <View accessibilityRole="radiogroup" style={styles.options}>
            {kinds.map((row) => {
              const on = row.key === kind.key;
              return (
                <Pressable key={row.key} onPress={() => set("kind", row.key)} accessibilityRole="radio" accessibilityState={{ selected: on }}
                  accessibilityLabel={`${row.label}: ${row.hint}`} style={[styles.option, on && styles.optionOn]} testID={`duty-request-kind-${row.key}`}>
                  <Body style={[styles.strong, on && styles.on]}>{row.label}</Body>
                  <Muted>{row.hint}</Muted>
                </Pressable>
              );
            })}
          </View>

          {kind.key === "time" ? (
            <View style={styles.group} testID="duty-request-time">
              {days.length > 1 ? (
                <ChipRow label="Tag" value={form.event_day} onChange={(value) => set("event_day", value)} testID="duty-request-day"
                  options={days.map((day) => ({ value: day.date, label: `${dayLabel(day.date)}${day.title ? ` · ${day.title}` : ""}` }))} />
              ) : null}
              <View style={styles.pair}>
                <View style={styles.flex}>
                  <FormInput label="Von" value={form.start} onChangeText={(value) => set("start", value)} placeholder="12:00" keyboardType="numbers-and-punctuation"
                    maxLength={5} style={styles.clock} testID="duty-request-start" />
                </View>
                <View style={styles.flex}>
                  <FormInput label="Bis" value={form.end} onChangeText={(value) => set("end", value)} placeholder="16:00" keyboardType="numbers-and-punctuation"
                    maxLength={5} style={styles.clock} testID="duty-request-end" />
                </View>
              </View>
              <Muted>Über Mitternacht einfach das frühere Ende eintragen, etwa 22:00 bis 02:00.</Muted>
            </View>
          ) : null}

          {kind.key === "area" ? (
            otherAreas.length ? (
              <ChipRow label="Bereich" value={form.area_id} onChange={(value) => set("area_id", value)} testID="duty-request-area"
                options={otherAreas.map((row) => ({ value: row.id, label: row.name }))} />
            ) : <Muted>Es gibt keinen anderen Bereich.</Muted>
          ) : null}

          {kind.key === "swap" ? (
            swaps.length ? (
              <View style={styles.group}>
                <Muted style={styles.label}>Tauschen gegen</Muted>
                <Muted>Du übernimmst diesen Dienst, die andere Person deinen.</Muted>
                <View accessibilityRole="radiogroup" style={styles.options}>
                  {swaps.map((row) => {
                    const on = row.id === form.swap_shift_id;
                    const text = `${row.name} · ${dayLabel(row.event_day)} · ${rangeText(row.start_at, row.end_at)} · ${areaNames[row.area_id] || "Bereich"}`;
                    return (
                      <Pressable key={row.id} onPress={() => set("swap_shift_id", row.id)} accessibilityRole="radio" accessibilityState={{ selected: on }}
                        style={[styles.option, on && styles.optionOn]} testID={`duty-request-swap-${row.id}`}>
                        <Body style={[styles.numeric, on && styles.on]}>{text}</Body>
                      </Pressable>
                    );
                  })}
                </View>
              </View>
            ) : <Muted>Gerade gibt es keinen Dienst einer anderen Person, gegen den du tauschen könntest.</Muted>
          ) : null}

          <View style={styles.group}>
            <Muted style={styles.label}>{kind.reason ? "Grund" : "Grund (freiwillig)"}</Muted>
            <TextInput value={form.reason} onChangeText={(value) => set("reason", value.slice(0, REASON_MAX))} multiline maxLength={REASON_MAX}
              accessibilityLabel={kind.reason ? "Grund" : "Grund (freiwillig)"}
              placeholder={kind.key === "time" ? "Zum Beispiel: Ich kann erst ab 12 Uhr." : ""} placeholderTextColor={colors.muted}
              style={styles.input} testID="duty-request-reason" />
            <Muted style={styles.counter}>Sieht nur die Leitung. Noch {REASON_MAX - form.reason.length} von {REASON_MAX} Zeichen.</Muted>
          </View>

          {problem ? <Body style={styles.problem} accessibilityRole="alert" accessibilityLiveRegion="polite" testID="duty-request-problem">{problem}</Body> : null}
          <Button label={busy ? "Sende …" : "Wunsch abgeben"} onPress={() => { void submit(); }} disabled={busy} busy={busy} testID="duty-request-submit" />
          <Button label="Abbrechen" variant="quiet" arrow={false} onPress={onClose} testID="duty-request-cancel" />
        </ScrollView>
      </View>
    </View>
  );
}

function ChipRow({ label, value, options, onChange, testID }: {
  label: string; value: string; options: Array<{ value: string; label: string }>; onChange: (value: string) => void; testID: string;
}) {
  return (
    <View style={styles.group} testID={testID}>
      <Muted style={styles.label}>{label}</Muted>
      <View accessibilityRole="radiogroup" style={styles.chips}>
        {options.map((option) => {
          const on = option.value === value;
          return (
            <Pressable key={option.value} onPress={() => onChange(option.value)} accessibilityRole="radio" accessibilityState={{ selected: on }}
              style={[styles.chip, on && styles.optionOn]} testID={`${testID}-${option.value}`}>
              <Muted style={[styles.chipText, on && styles.on]}>{option.label}</Muted>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  backdrop: { backgroundColor: "rgba(0,0,0,0.7)", flex: 1, justifyContent: "flex-end" },
  sheet: { backgroundColor: colors.surface, borderColor: colors.border, borderTopLeftRadius: 14, borderTopRightRadius: 14, borderWidth: 1, maxHeight: "92%" },
  content: { gap: 14, padding: 18, paddingBottom: 30 },
  top: { flexDirection: "row", gap: 12 },
  flex: { flex: 1, gap: 4 },
  label: { color: colors.white, fontWeight: "800" },
  group: { gap: 8 },
  options: { gap: 8 },
  // Tippfläche ab 48 Punkten (a11y-Prüfung).
  option: { borderColor: colors.border, borderRadius: radius.sm, borderWidth: 1, gap: 2, minHeight: 48, paddingHorizontal: 12, paddingVertical: 10 },
  optionOn: { backgroundColor: "rgba(35,170,225,0.12)", borderColor: colors.cyan },
  strong: { color: colors.white, fontWeight: "700" },
  on: { color: colors.cyan },
  numeric: { ...numeric, color: colors.white },
  pair: { flexDirection: "row", gap: 12 },
  clock: { ...numeric },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderColor: colors.border, borderRadius: 999, borderWidth: 1, justifyContent: "center", minHeight: 48, paddingHorizontal: 14 },
  chipText: { fontWeight: "800" },
  input: { backgroundColor: colors.black, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, color: colors.white, minHeight: 96, padding: 10, textAlignVertical: "top" },
  counter: { ...numeric, fontSize: 12 },
  problem: { color: colors.live, fontWeight: "800" },
});

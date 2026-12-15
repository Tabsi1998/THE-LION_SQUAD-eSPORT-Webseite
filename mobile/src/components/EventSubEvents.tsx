import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { StyleSheet, View } from "react-native";
import { formatWhen } from "../lib/format";
import { parentParams, subEventLabel, subEventPlace, subEventRows, subEventSpoken, type ParentEvent, type SubEvent } from "../lib/eventParent";
import { colors, kindColors, radius, roles, typeScale } from "../theme";
import { Card } from "./Card";
import { Press, StaggerIn } from "./motion";
import { Body, Heading, Muted } from "./Text";

// Unter-Events (#2663) in der App - wie im Web (frontend/src/components/tls/EventSubEvents.jsx): Auf der Seite des
// Haupt-Events steht „Dazu gehört“, nur mit dem, was der Server dieser Person zeigt (`sub_events`). Ruhig gehalten: Titel,
// Zeit, Ort und ein Wort zur Sichtbarkeit in Gold (Verein, theme.roles.honor); die ganze Zeile öffnet das Unter-Event.
// Bewegung: die Zeilen steigen beim ersten Zeichnen leise gestaffelt auf (StaggerIn - Reanimated, nur Verschieben und
// Deckkraft), beim Antippen geben sie leicht nach (Press). „Bewegung reduzieren“: alles steht sofort und bleibt still.
// Am Unter-Event steht unter dem Titel „Teil von …“ (`parent_event`) mit dem Sprung zum Haupt-Event.

const EVENT_VIOLET = kindColors.event;
const PART_OF_SLOP = { top: 12, bottom: 12, left: 4, right: 4 };

type Props = {
  items: unknown;
  onOpen: (item: SubEvent) => void;
  now?: Date;
};

/** Der Kasten „Dazu gehört“ - ohne Unter-Events nichts, die Seite sieht dann aus wie vorher. */
export function EventSubEvents({ items, onOpen, now = new Date() }: Props) {
  const rows = subEventRows(items);
  if (!rows.length) return null;
  return (
    <Card style={styles.card} testID="event-sub-events">
      <View style={styles.titleRow}>
        <Ionicons name="albums-outline" size={18} color={roles.honor} />
        <Heading accessibilityRole="header">Dazu gehört</Heading>
      </View>
      <StaggerIn style={styles.list}>
        {rows.map((item) => <SubEventRow key={item.id} item={item} now={now} onOpen={onOpen} />)}
      </StaggerIn>
    </Card>
  );
}

function SubEventRow({ item, now, onOpen }: { item: SubEvent; now: Date; onOpen: (item: SubEvent) => void }) {
  const label = subEventLabel(item.visibility);
  const place = subEventPlace(item);
  const when = formatWhen(item.start_date, { now });
  const id = `event-sub-event-${item.slug || item.id}`;
  return (
    <Press
      onPress={() => onOpen(item)}
      accessibilityRole="link"
      accessibilityLabel={subEventSpoken(item, { now })}
      accessibilityHint="Öffnet das Event"
      style={styles.row}
      testID={id}
    >
      <View style={styles.body}>
        {label ? (
          <View style={styles.labelRow} testID={`${id}-visibility`}>
            <Ionicons name="lock-closed-outline" size={13} color={roles.honor} />
            <Muted style={styles.label}>{label}</Muted>
          </View>
        ) : null}
        <Body style={styles.name}>{item.name || "Event"}</Body>
        {when || place ? (
          <View style={styles.meta}>
            {when ? (
              <View style={styles.metaItem} testID={`${id}-when`}>
                <Ionicons name="calendar-outline" size={13} color={EVENT_VIOLET} />
                <Muted style={styles.metaText}>{when}</Muted>
              </View>
            ) : null}
            {place ? (
              <View style={styles.metaItem} testID={`${id}-place`}>
                <Ionicons name="location-outline" size={13} color={EVENT_VIOLET} />
                <Muted style={styles.metaText}>{place}</Muted>
              </View>
            ) : null}
          </View>
        ) : null}
      </View>
      <Ionicons name="arrow-forward" size={16} color="rgba(255,255,255,0.35)" />
    </Press>
  );
}

/**
 * Der Rückverweis am Unter-Event: „Teil von …“ unter dem Titel - nur, wenn der Server das Haupt-Event dieser Person zeigt.
 * Die ganze Zeile springt zum Haupt-Event; die Tippfläche reicht über `hitSlop` auf 44 Punkte, ohne den Kopf aufzublähen.
 */
export function EventPartOf({ parent, onOpen }: { parent?: ParentEvent | null; onOpen: (target: { id: string }) => void }) {
  const target = parentParams(parent);
  if (!target || !parent?.name) return null;
  return (
    <Press
      onPress={() => onOpen(target)}
      accessibilityRole="link"
      accessibilityLabel={`Teil von ${parent.name}`}
      accessibilityHint="Öffnet das Haupt-Event"
      hitSlop={PART_OF_SLOP}
      style={styles.partOf}
      testID="event-part-of"
    >
      <Ionicons name="return-up-back-outline" size={16} color={EVENT_VIOLET} />
      <Muted style={styles.partOfText}>
        Teil von <Muted style={styles.partOfLink} testID="event-part-of-link">{parent.name}</Muted>
      </Muted>
    </Press>
  );
}

const styles = StyleSheet.create({
  partOf: { alignItems: "center", alignSelf: "flex-start", flexDirection: "row", gap: 6, maxWidth: "100%" },
  partOfText: { flexShrink: 1 },
  partOfLink: { color: colors.cyan, fontWeight: "800" },
  card: { gap: 12, marginHorizontal: 18 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
  list: { gap: 8 },
  row: {
    alignItems: "center",
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 12,
    minHeight: 48,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  body: { flex: 1, gap: 4, minWidth: 0 },
  labelRow: { alignItems: "center", flexDirection: "row", gap: 6 },
  label: { color: roles.honor, fontSize: typeScale.label, fontWeight: "900", letterSpacing: 1, textTransform: "uppercase" },
  name: { fontSize: 16, fontWeight: "900", lineHeight: 21 },
  meta: { columnGap: 16, flexDirection: "row", flexWrap: "wrap", rowGap: 4 },
  metaItem: { alignItems: "center", flexDirection: "row", gap: 6, maxWidth: "100%", minWidth: 0 },
  metaText: { flexShrink: 1 },
});

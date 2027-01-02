import React from "react";
import { StyleSheet, Text, View, type StyleProp, type ViewStyle } from "react-native";
import { dateTileParts } from "../lib/format";
import { colors, kindColorsDark, numeric, radius, roles, surfaces, typeScale } from "../theme";

// Die Datums-Kachel (#1318, Fabians Variante A) wie `components/tls/DateTile.jsx` im Web: oben der Wochentag (oder
// „heute“) weiß auf der dunklen Farbe der Art, groß der Tag, darunter der Monat klein und grau. Mehrtägiges zeigt
// „30.–2.“ und beide Monate. Dieselben Fälle und Breiten wie im Web (frontend/src/lib/dateTile.cases.json,
// lib/dateTile.test.ts). Nur die kleinen Schriften stehen auf 12 Punkten statt 10/11 px - kleiner schreibt die App nie.

export type DateTileKind = "event" | "tournament" | "fastlap" | "club";
export type DateTileSize = "sm" | "md" | "lg";
/** Was eine Zeile der Kachel gibt: Beginn, bei Mehrtägigem das Ende, `multi` für zusammengefasste Tage unter 24 Stunden. */
export type DateTileSpan = { start?: string | null; end?: string | null; multi?: boolean };

/** Breite, Tag, Tag mehrtägig, Kopf und Monat in Punkten - die Breiten und der Tag wie im Web. */
export const DATE_TILE_SIZES: Record<DateTileSize, { width: number; day: number; dayMulti: number; head: number; month: number }> = {
  sm: { width: 44, day: 20, dayMulti: typeScale.label, head: typeScale.label, month: typeScale.label },
  md: { width: 52, day: 24, dayMulti: 13, head: typeScale.label, month: typeScale.label },
  lg: { width: 64, day: 28, dayMulti: 16, head: typeScale.label, month: typeScale.label },
};

// Eine Liga zählt als Turnier, Unbekanntes als Event - wie `kinds` in dateTile.cases.json.
const KINDS: Record<string, DateTileKind> = { event: "event", tournament: "tournament", league: "tournament", fastlap: "fastlap", club: "club" };

/** Die Art eines Termins als Farbe des Kopfs. */
export function dateTileKind(kind?: string | null): DateTileKind {
  return (kind && KINDS[kind]) || "event";
}

// Die Kachel hat eine feste Breite: mit sehr großer Systemschrift wächst die Schrift nur ein Stück mit und passt sich an.
const MAX_SCALE = 1.3;

/**
 * Die Kachel links in einer Termin-Zeile. Vorlesehilfen hören das ganze Datum („Freitag, 30. November“); steht sie in
 * einer Karte, die selbst einen Satz vorliest, sagt `decorative` nichts doppelt. `multi` erzwingt den Zeitraum bis `end`
 * auch unter 24 Stunden. Ohne gültiges Datum kommt nichts.
 */
export function DateTile({
  start,
  end,
  multi = false,
  kind = "event",
  size = "md",
  decorative = false,
  now,
  style,
  testID,
}: {
  start?: string | null;
  end?: string | null;
  multi?: boolean;
  kind?: string | null;
  size?: DateTileSize;
  decorative?: boolean;
  now?: Date | string;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}) {
  const parts = dateTileParts(start, end, { now, multi });
  if (!parts) return null;
  const art = dateTileKind(kind);
  const measure = DATE_TILE_SIZES[size] || DATE_TILE_SIZES.md;
  const fit = { numberOfLines: 1, adjustsFontSizeToFit: true, maxFontSizeMultiplier: MAX_SCALE } as const;
  return (
    <View
      style={[styles.tile, { width: measure.width }, style]}
      accessible={!decorative}
      accessibilityLabel={decorative ? undefined : parts.label}
      importantForAccessibility={decorative ? "no-hide-descendants" : "yes"}
      accessibilityElementsHidden={decorative}
      testID={testID}
    >
      <View style={[styles.head, { backgroundColor: kindColorsDark[art] }]} testID={testID ? `${testID}-head` : undefined}>
        <Text {...fit} style={[styles.headText, { fontSize: measure.head }]}>{parts.head}</Text>
      </View>
      <Text {...fit} style={[styles.day, { fontSize: parts.multi ? measure.dayMulti : measure.day, lineHeight: Math.round(measure.day * 1.2) }]} testID={testID ? `${testID}-day` : undefined}>
        {parts.day}
      </Text>
      <Text {...fit} style={[styles.month, { fontSize: measure.month }]}>{parts.month}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    alignSelf: "flex-start",
    backgroundColor: surfaces.s3,
    borderColor: "rgba(255,255,255,0.12)",
    borderRadius: radius.sm,
    borderWidth: 1,
    flexShrink: 0,
    overflow: "hidden",
  },
  head: {
    paddingHorizontal: 2,
    paddingVertical: 1,
  },
  headText: {
    color: colors.white,
    fontWeight: "700",
    letterSpacing: 0.5,
    lineHeight: 16,
    textAlign: "center",
  },
  day: {
    ...numeric,
    color: colors.white,
    fontWeight: "800",
    paddingHorizontal: 2,
    paddingTop: 2,
    textAlign: "center",
  },
  month: {
    color: roles.muted,
    fontWeight: "600",
    lineHeight: 16,
    paddingBottom: 3,
    paddingHorizontal: 2,
    textAlign: "center",
  },
});

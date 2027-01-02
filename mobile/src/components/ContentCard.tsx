import { Ionicons } from "@expo/vector-icons";
import React, { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";
import { PRESS_SCALE } from "../lib/motion";
import { dateTileParts, formatClock, formatDate } from "../lib/format";
import { viennaDate, viennaTime } from "../lib/vienna";
import { internalLabel } from "../lib/memberArea";
import { colors, kindColors, radius, typeScale } from "../theme";
import { Body, Muted } from "./Text";
import { MediaImage } from "./MediaImage";
import { DateTile, type DateTileSpan } from "./DateTile";
import { GamePlaque } from "./GamePlaque";
import { spokenGame, type PlaqueGame } from "../lib/gamePlaque";
import { StatusBadge, statusText } from "./StatusBadge";
import { SeasonPerch } from "../seasons/anchors";
import { cardLiftTouch } from "../seasons/cardLift";
import type { StatusKindName, StatusVariant } from "../lib/statusKinds";

const PURE_DAY = /^\d{4}-\d{2}-\d{2}$/;

export type ContentCardKind = "event" | "fastlap" | "news" | "team" | "tournament";

// Die ganze Karte ist tippbar; einen zweiten Knopf "Details" darunter gibt
// es nicht mehr (#248). `secondaryLabel` ist ein zweiter Status, etwa die
// eigene Anmeldung; `secondaryKind` ist seine Art (#1306, sonst „Du bist dabei“),
// `labelKind`/`labelVariant` die Art des ersten Schilds, wenn kein Zustand dasteht. `visibility` members/internal zeigt „Intern“ bzw.
// „Vorstand“ in Gold - so erkennt man Vereinsinhalte in der Liste (#342).
export function ContentCard({
  compact = false,
  date,
  description,
  detail,
  game,
  image,
  kind,
  label,
  labelKind,
  labelVariant,
  onPress,
  perch,
  phase,
  secondaryKind = "joined",
  secondaryLabel,
  status,
  tile,
  title,
  visibility,
}: {
  compact?: boolean;
  date?: string | null;
  description?: string | null;
  detail?: string | null;
  /** Spiel-Plakette (#1317): das Spiel als Kürzel auf seiner Farbe - statt einer Kopie des Covers. */
  game?: PlaqueGame;
  image?: string | null;
  kind: ContentCardKind;
  label?: string | null;
  labelKind?: StatusKindName;
  labelVariant?: StatusVariant;
  onPress?: () => void;
  /**
   * Ein Platz für die Jahreszeiten (Ostereier, #647) - die Karte schneidet ab, Eier liegen innen in der Ecke. Ein Tippen
   * lässt die Deko an dieser Karte reagieren (#1087); geöffnet wird weiter wie bisher.
   */
  perch?: string;
  phase?: { label?: string | null; state?: string | null } | string | null;
  secondaryKind?: StatusKindName;
  secondaryLabel?: string | null;
  status?: string | null;
  /**
   * Datums-Kachel (#1318) links in der Karte - für Termin-Listen (Events-Tab, Home). Daneben steht dann nur noch die
   * Uhrzeit; das ganze Datum liest die Karte im Satz vor, mehrtägig den Zeitraum der Kachel.
   */
  tile?: DateTileSpan | null;
  title?: string | null;
  visibility?: string | null;
}) {
  const accent = accentForKind(kind);
  const body = stripText(description || detail || "");
  const internal = internalLabel({ visibility });
  // Steht statt des Banners die große Plakette (vor dem Messen oder weil es nicht lädt), dann nicht noch einmal klein in
  // der Zeile (#1317).
  const [fallbackShown, setFallbackShown] = useState(true);
  const span = tile ? dateTileParts(tile.start, tile.end, { multi: tile.multi }) : null;
  const withTile = Boolean(span);
  // Neben der Kachel nur die Uhrzeit: ein reiner Kalendertag und Mehrtägiges haben keine (den Zeitraum zeigt die Kachel).
  const when = span ? (span.multi || PURE_DAY.test(String(date || "").trim()) ? "" : formatClock(date)) : date ? formatDate(date) : "";
  const content = (
    <>
      {withTile ? <DateTile start={tile?.start} end={tile?.end} multi={tile?.multi} kind={kind} decorative style={styles.tile} testID="content-date-tile" /> : null}
      <MediaImage
        uri={image}
        style={[styles.image, (compact || withTile) && styles.compactImage]}
        onFallbackChange={setFallbackShown}
        fallback={game ? <GamePlaque game={game} size={44} decorative testID="content-game-plaque" /> : <Ionicons name={iconForKind(kind)} color={accent} size={24} />}
      />
      <View style={[styles.body, compact && styles.compactBody]}>
        <View style={styles.kindRow}>
          <Ionicons name={iconForKind(kind)} color={accent} size={13} />
          <Muted style={[styles.kind, { color: accent }]}>{labelForKind(kind)}</Muted>
          {internal ? <Muted style={styles.internal} testID="content-internal">{internal}</Muted> : null}
          {game && image && !fallbackShown ? <GamePlaque game={game} size={20} decorative style={styles.kindPlaque} testID="content-game-plaque" /> : null}
        </View>
        <Body numberOfLines={compact ? 2 : 3} style={styles.title}>{title || labelForKind(kind)}</Body>
        <View style={styles.metaRow}>
          {when ? <Muted testID={withTile ? "content-clock" : undefined}>{when}</Muted> : null}
          {label || phase || status ? <StatusBadge kind={labelKind} variant={labelVariant} label={label} phase={phase} status={status} /> : null}
          {secondaryLabel ? <StatusBadge kind={secondaryKind} label={secondaryLabel} testID="content-own-status" /> : null}
        </View>
        {body ? <Muted numberOfLines={2}>{body}</Muted> : null}
      </View>
      {onPress ? <Ionicons name="chevron-forward" color={colors.muted} size={16} /> : null}
      {perch ? <SeasonPerch id={perch} kind="card" clip /> : null}
    </>
  );

  // Vorlesen (#1155): die Karte klingt wie ein Satz - „Turnier, FC 26 Cup, Samstag, 23. Mai, 18:00 Uhr, Anmeldung offen“ -
  // statt Stück für Stück.
  // Mehrtägig liest die Karte den Zeitraum der Kachel („Freitag, 27. November bis Sonntag, 29. November“), nicht nur einen Tag.
  const sentence = cardSentence({ kind, title, game: spokenGame(game), date, spokenDate: span?.multi ? span.label : null, phase, label, status, secondaryLabel, internal });
  if (!onPress) return <View style={styles.card} accessible accessibilityLabel={sentence} {...cardLiftTouch(perch)}>{content}</View>;
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={sentence} testID="content-card" style={({ pressed }) => [styles.card, pressed && styles.pressed]} {...cardLiftTouch(perch)}>
      {content}
    </Pressable>
  );
}

/** Das Datum zum Vorlesen: „Samstag, 23. Mai, 18:00 Uhr“ (ohne Uhrzeit, wenn es Mitternacht ist). */
export function spokenWhen(value?: string | null): string {
  if (!value) return "";
  const day = viennaDate(value, { weekday: "long", day: "numeric", month: "long" });
  const time = viennaTime(value, { hour: "2-digit", minute: "2-digit" });
  return time && time !== "00:00" ? `${day}, ${time} Uhr` : day;
}

/** Eine Karte als ein Satz (#1155): Art, Titel, Spiel (#1317), Datum, Zustand, eigener Zustand, intern. */
export function cardSentence({ kind, title, game, date, spokenDate, phase, label, status, secondaryLabel, internal }: { kind: ContentCardKind; title?: string | null; game?: string | null; date?: string | null; spokenDate?: string | null; phase?: { label?: string | null; state?: string | null } | string | null; label?: string | null; status?: string | null; secondaryLabel?: string | null; internal?: string | null }): string {
  // Wie die Karte selbst: ein Zustand nur, wenn einer da ist (der Chip steht sonst nicht).
  const state = label || phase || status ? statusText({ label, phase, status }) : "";
  return [labelForKind(kind), title, game, spokenDate || spokenWhen(date), state, secondaryLabel, internal].map((part) => String(part || "").trim()).filter(Boolean).join(", ");
}

function labelForKind(kind: ContentCardKind) {
  if (kind === "event") return "Event";
  if (kind === "fastlap") return "Fast Lap";
  if (kind === "news") return "News";
  if (kind === "team") return "Team";
  return "Turnier";
}

function iconForKind(kind: ContentCardKind) {
  if (kind === "event") return "calendar-outline";
  if (kind === "fastlap") return "speedometer-outline";
  if (kind === "news") return "newspaper-outline";
  if (kind === "team") return "people-outline";
  return "trophy-outline";
}

/** Farbe je Art (#1151): Event, Turnier und Fast Lap aus dem Thema - wie im Kalender und im Web. */
function accentForKind(kind: ContentCardKind) {
  if (kind === "event") return kindColors.event;
  if (kind === "fastlap") return kindColors.fastlap;
  if (kind === "news") return colors.cyan;
  if (kind === "team") return colors.success;
  return kindColors.tournament;
}

function stripText(value: string) {
  return value.replace(/<[^>]+>/g, " ").replace(/[#*_`]/g, "").replace(/\s+/g, " ").trim();
}

const styles = StyleSheet.create({
  card: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.04)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    overflow: "hidden",
    paddingRight: 10,
  },
  // Die Kachel steht im Rand der Karte, das Bild rückt daneben und wird kleiner - die Zeile bleibt am Handy schmal.
  tile: {
    alignSelf: "center",
    marginLeft: 10,
  },
  image: {
    borderRadius: 0,
    borderWidth: 0,
    height: 104,
    width: 104,
  },
  compactImage: {
    height: 78,
    width: 78,
  },
  body: {
    flex: 1,
    gap: 3,
    minWidth: 0,
    paddingVertical: 10,
  },
  compactBody: {
    paddingVertical: 8,
  },
  kindRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 5,
  },
  // Die Plakette steht sonst oben links (alignSelf: flex-start) - im Bildfeld gehört sie in die Mitte.
  kindPlaque: {
    marginLeft: 4,
  },
  kind: {
    fontSize: typeScale.label,
    fontWeight: "900",
    textTransform: "uppercase",
  },
  internal: {
    backgroundColor: "rgba(255, 215, 0, 0.14)",
    borderColor: "rgba(255, 215, 0, 0.4)",
    borderRadius: radius.lg,
    borderWidth: 1,
    color: colors.gold,
    fontSize: typeScale.label,
    fontWeight: "900",
    lineHeight: 14,
    marginLeft: 4,
    paddingHorizontal: 5,
    textTransform: "uppercase",
  },
  metaRow: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 7,
  },
  // Beim Antippen gibt die Karte leicht nach - wie im Web der Knopf (#1085).
  pressed: {
    opacity: 0.85,
    transform: [{ scale: PRESS_SCALE }],
  },
  title: {
    fontWeight: "900",
  },
});

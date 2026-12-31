import React, { useId } from "react";
import { StyleSheet, Text, View, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import { plaqueLook, type PlaqueGame, type PlaqueSize } from "../lib/gamePlaque";
import { colors, radius, typeScale } from "../theme";

/**
 * Spiel-Plakette (#1317): das Kürzel des Spiels auf seiner Farbe - wie `components/tls/GamePlaque.jsx` im Web. Größen 20,
 * 24, 34 und 44, Ecken 6, Verlauf 135° zu einem dunkleren Ton, feine helle Innenlinie. Vorleseprogramme hören den vollen
 * Spielnamen; steht der Name schon daneben (`decorative`), schweigt die Plakette.
 */
export function GamePlaque({ game, size = 24, decorative = false, style, testID }: { game: PlaqueGame; size?: PlaqueSize; decorative?: boolean; style?: StyleProp<ViewStyle>; testID?: string }) {
  const gradientId = `plaque-${useId().replace(/[^A-Za-z0-9_-]/g, "")}`;
  if (!game) return null;
  const look = plaqueLook(game, size);
  const a11y = decorative
    ? { accessible: false, accessibilityElementsHidden: true, importantForAccessibility: "no-hide-descendants" as const }
    : { accessible: true, accessibilityRole: "image" as const, accessibilityLabel: look.name };
  return (
    <View
      {...a11y}
      testID={testID}
      style={[styles.plaque, { height: look.size, minWidth: look.size, borderRadius: look.radius, paddingHorizontal: Math.round(look.size / 8), backgroundColor: look.color }, style]}
    >
      <Svg style={StyleSheet.absoluteFill} width="100%" height="100%" preserveAspectRatio="none">
        <Defs>
          <LinearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0" stopColor={look.color} />
            <Stop offset="1" stopColor={look.end} />
          </LinearGradient>
        </Defs>
        <Rect x="0" y="0" width="100%" height="100%" rx={look.radius} ry={look.radius} fill={`url(#${gradientId})`} />
      </Svg>
      <View pointerEvents="none" style={[StyleSheet.absoluteFill, styles.innerLine, { borderRadius: look.radius }]} />
      {/* Das Kürzel wächst mit großer Systemschrift bis 1,5-fach mit - so passt es in jede Höhe (20 bis 44), die Plakette
          wird nur breiter. Wird es zu eng, schrumpft es, statt mit „…“ abzubrechen. */}
      <Text maxFontSizeMultiplier={1.5} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.7} style={[styles.label, { color: look.inkColor, fontSize: look.fontSize, lineHeight: Math.round(look.fontSize * 1.15) }]}>
        {look.label}
      </Text>
    </View>
  );
}

/** Plakette mit Namen in einer Pille (Profil): der Name steht als Text, die Plakette ist Schmuck. */
export function GamePlaquePill({ game, size = 20, testID }: { game: PlaqueGame; size?: PlaqueSize; testID?: string }) {
  if (!game) return null;
  const look = plaqueLook(game, size);
  return (
    <View testID={testID} accessible accessibilityLabel={look.name} style={styles.pill}>
      <GamePlaque game={game} size={size} decorative />
      <Text numberOfLines={1} style={styles.pillText}>{look.name}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  // Kein eigenes `alignSelf`: in den Zeilen (Titel, Art, Pille) steht die Plakette so mittig, auch wenn der Titel umbricht.
  plaque: {
    alignItems: "center",
    flexShrink: 0,
    justifyContent: "center",
    overflow: "hidden",
  },
  innerLine: {
    borderColor: "rgba(255, 255, 255, 0.18)",
    borderWidth: 1,
  },
  label: {
    fontWeight: "800",
    letterSpacing: 0.2,
    textAlign: "center",
  },
  pill: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: "rgba(255, 255, 255, 0.05)",
    borderColor: "rgba(255, 255, 255, 0.1)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 6,
    maxWidth: "100%",
    paddingLeft: 2,
    paddingRight: 10,
    paddingVertical: 2,
  },
  pillText: {
    color: colors.white,
    flexShrink: 1,
    fontSize: typeScale.label,
  },
});

import React, { useState } from "react";
import { PixelRatio, StyleSheet, Text, View, type LayoutChangeEvent, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Defs, LinearGradient, Path, Rect, Stop } from "react-native-svg";
import { avatarInitials, avatarTone } from "../lib/avatarPlaceholder";
import { roles } from "../theme";
import { MediaImage, type UploadWidth } from "./MediaImage";

type Props = {
  uri?: string | null;
  name?: string | null;
  /** Konto-ID: die Farbe bleibt beim Umbenennen gleich. Ohne Konto zählt der Name. */
  id?: string | null;
  /** Durchmesser in Punkten (24, 32, 40, 48, 96). Ohne `size` füllt der Platzhalter die Fläche um sich. */
  size?: number;
  /** Vereinsmitglied: kleine goldene Krone unten rechts - nur, wo die Mitgliedschaft schon sichtbar ist. */
  member?: boolean;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/**
 * Profilbild oder Platzhalter, überall gleich (#1319, wie components/tls/Avatar.jsx im Web): das Foto, wenn es da ist;
 * sonst zwei Buchstaben auf einem dunklen Verlauf in der Farbe des Kontos.
 */
export function Avatar({ uri, name, id, size, member = false, style, testID }: Props) {
  const [measured, setMeasured] = useState(0);
  const side = size ?? measured;
  const tone = avatarTone({ id, name });
  const gradientId = `tls-avatar-${tone.key}`;
  const onLayout = size ? undefined : (event: LayoutChangeEvent) => setMeasured(Math.round(event.nativeEvent.layout.width));
  const letters = (
    <View style={StyleSheet.absoluteFill} testID={testID ? `${testID}-initials` : undefined} nativeID={`avatar-tone-${tone.key}`} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Svg width="100%" height="100%" style={StyleSheet.absoluteFill}>
        <Defs>
          <LinearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0" stopColor={tone.from} />
            <Stop offset="1" stopColor={tone.to} />
          </LinearGradient>
        </Defs>
        <Rect x="0" y="0" width="100%" height="100%" fill={`url(#${gradientId})`} />
      </Svg>
      <View style={styles.center}>
        {side > 0 ? (
          // Der Kreis wächst nicht mit der Schriftgröße - die zwei Buchstaben bleiben darin und werden eher kleiner.
          <Text maxFontSizeMultiplier={1} adjustsFontSizeToFit numberOfLines={1} style={[styles.letters, { color: tone.ink, fontSize: Math.round(side * (size ? 0.4 : 0.34)), lineHeight: Math.round(side * (size ? 0.5 : 0.44)) }]}>
            {avatarInitials(name)}
          </Text>
        ) : null}
      </View>
    </View>
  );
  // Krone: am kleinen Bild gut ein Drittel, im großen Level-Rahmen ein Fünftel des Durchmessers (höchstens 44).
  const crown = size ? Math.max(12, Math.min(28, Math.round(side * 0.36))) : Math.max(12, Math.min(44, Math.round(side * 0.2)));
  return (
    <View
      onLayout={onLayout}
      style={[size ? { width: size, height: size } : styles.fill, style]}
      testID={testID}
    >
      <View style={[styles.round, { borderRadius: side ? side / 2 : 9999 }]}>
        {/* Mit fester Größe gleich die passende Fassung, ohne erst zu messen (kein Aufblitzen der Buchstaben). */}
        <MediaImage uri={uri} style={styles.shell} width={size ? photoWidth(size) : undefined} fallback={letters} />
      </View>
      {member && side > 0 ? (
        <View
          style={[styles.crown, { width: crown, height: crown, borderRadius: crown / 2 }, size ? styles.crownOut : styles.crownIn]}
          accessible
          accessibilityLabel="Vereinsmitglied"
          testID={testID ? `${testID}-crown` : undefined}
        >
          <CrownGlyph size={Math.round(crown * 0.68)} />
        </View>
      ) : null}
    </View>
  );
}

/** Die kleinste Fassung des Servers für diesen Durchmesser (wie widthForLayout in MediaImage, das viele Tests nachstellen). */
function photoWidth(size: number): UploadWidth {
  const px = Math.ceil(size * PixelRatio.get());
  return px <= 160 ? 160 : px <= 320 ? 320 : 400;
}

/** Kleine Krone in Gold (Gold = Mitgliedschaft, #1305). */
function CrownGlyph({ size }: { size: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path d="M3 18h18l-1.5-10-4.5 4-3-7-3 7-4.5-4L3 18z" fill={roles.honor} />
    </Svg>
  );
}

const styles = StyleSheet.create({
  fill: { width: "100%", height: "100%" },
  // Ohne den grauen Grund und Rand von MediaImage - der Verlauf füllt den Kreis bis zum Rand.
  shell: { width: "100%", height: "100%", backgroundColor: "transparent", borderWidth: 0 },
  round: { position: "absolute", top: 0, right: 0, bottom: 0, left: 0, overflow: "hidden" },
  center: { position: "absolute", top: 0, right: 0, bottom: 0, left: 0, alignItems: "center", justifyContent: "center" },
  letters: { fontWeight: "800", letterSpacing: 0, textAlign: "center" },
  crown: {
    alignItems: "center",
    backgroundColor: "#0A0A0A",
    borderColor: roles.honor,
    borderWidth: 1,
    justifyContent: "center",
    position: "absolute",
  },
  crownOut: { bottom: -2, right: -2 },
  // Im Rahmen innen auf dem Kreis (45°-Punkt liegt bei knapp 15 % vom Rand), nicht in der Ecke unter dem Rahmen.
  crownIn: { bottom: "9%", right: "9%" },
});

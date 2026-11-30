import React from "react";
import { StyleSheet, View } from "react-native";
import { useVibrationOn } from "../lib/vibration";
import { Card } from "./Card";
import { selectFeedback } from "./motion/Press";
import { SegmentedTabs } from "./SegmentedTabs";
import { Body, Muted } from "./Text";

// Schalter „Vibration“ (#1168) unter Einstellungen → Darstellung - je Gerät, Standard an. Gilt für alles, was die App
// selbst vibrieren lässt: Turnier-Momente (Aufruf, Check-in, Ergebnis, Sieg), Zeremonien, Antippen und Saison-Deko.

export const VIBRATION_ITEMS: Array<{ key: "on" | "off"; label: string }> = [
  { key: "on", label: "An" },
  { key: "off", label: "Aus" },
];

export function VibrationSetting() {
  const [on, setOn] = useVibrationOn();
  return (
    <Card testID="vibration-setting">
      <Body style={styles.title}>Vibration</Body>
      <Muted style={styles.hint}>
        Kurze Muster bei wichtigen Momenten am Turniertag – Aufruf, Check-in, Ergebnis, Sieg – und ein leichtes Feedback beim
        Antippen. Bei „Aus“ vibriert die App nie; ist am Handy die Vibration aus, bleibt es ohnehin still.
      </Muted>
      <View testID="vibration-setting-switch">
        <SegmentedTabs
          items={VIBRATION_ITEMS}
          value={on ? "on" : "off"}
          onChange={(value) => {
            setOn(value === "on");
            // Einschalten spürt man gleich einmal - im selben Moment, in dem der Schalter umspringt.
            if (value === "on") selectFeedback();
          }}
          style={styles.tabs}
        />
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  title: { fontWeight: "700" },
  hint: { marginTop: 4 },
  tabs: { marginTop: 10 },
});

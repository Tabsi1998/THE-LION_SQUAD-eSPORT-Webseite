import React from "react";
import { Platform, StyleSheet, View } from "react-native";
import { useCallSound, type CallSound } from "../notifications/callSound";
import { Card } from "./Card";
import { selectFeedback } from "./motion/Press";
import { SegmentedTabs } from "./SegmentedTabs";
import { Body, Muted } from "./Text";

// Aufruf-Ton (#1164) unter Einstellungen → Benachrichtigungen - je Gerät, Standard „Eigener Gong“. Nur unter Android: Der
// Ton hängt dort am Kanal. iOS kennt keine Kanäle, dort ändert die Wahl nichts - also steht sie auch nicht da.

export const CALL_SOUND_ITEMS: Array<{ key: CallSound; label: string }> = [
  { key: "gong", label: "Eigener Gong" },
  { key: "plain", label: "Normaler Ton" },
];

export function CallSoundSetting() {
  const [sound, setSound] = useCallSound();
  if (Platform.OS !== "android") return null;
  return (
    <Card testID="call-sound-setting">
      <Body style={styles.title}>Aufruf-Ton</Body>
      <Muted style={styles.hint}>
        So klingt „Du bist dran“, „Match startet jetzt“ und die Erinnerung vor dem Spiel – der eigene Gong oder der normale Ton
        deines Handys. Die Wahl gilt für dieses Handy. Lautstärke und Vibration stellst du in den Handy-Einstellungen beim
        Kanal Aufrufe & Spielstart ein.
      </Muted>
      <View testID="call-sound-setting-switch">
        <SegmentedTabs
          items={CALL_SOUND_ITEMS}
          value={sound ?? "gong"}
          onChange={(value) => {
            setSound(value);
            selectFeedback();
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

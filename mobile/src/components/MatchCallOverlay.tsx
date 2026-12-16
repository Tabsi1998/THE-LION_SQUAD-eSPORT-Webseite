import { Ionicons } from "@expo/vector-icons";
import { activateKeepAwakeAsync, deactivateKeepAwake } from "expo-keep-awake";
import React, { useEffect, useState } from "react";
import { Modal, ScrollView, StyleSheet, View } from "react-native";
import Svg, { Circle } from "react-native-svg";
import { countdown } from "../lib/matchCall";
import { callRingShare, type MatchCallCard } from "../lib/matchCallAlert";
import { colors, numeric } from "../theme";
import { Button } from "./Button";
import { useReduceMotion } from "./motion/useReduceMotion";
import { Body, Heading, Muted, Title } from "./Text";

// Aufruf-Karte der App (#1164): „Du bist dran: PC 3“ groß über der App - Station, Gegner bzw. Durchgang (der Text vom
// Server), ein Countdown-Ring bis „antreten bis“ und danach „Jetzt geht es los“. Solange die Karte steht, bleibt der
// Bildschirm an (expo-keep-awake). Sie kommt, wenn der Aufruf bei offener App eintrifft oder man die Benachrichtigung
// antippt, und geht mit „Verstanden“, Rücknahme oder Spielstart (NotificationContext). Wie die Karte der Website
// (frontend/src/components/tls/MatchCallAlertCard.jsx).
// Bewegung: Der Ring läuft mit der Zeit leer. Mit „Bewegung reduzieren“ steht er voll, nur die Zahl zählt.
// Der Ton kommt mit der Benachrichtigung selbst (Kanal „Aufrufe & Spielstart“, Gong oder normaler Ton) - die Karte spielt
// keinen zweiten.

export const KEEP_AWAKE_TAG = "match-call";

const SIZE = 168;
const STROKE = 10;
const RADIUS = (SIZE - STROKE) / 2;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export function MatchCallOverlay({ card, onOpen, onClose }: { card: MatchCallCard; onOpen: () => void; onClose: () => void }) {
  const reduceMotion = useReduceMotion();
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [card.id]);

  // Bildschirm an, solange die Karte steht - auch über die Frist hinaus, bis das Spiel startet oder man sie schließt.
  useEffect(() => {
    void activateKeepAwakeAsync(KEEP_AWAKE_TAG).catch(() => {});
    return () => {
      void Promise.resolve(deactivateKeepAwake(KEEP_AWAKE_TAG)).catch(() => {});
    };
  }, []);

  const left = countdown(card.dueAt, now);
  const share = reduceMotion ? 1 : callRingShare(card, now);
  const label = left.seconds === null ? "" : left.done ? "Jetzt geht es los" : `Noch ${left.text} bis zum Antreten`;

  return (
    <Modal visible transparent statusBarTranslucent animationType={reduceMotion ? "none" : "fade"} onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <ScrollView contentContainerStyle={styles.scroll} bounces={false}>
          <View style={styles.card} accessibilityRole="alert" accessibilityViewIsModal testID="match-call-overlay">
            <View style={styles.eyebrowRow}>
              <Ionicons name="notifications" color={colors.cyan} size={16} />
              <Muted style={styles.eyebrow}>AUFRUF</Muted>
            </View>
            <Title style={styles.station} testID="match-call-overlay-station">{"Du bist dran: "}{card.station}</Title>

            <View style={styles.ring} testID="match-call-overlay-countdown" accessible accessibilityLabel={label || "Jetzt"}>
              <Svg width={SIZE} height={SIZE} style={styles.ringSvg}>
                <Circle cx={SIZE / 2} cy={SIZE / 2} r={RADIUS} stroke="rgba(255,255,255,0.12)" strokeWidth={STROKE} fill="none" />
                <Circle
                  cx={SIZE / 2}
                  cy={SIZE / 2}
                  r={RADIUS}
                  stroke={colors.cyan}
                  strokeWidth={STROKE}
                  strokeLinecap="round"
                  fill="none"
                  strokeDasharray={`${CIRCUMFERENCE} ${CIRCUMFERENCE}`}
                  strokeDashoffset={CIRCUMFERENCE * (1 - share)}
                  testID="match-call-ring-bar"
                />
              </Svg>
              <View style={styles.ringCenter}>
                {left.seconds === null ? (
                  <Heading>Jetzt</Heading>
                ) : left.done ? (
                  <Heading style={styles.go}>Los</Heading>
                ) : (
                  <>
                    <Muted>noch</Muted>
                    <Title style={styles.clock} testID="match-call-overlay-clock">{left.text}</Title>
                  </>
                )}
              </View>
            </View>

            <Heading style={styles.center}>{left.done ? "Jetzt geht es los" : "Bitte jetzt zur Station"}</Heading>
            {card.body ? <Body style={styles.body}>{card.body}</Body> : null}

            <View style={styles.actions}>
              <Button label="Zum Spiel" onPress={onOpen} testID="match-call-overlay-open" />
              <Button label="Verstanden" variant="secondary" onPress={onClose} testID="match-call-overlay-close" />
            </View>
          </View>
        </ScrollView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.82)" },
  scroll: { flexGrow: 1, justifyContent: "center", padding: 18 },
  card: {
    alignItems: "center",
    alignSelf: "center",
    backgroundColor: "#0A0A0A",
    borderColor: "rgba(35,170,225,0.6)",
    borderRadius: 8,
    borderWidth: 1,
    gap: 12,
    maxWidth: 440,
    paddingHorizontal: 20,
    paddingVertical: 24,
    width: "100%",
  },
  eyebrowRow: { alignItems: "center", flexDirection: "row", gap: 6 },
  eyebrow: { color: colors.cyan, fontWeight: "800", letterSpacing: 1.2 },
  station: { textAlign: "center" },
  ring: { alignItems: "center", height: SIZE, justifyContent: "center", marginVertical: 6, width: SIZE },
  ringSvg: { position: "absolute", transform: [{ rotate: "-90deg" }] },
  ringCenter: { alignItems: "center", justifyContent: "center" },
  clock: { ...numeric },
  go: { color: colors.cyan },
  center: { textAlign: "center" },
  body: { color: "rgba(255,255,255,0.72)", textAlign: "center" },
  actions: { alignSelf: "stretch", gap: 10, marginTop: 6 },
});

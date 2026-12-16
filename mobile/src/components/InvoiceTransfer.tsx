import { Ionicons } from "@expo/vector-icons";
import * as Clipboard from "expo-clipboard";
import React, { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, StyleSheet, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withTiming } from "react-native-reanimated";
import { epcPayload, transferLines, transferSummary, type InvoiceTransfer, type TransferLine } from "../lib/epcQr";
import { colors, motion, radius, typeScale } from "../theme";
import { Glow, Press, tapFeedback, useReduceMotion } from "./motion";
import { QrCode } from "./QrCode";
import { Body, Muted } from "./Text";

// Zahlungsangaben (#1244) in der App - wie im Web (components/tls/InvoiceTransfer.jsx): bei einer offenen Rechnung die
// Angaben für eine Überweisung, je Zeile „Kopieren“. Am Handy zahlt man im selben Gerät - einen Code kann es sich nicht
// selbst zeigen. Deshalb stehen die Kopier-Zeilen vorne; der Zahlungs-QR-Code („GiroCode“) klappt nur für ein zweites
// Gerät auf. Die Angaben nennt der Server (`transfer`), den Code baut die App (lib/epcQr, QrCode ohne Bild vom Server).
// Bewegung: die kopierte Zeile leuchtet einmal grün auf, der Haken springt leicht ein; der Pfeil am Aufklappen dreht sich.
// „Bewegung reduzieren“: Haken und Text wechseln ohne Bewegung.

const COPIED_MS = 1800;
const EASE_OUT = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

/** Die Kopier-Zeilen - unter der Rechnung. Nichts, wenn der Server keine Angaben nennt. */
export function TransferLines({ invoiceKey, transfer }: { invoiceKey: string; transfer: InvoiceTransfer | null | undefined }) {
  const [copied, setCopied] = useState<{ key: string; at: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  const lines = transferLines(transfer);
  if (!lines.length) return null;

  const copy = async (line: TransferLine) => {
    try {
      const ok = await Clipboard.setStringAsync(line.copy);
      if (ok === false) throw new Error("clipboard");
      tapFeedback();
      setFailed(false);
      setCopied({ key: line.key, at: Date.now() });
      AccessibilityInfo.announceForAccessibility?.(`${line.label} kopiert`);
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(null), COPIED_MS);
    } catch {
      setFailed(true);
    }
  };

  return (
    <View style={styles.lines} testID={`invoice-transfer-${invoiceKey}`}>
      <Muted style={styles.label}>Selbst überweisen</Muted>
      {lines.map((line) => {
        const done = copied?.key === line.key;
        return (
          <View key={line.key} style={styles.line}>
            <Glow trigger={done ? copied?.at : null} tone="ok" peak={0.18} radius={radius.lg} />
            <View style={styles.flex}>
              <Muted style={styles.lineLabel}>{line.label}</Muted>
              <Body selectable style={[styles.value, (line.key === "iban" || line.key === "amount") && styles.digits]} testID={`invoice-transfer-${invoiceKey}-${line.key}`}>
                {line.shown}
              </Body>
            </View>
            <Press
              onPress={() => { void copy(line); }}
              accessibilityRole="button"
              accessibilityLabel={`${line.label} kopieren`}
              style={styles.copy}
              testID={`invoice-copy-${invoiceKey}-${line.key}`}
            >
              <CopyIcon done={done} />
              <Muted style={[styles.copyText, done && styles.ok]}>{done ? "Kopiert" : "Kopieren"}</Muted>
            </Press>
          </View>
        );
      })}
      {failed ? <Muted style={styles.warn} accessibilityLiveRegion="polite" testID={`invoice-copy-failed-${invoiceKey}`}>Kopieren hat nicht geklappt – bitte den Wert lange drücken und kopieren.</Muted> : null}
    </View>
  );
}

/** Kopieren ↔ Haken: der Haken springt von 85 % auf seine Größe. */
function CopyIcon({ done }: { done: boolean }) {
  const reduce = useReduceMotion();
  const pop = useSharedValue(1);
  useEffect(() => {
    if (!done || reduce) return;
    pop.set(0.85);
    pop.set(withTiming(1, { duration: motion.fast, easing: EASE_OUT }));
  }, [done, pop, reduce]);
  const animated = useAnimatedStyle(() => ({ transform: [{ scale: pop.get() }] }));
  return (
    <Animated.View style={animated}>
      <Ionicons name={done ? "checkmark" : "copy-outline"} size={15} color={done ? colors.success : colors.cyan} />
    </Animated.View>
  );
}

/** Der Code für ein zweites Gerät - aufklappbar. Nichts, wenn die Angaben nicht ins Format passen. */
export function TransferQr({ invoiceKey, transfer }: { invoiceKey: string; transfer: InvoiceTransfer | null | undefined }) {
  const [open, setOpen] = useState(false);
  const reduce = useReduceMotion();
  const turn = useSharedValue(0);
  useEffect(() => {
    const target = open ? 1 : 0;
    turn.set(reduce ? target : withTiming(target, { duration: motion.mid, easing: EASE_OUT }));
  }, [open, reduce, turn]);
  const chevron = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.get() * 180}deg` }] }));
  const payload = epcPayload(transfer);
  if (!payload) return null;
  return (
    <View style={styles.qrWrap}>
      <Press
        onPress={() => setOpen((value) => !value)}
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        style={styles.toggle}
        testID={`invoice-qr-toggle-${invoiceKey}`}
      >
        <Ionicons name="qr-code-outline" size={16} color={colors.cyan} />
        <Body style={styles.toggleText}>QR-Code für ein zweites Gerät</Body>
        <Animated.View style={chevron}>
          <Ionicons name="chevron-down" size={16} color={colors.muted} />
        </Animated.View>
      </Press>
      {open ? (
        <QrPanel>
          <View style={styles.qr} testID={`invoice-qr-${invoiceKey}`}>
            <QrCode value={payload} size={176} label={`Zahlungs-QR-Code für die Banking-App – ${transferSummary(transfer)}`} />
            <Muted style={styles.caption}>In der Banking-App „Zahlen mit Code“ wählen und scannen.</Muted>
          </View>
        </QrPanel>
      ) : null}
    </View>
  );
}

/** Der Code blendet ein und hebt sich dabei leicht an (Deckkraft und 6 Punkte); „Bewegung reduzieren“: sofort. */
function QrPanel({ children }: { children: React.ReactNode }) {
  const reduce = useReduceMotion();
  const shown = useSharedValue(reduce ? 1 : 0);
  useEffect(() => {
    if (reduce) return;
    shown.set(withTiming(1, { duration: motion.mid, easing: EASE_OUT }));
  }, [reduce, shown]);
  const animated = useAnimatedStyle(() => ({ opacity: shown.get(), transform: [{ translateY: (1 - shown.get()) * 6 }, { scale: 0.97 + shown.get() * 0.03 }] }));
  return <Animated.View style={animated}>{children}</Animated.View>;
}

const styles = StyleSheet.create({
  lines: { borderTopColor: colors.border, borderTopWidth: 1, gap: 2, paddingTop: 10 },
  label: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 1, marginBottom: 2, textTransform: "uppercase" },
  line: { alignItems: "center", borderRadius: radius.lg, flexDirection: "row", gap: 10, minHeight: 48, paddingVertical: 4 },
  flex: { flex: 1, gap: 1, minWidth: 0 },
  lineLabel: { fontSize: 12 },
  value: { color: "rgba(255,255,255,0.9)", fontWeight: "700" },
  digits: { fontVariant: ["tabular-nums"] },
  copy: { alignItems: "center", borderColor: "rgba(255,255,255,0.18)", borderRadius: radius.lg, borderWidth: 1, flexDirection: "row", gap: 6, justifyContent: "center", minHeight: 44, minWidth: 108, paddingHorizontal: 10 },
  copyText: { color: colors.cyan, fontWeight: "800" },
  ok: { color: colors.success },
  warn: { color: colors.live, fontWeight: "800" },
  qrWrap: { gap: 10 },
  toggle: { alignItems: "center", borderColor: "rgba(255,255,255,0.18)", borderRadius: radius.lg, borderWidth: 1, flexDirection: "row", gap: 8, minHeight: 44, paddingHorizontal: 12 },
  toggleText: { color: colors.white, flex: 1, fontWeight: "700" },
  qr: { alignItems: "center", gap: 8, paddingVertical: 4 },
  caption: { maxWidth: 220, textAlign: "center" },
});

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Animated, StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useBranding } from "../branding/BrandingProvider";
import { useReduceMotion } from "./FadeIn";
import { whenPhrase, whenText, whenTickMs } from "../lib/countdownRule";
import { isStatusKind, statusKind, statusLook, STATUS_KINDS, type StatusKindName, type StatusVariant } from "../lib/statusKinds";
import { radius, roles } from "../theme";
import { Label, Muted } from "./Text";

// Ein Schild für jeden Zustand (#1306, Fabians Variante C): dieselben zehn Arten wie StatusChip im Web, aus
// lib/statusKinds (Kopie von docs/status-kinds.json). Symbol und Wort tragen den Zustand, die Farbe ist nie die einzige
// Information. Nur „Anmeldung offen“ und „Check-in offen“ sind gefüllt, „Läuft“ ist das einzige rote Schild. Der
// Countdown steht als kleiner Text daneben - nie im Schild - und rutscht darunter, wenn die Zeile zu schmal ist.

type PhaseLike = {
  countdown_kind?: string | null;
  label?: string | null;
  state?: string | null;
  target_at?: string | null;
};

// Die Symbole der Arten (im Web lucide): hier aus Ionicons, die die App schon lädt. „Frei“ (Station) zeigt den Blitz,
// weil Ionicons keinen Stecker hat.
const ICONS: Record<string, React.ComponentProps<typeof Ionicons>["name"]> = {
  clock: "time-outline",
  "user-plus": "person-add-outline",
  "circle-check": "checkmark-circle-outline",
  plug: "flash-outline",
  check: "checkmark",
  hourglass: "hourglass-outline",
  "triangle-alert": "warning-outline",
  flag: "flag-outline",
  ban: "ban-outline",
};

export function StatusBadge({
  kind: kindProp,
  label,
  meta,
  own = false,
  phase,
  status,
  style,
  testID,
  variant: variantProp,
}: {
  /** Die Art von Hand, wenn die Stelle kein gemeinsamer Zustand ist (wie `kind` an StatusChip im Web) - geht vor. */
  kind?: StatusKindName;
  /** Eigenes Wort der Stelle (z. B. vom Server) - sonst das Wort aus der Tabelle. */
  label?: string | null;
  /** Kleiner Text daneben (wie `meta` im Web), z. B. das Team - steht vor dem Countdown. */
  meta?: string | null;
  /** Die eigene Anmeldung: „Du bist dabei“ in Cyan statt „Bestätigt“ in ruhigem Grau. */
  own?: boolean;
  phase?: PhaseLike | string | null;
  status?: string | null;
  style?: StyleProp<ViewStyle>;
  testID?: string;
  /** Ruhige Spielart von Hand (sonst aus der Tabelle). */
  variant?: StatusVariant | null;
}) {
  const [now, setNow] = useState(() => Date.now());
  const { countdownDays } = useBranding();
  const targetMs = useMemo(() => targetTime(phase), [phase]);

  // Countdown nur, wenn es bald so weit ist (#1897). Die Angabe hat Minuten als kleinste Einheit: in der letzten Stunde
  // alle 15 Sekunden nachsehen, sonst jede Minute.
  useEffect(() => {
    if (!targetMs) return undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = () => {
      setNow(Date.now());
      const next = whenTickMs(targetMs);
      if (next) timer = setTimeout(tick, next);
    };
    const first = whenTickMs(targetMs);
    if (first) timer = setTimeout(tick, first);
    return () => {
      if (timer) clearTimeout(timer);
    };
  }, [targetMs]);

  const remaining = targetMs && targetMs > now ? formatRemaining(targetMs, now, phaseCountdownKind(phase), countdownDays) : "";
  const chip = statusChip({ kind: kindProp, label, own, phase, status, variant: variantProp });
  const look = statusLook(chip.kind, chip.variant);
  const side = [meta, phaseDayInfo(phase), remaining].filter(Boolean).join(" · ");
  const spoken = [chip.word, side].filter(Boolean).join(", ");
  const icon = STATUS_KINDS[chip.kind].icon;
  return (
    <View style={[styles.row, style]} accessible accessibilityLabel={spoken} testID={testID}>
      <View
        style={[
          styles.badge,
          { backgroundColor: look.fillColor, borderColor: look.borderColor, borderStyle: look.borderStyle },
        ]}
        testID="status-badge"
      >
        {icon === "live-dot" ? (
          <LiveDot color={roles.live} still={!chip.pulse} />
        ) : (
          <Ionicons name={ICONS[icon]} size={13} color={look.textColor} testID={`status-icon-${chip.kind}`} />
        )}
        {/* Normal geschrieben (#2597): Großbuchstaben nur für kurze Kürzel, der Zustand ist ein Wort oder ein halber Satz. */}
        {/* Immer eine Zeile (#1797): Android rundet die gemessene Breite ab und brach „ANGEKÜNDIGT“ vor dem letzten Buchstaben
            um. Passt der Text wirklich nicht, wird die Schrift etwas kleiner statt umzubrechen. */}
        <Label
          style={[styles.text, { color: look.textColor }, look.strike && styles.strike]}
          textBreakStrategy="simple"
          numberOfLines={1}
          adjustsFontSizeToFit
          minimumFontScale={0.8}
          testID="status-badge-text"
        >
          {chip.word}
        </Label>
      </View>
      {side ? <Muted numberOfLines={1} testID="status-badge-meta">{side}</Muted> : null}
    </View>
  );
}

/** Art, Wort, Spielart und Puls eines Schilds - nach denselben Regeln wie StatusChip im Web: eine Art von Hand geht vor,
 *  sonst bestimmt die Phase, sonst der Status. Ein Rohwert wird nie gezeigt. */
export function statusChip({ kind, label, own = false, phase, status, variant }: {
  kind?: StatusKindName | null;
  label?: string | null;
  own?: boolean;
  phase?: PhaseLike | string | null;
  status?: string | null;
  variant?: StatusVariant | null;
}): { kind: StatusKindName; word: string; variant: StatusVariant | null; pulse: boolean } {
  // Steht eine Phase da, bestimmt sie Art und Wort (#1869) - der Rohstatus („live“) färbte sonst eine noch angekündigte
  // Fast Lap rot.
  const state = phaseState(phase) || status || "";
  const resolved = statusKind(state, { own });
  const chosen = isStatusKind(kind) ? kind : resolved.kind;
  return {
    kind: chosen,
    // Wie PhaseBadge im Web: ein bekannter Zustand nimmt das Wort der Tabelle („Ergebnisse da“, nicht „Ergebnisse
    // veröffentlicht“ vom Server); das Server-Wort bleibt nur für Zustände, die die Tabelle nicht kennt - nie der Rohwert.
    word: label || (state && resolved.known ? resolved.word : phaseLabel(phase)) || (isStatusKind(kind) && !state ? STATUS_KINDS[chosen].label : resolved.word),
    variant: variant ?? (chosen === resolved.kind ? resolved.variant : null),
    pulse: state && resolved.known ? resolved.pulse : true,
  };
}

// LIVE (#1085): wie im Web steht der Chip ruhig, nur der Punkt pulsiert mit einem Ring, der leise ausläuft. Eine laufende
// Saison („active“) und „Bewegung reduzieren“ halten ihn still.
function LiveDot({ color, still }: { color: string; still: boolean }) {
  const reduce = useReduceMotion();
  const calm = reduce || still;
  const ring = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (calm) {
      ring.setValue(0);
      return undefined;
    }
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(ring, { toValue: 1, duration: 1700, useNativeDriver: true }),
      Animated.timing(ring, { toValue: 0, duration: 700, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [calm, ring]);
  const scale = ring.interpolate({ inputRange: [0, 1], outputRange: [1, 2.4] });
  const opacity = ring.interpolate({ inputRange: [0, 0.7, 1], outputRange: [0.7, 0, 0] });
  return (
    <View style={styles.dotWrap} testID="status-live-dot">
      {calm ? null : <Animated.View style={[styles.dot, styles.ring, { backgroundColor: color, opacity, transform: [{ scale }] }]} />}
      <View style={[styles.dot, { backgroundColor: color }]} testID="status-live-dot-core" />
    </View>
  );
}

/** Der Zustand in Worten, wie ihn das Schild zeigt (ohne Countdown) - auch für den Satz einer Karte (#1155). */
export function statusText({ kind, label, own, phase, status }: { kind?: StatusKindName | null; label?: string | null; own?: boolean; phase?: PhaseLike | string | null; status?: string | null }): string {
  return statusChip({ kind, label, own, phase, status }).word;
}

// Mehrtägig (#884): „Tag 2/3 läuft“ bzw. „Tag 2/3“ vom Server - die Tagesangabe steht wie im Web (phaseDayInfo) neben dem Schild.
const DAY_INFO = /^Tag \d+\/\d+/;

/** „Tag 2/3“ aus der Phase eines mehrtägigen Events (läuft oder Pause zwischen zwei Tagen), sonst null. */
export function phaseDayInfo(phase?: PhaseLike | string | null): string | null {
  if (!phase || typeof phase === "string") return null;
  return phase.state === "live" || phase.state === "day_break" ? DAY_INFO.exec(phase.label || "")?.[0] || null : null;
}

function phaseLabel(phase?: PhaseLike | string | null) {
  if (!phase) return "";
  return typeof phase === "string" ? phase : phase.label || "";
}

function phaseState(phase?: PhaseLike | string | null) {
  if (!phase || typeof phase === "string") return "";
  return phase.state || "";
}

function phaseCountdownKind(phase?: PhaseLike | string | null) {
  if (!phase || typeof phase === "string") return "";
  return phase.countdown_kind || "";
}

function targetTime(phase?: PhaseLike | string | null) {
  if (!phase || typeof phase === "string" || !phase.target_at) return null;
  const date = new Date(phase.target_at);
  return Number.isNaN(date.getTime()) ? null : date.getTime();
}

// Das Verb vor der Zeitangabe wie im Web (PhaseBadge): „startet in 3 Tagen“, „startet am Sa 14. November“, „startet im März“.
const COUNTDOWN_VERB: Record<string, string> = {
  check_in_closes: "Check-in endet",
  check_in_opens: "Check-in",
  ends: "endet",
  registration_closes: "endet",
  registration_opens: "",
  starts: "startet",
};

/** Wann der Termin ist, nach der einen Regel (lib/countdownRule): Monat, Datum, „in 3 Tagen“, „morgen 14:00“, Minuten. */
export function formatRemaining(targetMs: number, now: number, kind?: string | null, days?: unknown): string {
  return whenPhrase(COUNTDOWN_VERB[String(kind || "")] || "", whenText(targetMs, { now, days }));
}

const styles = StyleSheet.create({
  row: {
    alignItems: "center",
    alignSelf: "flex-start",
    columnGap: 8,
    flexDirection: "row",
    flexShrink: 1,
    flexWrap: "wrap",
    rowGap: 4,
  },
  badge: {
    alignItems: "center",
    borderRadius: radius.sm,
    borderWidth: 1,
    flexDirection: "row",
    flexShrink: 1,
    gap: 6,
    minHeight: 26,
    paddingHorizontal: 9,
    paddingVertical: 4,
  },
  dotWrap: {
    width: 8,
    height: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  ring: {
    position: "absolute",
  },
  dot: {
    borderRadius: 4,
    height: 7,
    width: 7,
  },
  text: {
    fontWeight: "600",
    letterSpacing: 0.1,
  },
  strike: {
    textDecorationLine: "line-through",
  },
});

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Animated, StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";
import { useBranding } from "../branding/BrandingProvider";
import { useReduceMotion } from "./FadeIn";
import { whenPhrase, whenText, whenTickMs } from "../lib/countdownRule";
import { formatStatus } from "../lib/format";
import { phaseTone, type PhaseTone } from "../lib/phaseTone";
import { colors, radius, roles } from "../theme";
import { Label } from "./Text";

// „neutral“: die Art „soon“ des Webs (#1306) - weiße Schrift, heller Rahmen, ohne Fläche; nur mit `tone` gesetzt.
// „warn“: Orange für „Achtung“ (#1305), wie die Art „problem“ im Web.
export type StatusTone = PhaseTone | "neutral" | "warn";
type PhaseLike = {
  countdown_kind?: string | null;
  label?: string | null;
  state?: string | null;
  target_at?: string | null;
};

export function StatusBadge({
  label,
  phase,
  status,
  style,
  tone: toneProp,
}: {
  label?: string | null;
  phase?: PhaseLike | string | null;
  status?: string | null;
  style?: StyleProp<ViewStyle>;
  /** Die Tönung von Hand, wenn die Stelle die Art kennt (wie `kind` an StatusChip im Web). */
  tone?: StatusTone;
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
  const statusLabel = statusText({ label, phase, status });
  const text = [statusLabel, remaining].filter(Boolean).join(" · ");
  // Text und Tönung aus derselben Regel (#1869): steht eine Phase da, färbt nur sie - mit der Tabelle von PhaseBadge im
  // Web (lib/phaseTone). Der Rohstatus („live“) färbte sonst eine noch angekündigte Fast Lap rot.
  const state = phaseState(phase);
  const tone: StatusTone = toneProp || (state ? phaseTone(state) : toneForStatus(phaseLabel(phase) ? text : `${text} ${status || ""}`));
  return (
    <View style={[styles.badge, toneStyles[tone].badge, style]} accessible accessibilityLabel={text}>
      {phaseState(phase) === "live" ? <LiveDot color={toneStyles[tone].text.color} /> : null}
      {/* Normal geschrieben (#2597): Großbuchstaben nur für kurze Kürzel, der Zustand ist ein Wort oder ein halber Satz. */}
      {/* Immer eine Zeile (#1797): Android rundet die gemessene Breite ab und brach „ANGEKÜNDIGT“ vor dem letzten Buchstaben
          um. Passt der Text wirklich nicht, wird die Schrift etwas kleiner statt umzubrechen. */}
      <Label
        style={[styles.text, toneStyles[tone].text]}
        textBreakStrategy="simple"
        numberOfLines={1}
        adjustsFontSizeToFit
        minimumFontScale={0.8}
        testID="status-badge-text"
      >
        {text}
      </Label>
    </View>
  );
}

// LIVE (#1085): wie im Web steht der Chip ruhig, nur der Punkt pulsiert mit einem Ring, der leise ausläuft.
function LiveDot({ color }: { color: string }) {
  const reduce = useReduceMotion();
  const ring = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (reduce) {
      ring.setValue(0);
      return undefined;
    }
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(ring, { toValue: 1, duration: 1700, useNativeDriver: true }),
      Animated.timing(ring, { toValue: 0, duration: 700, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [reduce, ring]);
  const scale = ring.interpolate({ inputRange: [0, 1], outputRange: [1, 2.8] });
  const opacity = ring.interpolate({ inputRange: [0, 0.7, 1], outputRange: [0.7, 0, 0] });
  return (
    <View style={styles.dotWrap} testID="status-live-dot">
      {reduce ? null : <Animated.View style={[styles.dot, styles.ring, { backgroundColor: color, opacity, transform: [{ scale }] }]} />}
      <View style={[styles.dot, { backgroundColor: color }]} />
    </View>
  );
}

/** Der Zustand in Worten, wie ihn der Chip zeigt (ohne Countdown) - auch für den Satz einer Karte (#1155). */
export function statusText({ label, phase, status }: { label?: string | null; phase?: PhaseLike | string | null; status?: string | null }): string {
  return formatStatus(label || phaseLabel(phase) || status);
}

function phaseLabel(phase?: PhaseLike | string | null) {
  if (!phase) return "";
  return typeof phase === "string" ? phase : phase.label || phase.state || "";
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

function toneForStatus(value: string): StatusTone {
  const text = normalizeStatusText(value);
  // Jede Farbe hat eine Aufgabe (#1305), wie die Zustands-Schilder im Web (docs/status-kinds.json): Orange heißt „Achtung“
  // (Klärung, Prüfung, Fehler, defekt), Rot nur „läuft gerade“ (auch eine belegte Station), Grün offen und frei, Grau
  // wartet, abgesagt, abgelehnt oder vorbei. Gold ist Ehre und steht an keinem Zustand.
  if (/(error|fehler|conflict|konflikt|klärung|klaerung|klarung|disputed|review|prüfung|pruefung|prufung|defekt|broken|problem)/.test(text)) return "warn";
  if (/(abgesagt|cancel|rejected|abgelehnt|declined|nicht erschienen|no_show|gesperrt|geschlossen|closed)/.test(text)) return "default";
  if (/(^|\s)(live|lauft|in_progress|belegt|busy|in_use)(\s|$)/.test(text)) return "danger";
  if (/(aktiv|active|open|offen|registration_open|check-in|checkin|angemeldet|registered|bestätigt|bestaetigt|bestatigt|confirmed|accepted|approved)/.test(text) || /(^|\s)(frei|free)(\s|$)/.test(text)) return "success";
  if (/(pending|ausstehend|wartet|warteliste|waitlist|reserviert|reserved|vorschlag|draft|entwurf|planned|geplant|anmeldung|scheduled|proposed|reported|result_pending)/.test(text)) return "default";
  if (/(archiv|beendet|finished|completed|veroeffentlicht|veroffentlicht|published)/.test(text)) return "default";
  return "cyan";
}

function normalizeStatusText(value: string) {
  return value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

const toneStyles: Record<StatusTone, { badge: ViewStyle; text: { color: string } }> = {
  cyan: {
    badge: { backgroundColor: "rgba(35, 170, 225, 0.12)", borderColor: "rgba(35, 170, 225, 0.3)" },
    text: { color: colors.cyan },
  },
  danger: {
    badge: { backgroundColor: "rgba(255, 59, 48, 0.12)", borderColor: "rgba(255, 59, 48, 0.32)" },
    text: { color: colors.live },
  },
  default: {
    badge: { backgroundColor: "rgba(255, 255, 255, 0.07)", borderColor: colors.border },
    text: { color: colors.muted },
  },
  // Pause zwischen zwei Tagen (#884) - Violett der Events wie im Web.
  event: {
    badge: { backgroundColor: "rgba(159, 122, 234, 0.15)", borderColor: "rgba(159, 122, 234, 0.5)" },
    text: { color: roles.event },
  },
  neutral: {
    badge: { backgroundColor: "transparent", borderColor: "rgba(255, 255, 255, 0.24)" },
    text: { color: "rgba(255, 255, 255, 0.88)" },
  },
  // Achtung (#1305): Orange wie die Art „problem“ im Web.
  warn: {
    badge: { backgroundColor: "rgba(255, 159, 67, 0.1)", borderColor: "rgba(255, 159, 67, 0.55)" },
    text: { color: roles.warn },
  },
  success: {
    badge: { backgroundColor: "rgba(31, 208, 142, 0.12)", borderColor: "rgba(31, 208, 142, 0.4)" },
    text: { color: roles.ok },
  },
};

const styles = StyleSheet.create({
  badge: {
    alignItems: "center",
    alignSelf: "flex-start",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 5,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  dotWrap: {
    width: 7,
    height: 7,
    alignItems: "center",
    justifyContent: "center",
  },
  ring: {
    position: "absolute",
  },
  dot: {
    borderRadius: 3,
    height: 6,
    width: 6,
  },
  text: {
    fontWeight: "800",
  },
});

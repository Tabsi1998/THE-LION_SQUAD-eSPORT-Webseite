import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { AccessibilityInfo, StyleSheet, Text, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withTiming } from "react-native-reanimated";
import {
  companionsLine, eventParticipantDeviation, initials, showsCheckMark, summarySpeech,
  type EventParticipantPhase, type EventParticipantSummary, type SummaryTone,
} from "../lib/eventParticipants";
import { companionNamesText } from "../lib/eventCompanions";
import { upperDe } from "../lib/format";
import { colors, micro, motion, radius, roles, surfaces, typeScale } from "../theme";
import type { EventRegistration } from "../types";
import { Button } from "./Button";
import { MediaImage } from "./MediaImage";
import { Glow, useReduceMotion } from "./motion";
import { Body, Heading, Muted } from "./Text";
import { YouFrame, YouTag } from "./YouFrame";

// Teilnehmer als Gesichter (#2676, Web: ParticipantGrid mit `scope="event"` auf der Event-Seite): zwei Spalten mit Bild
// (sonst Anfangsbuchstaben, ein gelöschtes Konto als neutrales Personen-Symbol) und Name, darunter „+2 Begleitung“. Deine
// Kachel trägt die Ecken-Klammern und „Du“. Beim Einlass ein grünes Häkchen am Bild, wer noch fehlt, „Fehlt noch“. Darüber
// die Kopfzeile mit Balken - die eine Stelle für Anmeldungen, Plätze und Warteliste. Die Warteliste steht für sich.
// Bewegung (wie im Web): Der Balken wächst beim ersten Zeichnen auf seinen Stand und gleitet bei Änderungen nach; „+N weitere“
// hebt die übrigen Kacheln gestaffelt ins Bild (35 ms je Kachel, höchstens acht Stufen) und gibt der ersten den Fokus des
// Vorlesers; wer beim Nachladen frisch eingecheckt ist, dessen Häkchen setzt sich und leuchtet einmal grün. „Bewegung
// reduzieren“: alles steht sofort.

/** So viele Kacheln stehen sofort, der Rest hinter „+N weitere“ (wie im Web, #2127 EV10). */
export const PARTICIPANTS_SHOWN = 12;
const REVEAL_STEP_MS = 35;
const REVEAL_STEPS = 8;
/** So viele aufgedeckte Kacheln bewegen sich - wie die Staffel der App (theme.micro.staggerMax), der Rest steht sofort. */
export const REVEAL_MOVING = micro.staggerMax;
const FRESH_MS = 1200;
/** Wie lange der Vorleser-Fokus nach „+N weitere“ wartet - derselbe Wert wie beim Anker (Anker.tsx). */
export const FOCUS_DELAY_MS = 450;
const EASE_OUT = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

// Je Ton die Farbe der Zahl und des Worts (wie TONE_CLASS im Web): „strong“ - weiße Zahl im Grundton der Zeile.
const NUMBER_COLORS: Record<SummaryTone, string> = { strong: colors.white, quiet: "rgba(255,255,255,0.55)", warn: roles.warn, ok: roles.ok };
const WORD_COLORS: Record<SummaryTone, string> = { strong: "rgba(255,255,255,0.7)", quiet: "rgba(255,255,255,0.55)", warn: roles.warn, ok: roles.ok };

/** Unter dem Namen: „+2 Begleitung“, dazu die Namen der Begleitung nur in der Liste der Verwaltung (#2615). */
function metaLines(registration: EventRegistration): Array<{ key: string; text: string }> {
  return [
    { key: "plus", text: companionsLine(registration) },
    // Nur in der Liste der Verwaltung: die öffentliche Liste bekommt die Namen nie vom Server.
    { key: "companions", text: registration.companions?.length ? `mit ${companionNamesText(registration.companions)}` : "" },
  ].filter((line) => line.text);
}

// ---------------------------------------------------------------- Kopfzeile
/** Die Kopfzeile mit Balken: „6 Anmeldungen · 8 Plätze belegt · 22 frei · 1 auf der Warteliste“ - je Teil die Zahl fett. */
export function ParticipantSummaryLine({ summary, testID = "event-participants-summary" }: { summary: EventParticipantSummary; testID?: string }) {
  return (
    <View style={styles.summary} accessible accessibilityLabel={summarySpeech(summary)} testID={testID}>
      <Text style={styles.summaryText}>
        {summary.parts.map((part, index) => (
          <Text key={part.key} testID={`${testID}-${part.key}`}>
            {index ? <Text style={styles.separator}>{" · "}</Text> : null}
            {/* Umgebrochen wird nur zwischen den Teilen - nie „1 auf der / Warteliste“: geschützte Leerzeichen im Teil. */}
            {part.value != null ? <Text style={[styles.summaryNumber, { color: NUMBER_COLORS[part.tone] }]}>{part.value}</Text> : null}
            <Text style={{ color: WORD_COLORS[part.tone] }}>{`${part.value != null && part.word ? " " : ""}${part.word}`.replace(/ /g, " ")}</Text>
          </Text>
        ))}
      </Text>
      {summary.share != null ? <SummaryBar share={summary.share} testID={`${testID}-bar`} /> : null}
    </View>
  );
}

/**
 * Der Balken wächst beim ersten Zeichnen auf seinen Stand und gleitet bei Änderungen nach. Bewegt wird nur `scaleX` von links
 * (wie `.tls-participants-bar` im Web) - keine Breite, also keine Layout-Runde je Bild (Review).
 */
function SummaryBar({ share, testID }: { share: number; testID: string }) {
  const reduce = useReduceMotion();
  const target = Math.max(0, Math.min(1, share));
  const scale = useSharedValue(reduce ? target : 0);
  useEffect(() => {
    scale.set(reduce ? target : withTiming(target, { duration: motion.slow, easing: EASE_OUT }));
  }, [reduce, target, scale]);
  const fill = useAnimatedStyle(() => ({ transform: [{ scaleX: scale.get() }] }));
  return (
    <View style={styles.track} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Animated.View style={[styles.fill, fill]} testID={testID} />
    </View>
  );
}

// ---------------------------------------------------------------- Kacheln
/** Wer seit dem letzten Stand frisch eingecheckt ist - nie beim ersten Laden. Gilt kurz, dann ist wieder Ruhe. */
function useFreshCheckIns(rows: EventRegistration[], reduce: boolean): Set<string> {
  const previous = useRef<Map<string, string> | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(() => new Set());
  // Vor dem Zeichnen: So steht das Häkchen nie erst still da und springt dann in die Bewegung.
  useLayoutEffect(() => {
    const now = new Map(rows.map((row) => [String(row.id), String(row.status || "")]));
    const before = previous.current;
    previous.current = now;
    if (!before || reduce) return;
    const arrived = rows.filter((row) => row.status === "checked_in" && before.has(String(row.id)) && before.get(String(row.id)) !== "checked_in").map((row) => String(row.id));
    if (arrived.length) setFresh((current) => new Set([...current, ...arrived]));
  }, [rows, reduce]);
  useEffect(() => {
    if (!fresh.size) return undefined;
    const timer = setTimeout(() => setFresh(new Set()), FRESH_MS);
    return () => clearTimeout(timer);
  }, [fresh]);
  return fresh;
}

/** Das Häkchen am Bild - frisch eingecheckt mit Bewegung, sonst ruhig (ohne animierten Stil). */
function CheckBadge({ fresh, testID }: { fresh: boolean; testID: string }) {
  const reduce = useReduceMotion();
  // Beim ersten Zeichnen festgelegt - ein späteres Nachladen beginnt nichts von vorn.
  const [plays] = useState(() => fresh && !reduce);
  if (plays) return <FreshCheck testID={testID} />;
  return (
    <View style={styles.check} testID={testID}>
      <Ionicons name="checkmark" size={12} color={colors.black} />
    </View>
  );
}

/** Frisch eingecheckt: das Häkchen setzt sich (aus 60 % und unsichtbar) und leuchtet einmal grün. */
function FreshCheck({ testID }: { testID: string }) {
  const shown = useSharedValue(0);
  useEffect(() => {
    shown.set(withTiming(1, { duration: motion.mid, easing: EASE_OUT }));
  }, [shown]);
  const style = useAnimatedStyle(() => ({ opacity: shown.get(), transform: [{ scale: 0.6 + 0.4 * shown.get() }] }));
  return (
    <Animated.View style={[styles.check, style]} testID={testID}>
      {/* Der Schein liegt als Ring um das Häkchen (Grün auf Grün sähe man nicht) - unter dem Zeichen. */}
      <View pointerEvents="none" style={styles.halo}><Glow active tone="ok" peak={0.45} radius={15} /></View>
      <Ionicons name="checkmark" size={12} color={colors.black} />
    </Animated.View>
  );
}

/** Eine Kachel, die „+N weitere“ gerade aufgedeckt hat: hebt sich aus 6 Punkten und blendet ein, um `step` versetzt. */
function Rise({ step, testID, children }: { step: number; testID: string; children: React.ReactNode }) {
  const shown = useSharedValue(0);
  useEffect(() => {
    shown.set(withDelay(step * REVEAL_STEP_MS, withTiming(1, { duration: motion.mid, easing: EASE_OUT })));
  }, [step, shown]);
  const style = useAnimatedStyle(() => ({ opacity: shown.get(), transform: [{ translateY: (1 - shown.get()) * 6 }] }));
  return <Animated.View style={[styles.rise, style]} testID={testID}>{children}</Animated.View>;
}

function Face({ registration, name }: { registration: EventRegistration; name: string }) {
  // Gelöschtes Konto (Kennzeichen vom Server): ein neutrales Symbol statt „GU“ aus „Gelöschter User“ - nie ein Bild.
  if (registration.deleted) {
    return (
      <View style={styles.face} testID={`participant-deleted-${registration.id}`}>
        <Ionicons name="person-outline" size={22} color={colors.muted} />
      </View>
    );
  }
  return (
    <MediaImage
      uri={registration.avatar_url}
      width={160}
      style={styles.face}
      // Mit 1,5-facher Schrift (a11y-Prüfung): zwei Buchstaben in 24 Punkten passen noch in den Kreis von 48.
      fallback={<Text style={styles.initials} maxFontSizeMultiplier={1.5}>{initials(name) || "?"}</Text>}
    />
  );
}

// Gemerkt (Review): „+N weitere“, ein frisches Häkchen oder Live-Nachladen zeichnen nur die Kacheln neu, die sich ändern.
const Tile = React.memo(function Tile({ registration, phase, mine, fresh, reveal, focus, deviations, testPrefix }: {
  registration: EventRegistration;
  phase: EventParticipantPhase;
  mine: boolean;
  fresh: boolean;
  /** Stufe der Staffel, wenn „+N weitere“ die Kachel gerade aufgedeckt hat - sonst null. */
  reveal: number | null;
  /** Diese Kachel bekommt einmal den Fokus des Vorlesers (die erste neu sichtbare). */
  focus: boolean;
  /** „Fehlt noch“ beim Einlass - nur unter „Angemeldet“, die Warteliste steht ohnehin für sich. */
  deviations: boolean;
  testPrefix: string;
}) {
  const reduce = useReduceMotion();
  const name = registration.display_name || "Teilnehmer";
  const checked = showsCheckMark(registration, phase);
  const missing = deviations ? eventParticipantDeviation(registration, phase) : "";
  const meta = metaLines(registration);
  // Beim ersten Zeichnen festgelegt: ob die Kachel aufsteigt - Live-Nachladen bewegt nichts erneut. Nur diese Kacheln tragen
  // einen animierten Stil (Rise); alle anderen sind gewöhnliche Views.
  const [plan] = useState(() => (reveal !== null && !reduce ? Math.min(reveal, REVEAL_STEPS) : null));
  const ref = useRef<View>(null);
  useEffect(() => {
    // Der Knopf „+N weitere“ verschwindet: Der Vorleser springt zur ersten neuen Kachel statt an den Anfang. Wie im Anker
    // (Anker.tsx): erst, wenn die Kachel steht, und ohne Absturz, wo das Gerät den Fokus nicht setzen kann.
    if (!focus) return undefined;
    const timer = setTimeout(() => {
      const node = ref.current;
      if (!node) return;
      try {
        AccessibilityInfo.sendAccessibilityEvent(node, "focus");
      } catch {
        // ohne Vorleser-Fokus weiter
      }
    }, FOCUS_DELAY_MS);
    return () => clearTimeout(timer);
  }, [focus]);
  const speech = [name, mine ? "du" : "", checked ? "eingecheckt" : "", ...meta.map((line) => line.text), missing].filter(Boolean).join(", ");
  const tile = (
      <YouFrame active={mine} style={styles.tile}>
        <View style={styles.avatar}>
          <Face registration={registration} name={name} />
          {checked ? <CheckBadge key={fresh ? "fresh" : "still"} fresh={fresh} testID={`${testPrefix}-check-${registration.id}`} /> : null}
        </View>
        <Body style={styles.name}>{name}</Body>
        {meta.map((line) => <Muted key={line.key} style={styles.meta} testID={`${testPrefix}-${line.key}-${registration.id}`}>{line.text}</Muted>)}
        {mine ? <YouTag style={styles.you} testID={`${testPrefix}-me-${registration.id}`} /> : null}
        {missing ? (
          <View style={styles.missing} testID={`${testPrefix}-missing-${registration.id}`}>
            <Text style={styles.missingText} maxFontSizeMultiplier={1.5}>{upperDe(missing)}</Text>
          </View>
        ) : null}
      </YouFrame>
  );
  return (
    <View ref={ref} style={styles.cell} accessible accessibilityLabel={speech} testID={`${testPrefix}-${registration.id}`}>
      {plan !== null ? <Rise step={plan} testID={`${testPrefix}-rise-${registration.id}`}>{tile}</Rise> : tile}
    </View>
  );
});

/** Zwei Spalten mit Gesichtern - bis PARTICIPANTS_SHOWN sofort, der Rest hinter „+N weitere“. */
function ParticipantGrid({ rows, phase, userId, deviations, testPrefix, testID }: {
  rows: EventRegistration[];
  phase: EventParticipantPhase;
  userId?: string | null;
  deviations: boolean;
  testPrefix: string;
  testID: string;
}) {
  const reduce = useReduceMotion();
  const [all, setAll] = useState(false);
  // „+N weitere“: welche Kacheln gerade aufgedeckt wurden (nach Kennung, in ihrer Reihenfolge) - nicht nach Stelle, so schiebt
  // ein Live-Nachladen keine andere Kachel in die Bewegung.
  const [revealed, setRevealed] = useState<string[] | null>(null);
  const fresh = useFreshCheckIns(rows, reduce);
  const shown = all ? rows : rows.slice(0, PARTICIPANTS_SHOWN);
  const more = rows.length - shown.length;
  // Nur die ersten aufgedeckten Kacheln bewegen sich (Review) - bei 200 Teilnehmern stehen die übrigen sofort da, ohne
  // animierten Stil.
  const revealStep = useMemo(() => new Map((revealed || []).slice(0, REVEAL_MOVING).map((id, order) => [id, order])), [revealed]);
  return (
    <View style={styles.gridWrap}>
      <View style={styles.grid} testID={testID}>
        {shown.map((registration) => (
          <Tile
            key={String(registration.id)}
            registration={registration}
            phase={phase}
            mine={Boolean(userId) && (registration.user_id === userId || Boolean(registration.is_mine))}
            fresh={fresh.has(String(registration.id))}
            reveal={revealStep.get(String(registration.id)) ?? null}
            focus={Boolean(revealed?.length) && revealed?.[0] === String(registration.id)}
            deviations={deviations}
            testPrefix={testPrefix}
          />
        ))}
      </View>
      {more > 0 ? (
        <Button
          compact
          variant="quiet"
          arrow={false}
          label={`+${more} weitere`}
          accessibilityLabel={`${more} weitere zeigen`}
          onPress={() => {
            setRevealed(rows.slice(PARTICIPANTS_SHOWN).map((row) => String(row.id)));
            setAll(true);
          }}
          testID={`${testID}-more`}
        />
      ) : null}
    </View>
  );
}

// ---------------------------------------------------------------- Abschnitt
/**
 * „Angemeldet“ mit Kopfzeile und Gesichtern, darunter die Warteliste für sich. Die Kopfzeile steht auch ohne öffentliche
 * Liste (`summary` ohne `active`); beim externen Anmeldelink gibt es keine (`summary` null).
 */
export function EventParticipants({ summary, active, waitlist, phase, userId }: {
  summary: EventParticipantSummary | null;
  active: EventRegistration[];
  waitlist: EventRegistration[];
  phase: EventParticipantPhase;
  userId?: string | null;
}) {
  if (!summary && !active.length && !waitlist.length) return null;
  return (
    <View style={styles.section} testID="event-participants-faces">
      {summary || active.length ? (
        <View style={styles.block}>
          <Heading>Angemeldet</Heading>
          {summary ? <ParticipantSummaryLine summary={summary} /> : null}
          {active.length ? <ParticipantGrid rows={active} phase={phase} userId={userId} deviations testPrefix="event-participant" testID="event-participants-grid" /> : null}
        </View>
      ) : null}
      {waitlist.length ? (
        <View style={styles.block} testID="event-waitlist">
          <Heading>Warteliste</Heading>
          <ParticipantGrid rows={waitlist} phase={phase} userId={userId} deviations={false} testPrefix="event-waitlist" testID="event-waitlist-grid" />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: 18 },
  block: { gap: 10 },
  summary: { gap: 8 },
  summaryText: { color: "rgba(255,255,255,0.7)", fontSize: 14, lineHeight: 20 },
  summaryNumber: { fontVariant: ["tabular-nums"], fontWeight: "800" },
  separator: { color: "rgba(255,255,255,0.35)" },
  track: { backgroundColor: "rgba(255,255,255,0.1)", borderRadius: 999, height: 6, overflow: "hidden" },
  // Volle Breite, gestaucht über scaleX von links.
  fill: { backgroundColor: roles.ok, borderRadius: 999, bottom: 0, left: 0, position: "absolute", right: 0, top: 0, transformOrigin: "left" },
  gridWrap: { gap: 8 },
  grid: { flexDirection: "row", flexWrap: "wrap", marginHorizontal: -4 },
  cell: { padding: 4, width: "50%" },
  rise: { flexGrow: 1 },
  tile: {
    alignItems: "center",
    backgroundColor: surfaces.s1,
    borderColor: "rgba(255,255,255,0.1)",
    borderRadius: radius.sm,
    borderWidth: 1,
    flexGrow: 1,
    paddingBottom: 12,
    paddingHorizontal: 10,
    paddingTop: 14,
  },
  avatar: { height: 48, width: 48 },
  face: {
    alignItems: "center",
    backgroundColor: surfaces.s3,
    borderColor: "rgba(255,255,255,0.12)",
    borderRadius: 24,
    borderWidth: 1,
    height: 48,
    justifyContent: "center",
    overflow: "hidden",
    width: 48,
  },
  initials: { color: colors.muted, fontSize: 16, fontWeight: "800" },
  check: {
    alignItems: "center",
    backgroundColor: roles.ok,
    borderColor: surfaces.s1,
    borderRadius: 999,
    borderWidth: 2,
    bottom: -3,
    height: 20,
    justifyContent: "center",
    position: "absolute",
    right: -3,
    width: 20,
  },
  halo: { bottom: -5, left: -5, position: "absolute", right: -5, top: -5 },
  name: { color: colors.white, fontSize: 14, fontWeight: "600", lineHeight: 18, marginTop: 8, textAlign: "center" },
  meta: { color: "rgba(255,255,255,0.5)", fontSize: 12, marginTop: 2, textAlign: "center" },
  you: { marginTop: 6 },
  missing: { backgroundColor: "rgba(255,159,67,0.14)", borderRadius: 3, marginTop: 8, paddingHorizontal: 6, paddingVertical: 1 },
  missingText: { color: roles.warn, fontSize: typeScale.label, fontWeight: "800", letterSpacing: 0.6 },
});

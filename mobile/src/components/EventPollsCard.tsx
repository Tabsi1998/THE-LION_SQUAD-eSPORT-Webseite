import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withTiming } from "react-native-reanimated";
import { api, errorMessage } from "../lib/api";
import { idSegment } from "../lib/apiIds";
import { useLivePolls } from "../lib/useLivePolls";
import {
  cancelledOptionText, chosenOf, hasLivePoll, normalizePoll, normalizePollList, pollChip, pollDeadlineText, pollHiddenText, pollNeedsSignIn, pollRuleText, pollsIntro,
  sameChoices, sharePercent, toggleChoice, type EventPoll, type PollResult,
} from "../lib/eventPolls";
import { colors, micro, motion, radius, roles, typeScale } from "../theme";
import { Button } from "./Button";
import { Card } from "./Card";
import { Glow, Press, StaggerIn, selectFeedback, useReduceMotion } from "./motion";
import { StatusBadge } from "./StatusBadge";
import { Body, Heading, Muted } from "./Text";

// Abstimmungen am Event (#2612) in der App - wie im Web (components/tls/EventPolls.jsx): Frage, Frist und Stand je
// Abstimmung; wer darf (der Server sagt es mit `can_vote`), wählt und stimmt ab und ändert bis zur Frist. Wer nicht darf,
// liest den Grund. Das Ergebnis steht nur, wie die Verwaltung es eingestellt hat - wer wie gestimmt hat, steht nirgends.
// Bewegung (#1969): die Karten steigen gestaffelt auf, die Balken wachsen von links auf ihren Anteil (nacheinander), der
// Gewinner und die eigene Stimme leuchten einmal kurz auf. Mit „Bewegung reduzieren“ steht alles sofort.

const EASE_OUT = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

type Props = {
  eventId: string;
  polls: unknown;
  signedIn: boolean;
  onSignIn: () => void;
  /** Zugang aus einem persönlichen Link (#2615) - wie im Web beim Abstimmen mitgeschickt. */
  access?: string;
};

// Die Art des Schilds wie im Web (StatusChip): offen („soon“) ruhig weiß, abgestimmt („joined“) Cyan, beendet („done“) grau,
// eine Live-Abstimmung, die noch nicht offen ist („waiting“, #1670), gedämpft.
const POLL_CHIP_TONES = { soon: "neutral", joined: "cyan", done: "default", waiting: "default" } as const;

/**
 * Der Stand der Abstimmungen eines Events: aus der Event-Antwort, nach einer Stimme ersetzt, nach einem 409 neu geholt.
 * Auch der Ablauf mit den Standorten (#2636, EventSitesCard) nimmt ihn - dort stehen die Abstimmungen über die Pläne.
 */
export function useEventPolls(raw: unknown, eventId: string, access = "") {
  const [polls, setPolls] = useState<EventPoll[]>(() => normalizePollList(raw));
  useEffect(() => { setPolls(normalizePollList(raw)); }, [raw]);
  const replace = (fresh: unknown) => {
    const next = normalizePoll(fresh);
    if (next) setPolls((current) => current.map((poll) => (poll.id === next.id ? next : poll)));
  };
  // Ist die Abstimmung inzwischen zu (409: Frist vorbei, Event abgesagt, Plan abgesagt), einmal den Stand des Servers
  // holen - dann verschwinden die Antwortknöpfe, und das Ergebnis steht da, wie es eingestellt ist.
  const refresh = async () => {
    try {
      const path = `/events/${idSegment(eventId)}/polls`;
      const { data } = access ? await api.get<{ polls?: unknown }>(path, { params: { access } }) : await api.get<{ polls?: unknown }>(path);
      setPolls(normalizePollList(data?.polls));
    } catch {
      // Bleibt der alte Stand, steht wenigstens der Satz des Servers da.
    }
  };
  // Wartet oder läuft eine Live-Abstimmung (#1670), lädt die Karte selbst nach - das Öffnen steht dann ohne Neuladen da.
  useLivePolls(refresh, hasLivePoll(polls));
  return { polls, replace, refresh };
}

/** Die Abstimmungen eines Events - nichts, wenn es keine gibt. `exclude` nimmt die heraus, die beim Standort stehen (#2636). */
export function EventPollsCard({ eventId, polls: raw, signedIn, onSignIn, access = "", exclude }: Props & { exclude?: (poll: EventPoll) => boolean }) {
  const { polls: all, replace, refresh } = useEventPolls(raw, eventId, access);
  const polls = exclude ? all.filter((poll) => !exclude(poll)) : all;
  if (!polls.length) return null;
  const now = new Date();
  return (
    <Card style={styles.card} testID="event-polls">
      <View style={styles.titleRow}>
        <Ionicons name="checkbox-outline" size={18} color={roles.event} />
        <Heading>Abstimmungen</Heading>
      </View>
      <Muted>{pollsIntro(polls)}</Muted>
      <StaggerIn style={styles.list}>
        {polls.map((poll) => (
          <PollItem key={poll.id} poll={poll} eventId={eventId} now={now} signedIn={signedIn} onSignIn={onSignIn} onSaved={replace} onClosed={refresh} access={access} />
        ))}
      </StaggerIn>
    </Card>
  );
}

/** Eine Abstimmung - `compact` beim Standort im Ablauf (#2636): ohne eigenen Kasten, mit Strich darüber. */
export function PollItem({ poll, eventId, now, signedIn, onSignIn, onSaved, onClosed, access, compact = false }: {
  poll: EventPoll; eventId: string; now: Date; signedIn: boolean; onSignIn: () => void; onSaved: (fresh: unknown) => void;
  onClosed: () => Promise<void>; access: string; compact?: boolean;
}) {
  const own = chosenOf(poll);
  const [chosen, setChosen] = useState<string[]>(own);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);
  // Jede angekommene Stimme lässt „Deine Stimme“ einmal aufleuchten.
  const [savedAt, setSavedAt] = useState<number | null>(null);
  // Die Auswahl folgt der eigenen Stimme - nur wenn sie sich wirklich ändert. Das Nachladen alle paar Sekunden bringt
  // jedes Mal neue Objekte; wer gerade eine Antwort angetippt hat, behält sie bis „Abstimmen“.
  const [seenOwn, setSeenOwn] = useState<string[]>(own);
  if (!sameChoices(seenOwn, own)) {
    setSeenOwn(own);
    setChosen(own);
  }
  const right = poll.rights[0];
  const chip = pollChip(poll);
  const voted = right?.state === "used";
  const changed = !sameChoices(chosen, own);
  const ownLabels = poll.options.filter((option) => own.includes(option.code)).map((option) => option.label);
  const max = Number(poll.max_choices) || 1;
  const multiple = Boolean(poll.multiple) || max > 1;

  const submit = async () => {
    if (!chosen.length || !changed || busy) return;
    setBusy(true);
    setMessage(null);
    try {
      const path = `/events/${idSegment(eventId)}/polls/${idSegment(poll.id)}/vote`;
      const { data } = access ? await api.put(path, { choices: chosen }, { params: { access } }) : await api.put(path, { choices: chosen });
      onSaved(data);
      setMessage({ ok: true, text: voted ? "Deine Stimme ist geändert." : "Danke – deine Stimme ist angekommen." });
      setSavedAt(Date.now());
    } catch (err) {
      setMessage({ ok: false, text: errorMessage(err, "Die Stimme ist nicht angekommen – bitte noch einmal versuchen.") });
      if ((err as { response?: { status?: number } } | null)?.response?.status === 409) await onClosed();
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={compact ? styles.pollCompact : styles.poll} testID={`event-poll-${poll.id}`}>
      <View style={styles.pollHead}>
        <View style={styles.flex}>
          <Body style={styles.question}>{poll.question}</Body>
          <Muted testID={`event-poll-${poll.id}-deadline`}>{pollDeadlineText(poll, now)}</Muted>
          <Muted style={styles.quiet} testID={`event-poll-${poll.id}-rule`}>{pollRuleText(poll)}</Muted>
        </View>
        <View testID={`event-poll-${poll.id}-status`}>
          <StatusBadge label={chip.label} tone={POLL_CHIP_TONES[chip.kind]} />
        </View>
      </View>

      {voted && ownLabels.length ? (
        <View style={styles.ownRow} testID={`event-poll-${poll.id}-own`}>
          <Glow trigger={savedAt} tone="ok" peak={0.22} radius={radius.lg} />
          <Ionicons name="checkmark-circle-outline" size={16} color={colors.success} />
          <Body style={styles.flex}>Deine Stimme: {ownLabels.join(", ")}</Body>
        </View>
      ) : null}

      {poll.can_vote && right ? (
        <View style={styles.choose}>
          <Muted style={styles.label}>{multiple ? `Wähle bis zu ${max}` : "Wähle eine Antwort"}</Muted>
          <View style={styles.options} accessibilityRole={multiple ? undefined : "radiogroup"} accessibilityLabel={poll.question}>
            {poll.options.map((option) => {
              const picked = chosen.includes(option.code);
              return (
                <Press
                  key={option.code}
                  disabled={busy}
                  onPress={() => {
                    selectFeedback();
                    setChosen((current) => toggleChoice(current, option.code, max));
                  }}
                  accessibilityRole={multiple ? "checkbox" : "radio"}
                  accessibilityState={{ checked: picked, disabled: busy }}
                  accessibilityLabel={option.label}
                  style={[styles.option, picked && styles.optionChosen, busy && styles.dim]}
                  testID={`event-poll-${poll.id}-option-${option.code}`}
                >
                  {multiple && picked ? <Ionicons name="checkmark" size={15} color={colors.cyan} /> : null}
                  <Body style={[styles.optionText, picked && styles.optionTextChosen]}>{option.label}</Body>
                </Press>
              );
            })}
          </View>
          <View style={styles.submitRow}>
            <Button
              compact
              icon="checkbox-outline"
              arrow={false}
              label={voted ? "Stimme ändern" : "Abstimmen"}
              onPress={() => { void submit(); }}
              disabled={!chosen.length || !changed}
              busy={busy}
              testID={`event-poll-${poll.id}-submit`}
            />
            {voted ? <Muted style={styles.quiet}>Ändern geht bis zur Frist.</Muted> : null}
          </View>
        </View>
      ) : null}

      {!poll.can_vote && poll.reason_text && poll.status === "open" ? (
        <View style={styles.reason} testID={`event-poll-${poll.id}-reason`}>
          <Muted>{poll.reason_text}</Muted>
          {pollNeedsSignIn(poll, signedIn) ? (
            <Button compact variant="secondary" arrow={false} label="Anmelden" onPress={onSignIn} style={styles.start} testID={`event-poll-${poll.id}-sign-in`} />
          ) : null}
        </View>
      ) : null}

      {/* Abgesagte Pläne (#2636): durchgestrichen mit Grund - wählbar sind sie nicht mehr. */}
      {poll.cancelled_options?.length ? (
        <View style={styles.cancelledList} testID={`event-poll-${poll.id}-cancelled`}>
          {poll.cancelled_options.map((option) => (
            <Muted key={option.code} accessibilityLabel={`${option.label}${cancelledOptionText(option)}`}>
              <Muted style={styles.struck}>{option.label}</Muted>{cancelledOptionText(option)}
            </Muted>
          ))}
        </View>
      ) : null}

      {message ? (
        <Muted style={message.ok ? styles.ok : styles.warn} accessibilityLiveRegion="polite" testID={`event-poll-${poll.id}-message`}>{message.text}</Muted>
      ) : null}

      {poll.result ? (
        <PollResultBars result={poll.result} title={poll.status === "closed" ? "Ergebnis" : "Stand"} testID={`event-poll-${poll.id}-result`} />
      ) : poll.result_hidden ? (
        <Muted style={styles.resultTop} testID={`event-poll-${poll.id}-hidden`}>{pollHiddenText(poll, now)}</Muted>
      ) : null}
    </View>
  );
}

/** Je Antwort ein Balken mit Zahl und Anteil - der Gewinner hervorgehoben, bei Gleichstand keiner (wie BallotResult `bars`). */
export function PollResultBars({ result, title, testID }: { result: PollResult; title: string; testID: string }) {
  const counts = Array.isArray(result.counts) ? result.counts : [];
  const valid = Number(result.valid) || 0;
  return (
    <View style={[styles.result, styles.resultTop]} testID={testID}>
      <View style={styles.resultHead}>
        <Muted style={styles.label}>{title}</Muted>
        <Muted testID={`${testID}-valid`}>{valid} {valid === 1 ? "Stimme" : "Stimmen"}</Muted>
      </View>
      {counts.map((row, index) => {
        const winner = Boolean(result.winner) && row.code === result.winner;
        const share = sharePercent(row.count, valid);
        return (
          <View key={row.code} style={styles.bar} testID={`${testID}-${row.code}`} accessible accessibilityLabel={`${row.label}: ${row.count} ${row.count === 1 ? "Stimme" : "Stimmen"}, ${share} Prozent${winner ? ", vorne" : ""}`}>
            {winner ? <Glow active delay={motion.slow + index * micro.stagger} trigger={valid} tone="brand" radius={radius.lg} /> : null}
            <View style={styles.barHead}>
              <Body style={[styles.flex, winner ? styles.winnerText : styles.rowText]}>{row.label}</Body>
              <Muted>{row.count} · {share} %</Muted>
            </View>
            <ShareBar share={share} winner={winner} index={index} />
          </View>
        );
      })}
    </View>
  );
}

/** Der Balken wächst von links auf seinen Anteil - nur Skalieren auf dem UI-Thread; neue Zahlen gleiten vom alten Stand. */
function ShareBar({ share, winner, index }: { share: number; winner: boolean; index: number }) {
  const reduce = useReduceMotion();
  const fill = useSharedValue(reduce ? share / 100 : 0);
  useEffect(() => {
    const target = share / 100;
    if (reduce) {
      fill.set(target);
      return;
    }
    fill.set(withDelay(index * micro.stagger, withTiming(target, { duration: motion.slow, easing: EASE_OUT })));
  }, [fill, index, reduce, share]);
  const animated = useAnimatedStyle(() => ({ transform: [{ scaleX: fill.get() }] }));
  return (
    <View style={styles.track}>
      <Animated.View style={[styles.fill, winner ? styles.fillWinner : null, animated]} testID={winner ? "poll-bar-winner" : undefined} />
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: 12, marginHorizontal: 18 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
  list: { gap: 12 },
  poll: { backgroundColor: "rgba(255,255,255,0.03)", borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, gap: 12, padding: 14 },
  pollCompact: { borderTopColor: colors.border, borderTopWidth: 1, gap: 12, paddingTop: 12 },
  cancelledList: { gap: 4 },
  struck: { textDecorationLine: "line-through" },
  pollHead: { alignItems: "flex-start", flexDirection: "row", gap: 10 },
  flex: { flex: 1, gap: 2, minWidth: 0 },
  question: { fontSize: 16, fontWeight: "900" },
  quiet: { color: roles.quiet },
  label: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 1, textTransform: "uppercase" },
  ownRow: { alignItems: "center", flexDirection: "row", gap: 8, paddingVertical: 2 },
  choose: { gap: 8 },
  options: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  option: { alignItems: "center", borderColor: "rgba(255,255,255,0.18)", borderRadius: radius.lg, borderWidth: 1, flexDirection: "row", gap: 6, justifyContent: "center", minHeight: 44, paddingHorizontal: 14 },
  optionChosen: { backgroundColor: "rgba(35,170,225,0.15)", borderColor: colors.cyan },
  optionText: { color: "rgba(255,255,255,0.85)", fontWeight: "700" },
  optionTextChosen: { color: colors.cyan },
  dim: { opacity: 0.5 },
  submitRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 10 },
  reason: { gap: 8 },
  start: { alignSelf: "flex-start" },
  ok: { color: colors.success, fontWeight: "800" },
  warn: { color: roles.warn, fontWeight: "800" },
  result: { gap: 10 },
  resultTop: { borderTopColor: colors.border, borderTopWidth: 1, paddingTop: 12 },
  resultHead: { alignItems: "baseline", flexDirection: "row", justifyContent: "space-between" },
  bar: { gap: 4, minWidth: 0 },
  barHead: { alignItems: "baseline", flexDirection: "row", gap: 10 },
  rowText: { color: "rgba(255,255,255,0.8)" },
  winnerText: { color: colors.white, fontWeight: "900" },
  track: { backgroundColor: "rgba(255,255,255,0.1)", borderRadius: 999, height: 8, overflow: "hidden" },
  fill: { backgroundColor: "rgba(255,255,255,0.35)", borderRadius: 999, height: 8, transformOrigin: "left", width: "100%" },
  fillWinner: { backgroundColor: colors.cyan },
});

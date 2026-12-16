import { Ionicons } from "@expo/vector-icons";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AccessibilityInfo, Alert, StyleSheet, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withTiming } from "react-native-reanimated";
import { Button } from "../Button";
import { Card } from "../Card";
import { FormInput } from "../FormInput";
import { ErrorState, SkeletonList } from "../ListState";
import { SegmentedTabs } from "../SegmentedTabs";
import { Body, Muted } from "../Text";
import { CountUp, Glow, useReduceMotion } from "../motion";
import { api, errorMessage } from "../../lib/api";
import { idSegment } from "../../lib/apiIds";
import { openWebsite } from "../../lib/openLink";
import {
  applyAnswer, approvePath, checkinCounterText, checkinCounts, checkinFilter, checkinMatches, checkinStatusText, checkinSummary,
  feeAmount, memberGroups, onsiteChip, placementMessage, shownStatus, tournamentFullMessage,
  type CheckinAnswer, type CheckinBoardData, type CheckinFilter, type CheckinRow as Row, type CheckinStatus, type Pending,
} from "../../lib/tournamentCheckin";
import { playMoment } from "../../lib/tournamentHaptics";
import { viennaTime } from "../../lib/vienna";
import { useLiveRefresh } from "../../realtime/LiveChangesProvider";
import { colors, motion, radius, roles, numeric } from "../../theme";

// Reiter „Check-in“ der Turnierleitung (#1161, #2393): vor Ort checkt die Turnierleitung am Handy mit einem Tipp ein -
// dieselbe Liste und derselbe Weg wie im Web (CheckinBoard.jsx). Oben „13 von 16 da“ mit Balken, darunter Suche und
// Filter; je Zeile „Da“, „Rückgängig“ und „Nicht erschienen“. Teams stehen als eine Zeile da, mit Aufstellung oder
// Mitgliedern. Der Zähler stimmt sofort (optimistisch); geht es schief, springt die Zeile zurück und die Meldung sagt warum.
// Rückfragen: „Nicht erschienen“, wenn dann jemand von der Warteliste nachrückt, und „Turnier ist voll“ (#2938).
// Ausstehende Anmeldungen gibt die Turnierverwaltung im Web frei („Erst freigeben“). Kassieren vor Ort (#2869) bleibt im
// Web - die App zeigt nur das Etikett.

const FILTERS: Array<[CheckinFilter, string]> = [["missing", "Fehlen noch"], ["present", "Da"], ["all", "Alle"]];
const ease = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

export function CheckinBoard({ slug, tournamentId, enabled = true, onMessage }: { slug: string; tournamentId: string; enabled?: boolean; onMessage: (text: string) => void }) {
  const [board, setBoard] = useState<CheckinBoardData | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<CheckinFilter>("all");
  // Was gerade gespeichert wird: Kennung → neuer Stand. Gilt vor dem Stand vom Server, bis der Server antwortet.
  const [pending, setPending] = useState<Pending>({});
  const pendingRef = useRef<Pending>({});
  // Frisch abgehakt (diese Sitzung): nur dort leuchtet der Kreis einmal auf.
  const [fresh, setFresh] = useState<Record<string, boolean>>({});

  // Veraltete Antworten verwerfen (wie im Web): eine Liste, die vor dem eigenen Tipp angefragt wurde, kennt ihn nicht.
  const requests = useRef(0);
  const changes = useRef(0);
  const load = useCallback(async () => {
    const mine = ++requests.current;
    const changesAtStart = changes.current;
    try {
      const { data } = await api.get<CheckinBoardData>(`/tournaments/${idSegment(slug)}/lead/checkin`);
      if (mine !== requests.current || changesAtStart !== changes.current) return;
      setBoard(data || { rows: [] });
      setError("");
    } catch (err) {
      if (mine !== requests.current) return;
      setError(errorMessage(err, "Die Liste lässt sich gerade nicht laden."));
    }
  }, [slug]);
  useEffect(() => { void load(); }, [load]);
  // Zwei Helfer am Einlass: was der andere abhakt, kommt hier an.
  useLiveRefresh(() => load(), ["tournaments"], { enabled, fallbackMs: 15000 });

  const rows = useMemo(() => board?.rows || [], [board]);
  const counts = checkinCounts(rows, pending);
  const shown = useMemo(() => rows.filter((row) => checkinMatches(row, query) && checkinFilter(row, filter, pending)), [rows, query, filter, pending]);

  const setStatus = async (row: Row, status: CheckinStatus, extra: { allow_overbooking?: boolean } = {}) => {
    // Doppeltipp: solange die Zeile gespeichert wird, geht kein zweiter Tipp hinaus.
    if (pendingRef.current[row.id]) return;
    pendingRef.current = { ...pendingRef.current, [row.id]: status };
    changes.current += 1;
    setPending(pendingRef.current);
    if (status === "checked_in") {
      setFresh((now) => ({ ...now, [row.id]: true }));
      // Check-in geschafft (#1168): einmal kurz - mit dem Häkchen, das gleich dasteht.
      playMoment("checkIn");
    }
    try {
      const { data } = await api.post<CheckinAnswer>(`/tournaments/${idSegment(board?.tournament?.id || tournamentId || slug)}/registrations/${idSegment(row.id)}/checkin`, { status, ...extra });
      const said = [checkinStatusText(status, data), placementMessage(data?.placement)?.text].filter(Boolean).join(" ");
      onMessage(`${row.name}: ${said}`);
      AccessibilityInfo.announceForAccessibility?.(`${row.name}: ${said}`);
      setBoard((now) => applyAnswer(now, row.id, status, data));
    } catch (err) {
      setFresh((now) => ({ ...now, [row.id]: false }));
      const full = extra.allow_overbooking ? "" : tournamentFullMessage(err);
      if (full) {
        Alert.alert("Turnier ist voll.", full, [
          { text: "Abbrechen", style: "cancel" },
          { text: "Trotzdem eintragen", onPress: () => { void setStatus(row, status, { allow_overbooking: true }); } },
        ]);
      } else {
        onMessage(`${row.name}: ${errorMessage(err, "Das hat nicht geklappt – bitte noch einmal.")}`);
      }
    } finally {
      changes.current += 1;
      const next = { ...pendingRef.current };
      delete next[row.id];
      pendingRef.current = next;
      setPending(next);
    }
  };

  const ask = (row: Row, status: CheckinStatus) => {
    // Rückfrage vor „Nicht erschienen“: rückt dann jemand von der Warteliste nach, lässt sich das nicht einfach zurücknehmen.
    if (status === "no_show" && board?.waitlist_moves_up) {
      Alert.alert(`${row.name} nicht erschienen?`, "Dann rückt jemand von der Warteliste nach – das lässt sich nicht einfach rückgängig machen.", [
        { text: "Abbrechen", style: "cancel" },
        { text: "Ja, nicht erschienen", style: "destructive", onPress: () => { void setStatus(row, "no_show"); } },
      ]);
      return;
    }
    void setStatus(row, status);
  };

  if (error && !board) {
    return <ErrorState title="Check-in" detail={error} onRetry={() => { void load(); }} />;
  }
  if (!board) return <SkeletonList count={3} hasImage={false} />;
  if (board.applies === false) {
    return <Card><Muted testID="lead-checkin-none-here">In einer Liga-Staffel checkt jedes Spiel für sich ein – hier gibt es keine Liste.</Muted></Card>;
  }

  const approveId = board.tournament?.id || tournamentId || slug;
  return (
    <View style={styles.stack} testID="lead-checkin">
      <CheckinCounter present={counts.present} total={counts.total} summary={checkinSummary(counts)} />
      <FormInput
        label="Suchen"
        value={query}
        onChangeText={setQuery}
        placeholder={board.team_mode ? "Team, Kürzel oder Mitglied" : "Name oder Spielname"}
        autoCorrect={false}
        returnKeyType="search"
        testID="lead-checkin-search"
      />
      <SegmentedTabs
        value={filter}
        onChange={setFilter}
        label="Filter"
        items={FILTERS.map(([key, label]) => ({ key, label: `${label} (${key === "missing" ? counts.missing : key === "present" ? counts.present : counts.total})` }))}
      />
      {rows.length === 0 ? (
        <Card><Muted testID="lead-checkin-empty">Noch keine Anmeldungen.</Muted></Card>
      ) : shown.length === 0 ? (
        <Card>
          <Muted testID="lead-checkin-nobody">{query ? `Niemand passt zu „${query}“.` : filter === "missing" ? "Alle da – niemand fehlt mehr." : "Hier ist gerade niemand."}</Muted>
        </Card>
      ) : null}
      {shown.map((row) => (
        <CheckinRowCard
          key={row.id}
          row={row}
          status={shownStatus(row, pending)}
          saving={Boolean(pending[row.id])}
          fresh={Boolean(fresh[row.id])}
          onStatus={(status) => ask(row, status)}
          onApprove={() => openWebsite(approvePath(approveId))}
        />
      ))}
      <Muted>
        {board.tournament?.self_checkin
          ? "Spieler können auch selbst einchecken – was hier steht, gilt für beide Wege. "
          : "Vor Ort checkt nur die Turnierleitung ein. "}
        Jeder Tipp steht im Protokoll. Freigeben, Ablehnen und Kassieren gehen in der Turnierverwaltung im Web.
      </Muted>
    </View>
  );
}

/** „13 von 16 da“ mit Balken - die Zahl zählt beim Abhaken vom alten Stand hoch, der Balken wächst mit. */
function CheckinCounter({ present, total, summary }: { present: number; total: number; summary: string }) {
  const previous = useRef(0);
  const from = previous.current;
  useEffect(() => { previous.current = present; }, [present]);
  const reduce = useReduceMotion();
  const share = total ? present / total : 0;
  const fill = useSharedValue(share);
  useEffect(() => {
    fill.value = reduce ? share : withTiming(share, { duration: motion.mid, easing: ease });
  }, [fill, reduce, share]);
  const barStyle = useAnimatedStyle(() => ({ transform: [{ scaleX: fill.value }] }));
  return (
    <Card style={styles.counter} testID="lead-checkin-counter">
      <View style={styles.counterLine} accessible accessibilityLabel={checkinCounterText({ present, total })} accessibilityLiveRegion="polite">
        <CountUp value={present} from={from} playKey={String(present)} flash={false} variant="title" testID="lead-checkin-present" />
        <Muted style={styles.counterOf} testID="lead-checkin-total">von {total} da</Muted>
      </View>
      <View style={styles.track}>
        <Animated.View style={[styles.bar, barStyle]} testID="lead-checkin-bar" />
      </View>
      {summary ? <Muted testID="lead-checkin-summary">{summary}</Muted> : null}
    </Card>
  );
}

function Chip({ text, tone, testID }: { text: string; tone: "warn" | "ok" | "brand" | "quiet"; testID?: string }) {
  const color = tone === "warn" ? roles.warn : tone === "ok" ? roles.ok : tone === "brand" ? roles.brand : roles.muted;
  return <Muted style={[styles.chip, { borderColor: color, color }]} testID={testID}>{text}</Muted>;
}

function CheckinRowCard({ row, status, saving, fresh, onStatus, onApprove }: {
  row: Row; status: string; saving: boolean; fresh: boolean; onStatus: (status: CheckinStatus) => void; onApprove: () => void;
}) {
  const here = status === "checked_in";
  const gone = status === "no_show";
  const at = here && row.checked_in_at ? viennaTime(row.checked_in_at, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : "";
  const onsite = onsiteChip(row);
  const amount = feeAmount(row);
  return (
    <Card style={[styles.row, here && styles.rowHere, gone && styles.rowGone]} testID={`lead-checkin-row-${row.id}`}>
      <View style={styles.line}>
        <View style={[styles.mark, here && styles.markHere]} testID={`lead-checkin-mark-${row.id}`}>
          {here ? <Ionicons name="checkmark" size={26} color={roles.ok} /> : null}
          {here ? <Glow active={fresh} tone="ok" peak={0.35} radius={24} /> : null}
        </View>
        <View style={styles.flex}>
          <Body style={styles.strong}>{row.team_tag ? `[${row.team_tag}] ` : ""}{row.name}</Body>
          {row.ingame_name ? <Muted>{row.ingame_name}</Muted> : null}
          {here ? <Muted style={styles.ok} testID={`lead-checkin-at-${row.id}`}>Da{at ? ` · ${at}` : ""}</Muted> : null}
        </View>
        {here || gone ? (
          <Button label="Rückgängig" variant="quiet" compact icon="arrow-undo" onPress={() => onStatus("approved")} disabled={saving} accessibilityLabel={`${row.name}: Rückgängig`} testID={`lead-checkin-undo-${row.id}`} />
        ) : status === "pending" ? (
          // Freigabe offen: erst freigeben - die Freigabe prüft Platz und Startgeld. Abhaken geht danach.
          <Button label="Erst freigeben" variant="secondary" compact onPress={onApprove} accessibilityLabel={`${row.name}: erst freigeben (öffnet die Website)`} testID={`lead-checkin-approve-${row.id}`} />
        ) : (
          <Button label="Da" compact arrow={false} onPress={() => onStatus("checked_in")} disabled={saving} accessibilityLabel={`${row.name} ist da`} testID={`lead-checkin-here-${row.id}`} />
        )}
      </View>
      <View style={styles.chips}>
        {onsite ? <Chip text={onsite} tone={row.fee_method ? "ok" : "warn"} testID={`lead-checkin-onsite-${row.id}`} /> : null}
        {row.fee === "open" ? <Chip text={`Startgeld offen${amount ? ` · ${amount}` : ""}`} tone="warn" testID={`lead-checkin-fee-${row.id}`} /> : null}
        {status === "pending" ? <Chip text="Freigabe offen" tone="quiet" /> : null}
        {row.onsite ? <Chip text="Vor Ort angemeldet" tone="brand" /> : null}
        {gone ? <Chip text="Nicht erschienen" tone="warn" testID={`lead-checkin-gone-${row.id}`} /> : null}
      </View>
      {!here && !gone ? (
        <Button label="Nicht erschienen" variant="quiet" compact icon="person-remove-outline" onPress={() => onStatus("no_show")} disabled={saving} accessibilityLabel={`${row.name} nicht erschienen`} style={styles.end} testID={`lead-checkin-noshow-${row.id}`} />
      ) : null}
      {row.kind === "team" ? <TeamMembers row={row} /> : null}
    </Card>
  );
}

function TeamMembers({ row }: { row: Row }) {
  const members = row.members || [];
  if (!members.length) return null;
  return (
    <View style={styles.members} testID={`lead-checkin-members-${row.id}`}>
      <Muted>{row.lineup_set ? "Aufstellung" : "Keine Aufstellung – ganzes Team"} · {row.members_present ?? 0} von {members.length} sagen „Ich bin da“</Muted>
      {memberGroups(row).map((group) => (
        <View key={group.key} style={styles.chips}>
          {group.label ? <Muted style={styles.groupLabel}>{group.label}</Muted> : null}
          {group.members.map((member) => (
            <Muted key={member.id} style={[styles.member, member.present && styles.memberHere]} accessibilityLabel={`${member.present ? "da: " : ""}${member.name}${member.leader ? " (Leitung)" : ""}`}>
              {member.name}{member.leader ? " (Leitung)" : ""}
            </Muted>
          ))}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { backgroundColor: roles.ok, borderRadius: 3, height: 6, transformOrigin: "left", width: "100%" },
  chip: { borderRadius: radius.sm, borderWidth: 1, fontSize: 12, fontWeight: "800", paddingHorizontal: 6, paddingVertical: 2 },
  chips: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 6 },
  counter: { gap: 10 },
  counterLine: { alignItems: "baseline", flexDirection: "row", gap: 8 },
  counterOf: { ...numeric, fontWeight: "800" },
  end: { alignSelf: "flex-end" },
  flex: { flex: 1, minWidth: 0 },
  groupLabel: { fontSize: 12, fontWeight: "900", textTransform: "uppercase" },
  line: { alignItems: "center", flexDirection: "row", gap: 12 },
  mark: { alignItems: "center", borderColor: colors.border, borderRadius: 24, borderWidth: 2, height: 48, justifyContent: "center", width: 48 },
  markHere: { backgroundColor: "rgba(31,208,142,0.15)", borderColor: roles.ok },
  member: { borderColor: colors.border, borderRadius: radius.sm, borderWidth: 1, fontSize: 13, paddingHorizontal: 6, paddingVertical: 2 },
  memberHere: { borderColor: "rgba(31,208,142,0.5)", color: colors.white },
  members: { borderTopColor: colors.border, borderTopWidth: 1, gap: 6, paddingTop: 8 },
  ok: { color: roles.ok, fontWeight: "800" },
  row: { gap: 8 },
  rowGone: { borderColor: "rgba(255,159,67,0.35)" },
  rowHere: { backgroundColor: "rgba(31,208,142,0.06)", borderColor: "rgba(31,208,142,0.45)" },
  stack: { gap: 10 },
  strong: { fontWeight: "900" },
  track: { backgroundColor: "rgba(255,255,255,0.1)", borderRadius: 3, height: 6, overflow: "hidden" },
});

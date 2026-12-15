import React, { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withTiming } from "react-native-reanimated";
import { countDelay, countsUp } from "../../lib/countUp";
import { ZONE_COLORS, ZONE_LABELS, zoneLegend } from "../../lib/leagueTeam";
import { CHANGED_HOLD_MS, moveLabel, rowKey, tableChanges, type RankMove } from "../../lib/standingsMotion";
import type { StandingsTable } from "../../lib/tournamentView";
import { CountUp, Glow, useReduceMotion } from "../motion";
import { YouFrame, YouTag } from "../YouFrame";
import { youSpeech } from "../../lib/youLabel";
import { colors, motion, radius, roles, surfaces, numeric, typeScale } from "../../theme";

const EASE_OUT = Easing.bezier(0.23, 1, 0.32, 1);
const EASE_IN_OUT = Easing.bezier(0.77, 0, 0.175, 1);

// Gruppen, Liga und Swiss als Tabelle statt Baum-Spalten (#1563): je Gruppe eine Tabelle, Platz, Name, Spiele, Siege,
// Unentschieden, Niederlagen, Differenz (Swiss: Buchholz) und Punkte. Deine Zeile trägt die Ecken-Klammern und das Etikett „Du“
// bzw. „Dein Team“ (#1316, YouFrame - an der Kante, die Tabelle schneidet ab), Ausgeschiedene leise markiert.
// Die Punkte zählen beim Öffnen hoch, je Zeile leicht versetzt (#1969); beim Live-Nachladen leuchtet nur ein neuer
// Stand kurz auf. Liga-Staffeln (#2173, docs/LIGA.md F.1/F.2): Zonen für Auf- und Abstieg als farbige Kante je Zeile mit Legende
// darunter (nur die vorkommenden, Wort statt nur Farbe), über der Tabelle „Endstand · abgeschlossen am …“, sobald sie eingefroren ist.
// Nachmeldung (#2422): „Nachgemeldet ab Woche X“ klein unter dem Namen - erklärt die kleinere Spielzahl, wie im Web.
// Schweizer System (#1559, #2590): „Weiter“, „Ausgeschieden“ oder „Gleichstand an der Grenze“ nach der Abschlussregel klein
// unter dem Namen (Wort, nicht nur Farbe), und die Spalte „MBH“, wenn das Median-Buchholz zählt.

const SWISS_COLORS = { advance: roles.ok, tiebreak: roles.warn, exit: roles.muted } as const;
const COLUMN_HINTS: Record<string, string> = { Sp: "Spiele", S: "Siege", U: "Unentschieden", N: "Niederlagen", Diff: "Differenz", BH: "Buchholz", MBH: "Median-Buchholz", Pkt: "Punkte" };

// Pfeile und Bewegung (#1179, wie StandingsTable.jsx im Web): neben dem Platz ▲2 (Cyan) oder ▼1 (grau) seit dem vorigen
// Spieltag, bis zum nächsten Ergebnis. Kommt beim Live-Nachladen ein neuer Stand, leuchtet jede geänderte Zeile sechs
// Sekunden cyan nach und eine verschobene gleitet von ihrem alten Platz an den neuen (nur Verschieben, UI-Thread); die
// Pfeile blenden gestaffelt ein. „Bewegung reduzieren“: kein Gleiten, die geänderte Zeile ist nur ruhig markiert.

/** Was sich beim letzten neuen Stand geändert hat - leer beim ersten Stand und nach `CHANGED_HOLD_MS`. */
function useTableChanges(tables: StandingsTable[]) {
  const previous = useRef<StandingsTable[] | null>(null);
  const [state, setState] = useState<{ changed: Set<string>; shifts: Map<string, number>; stamp: number }>(() => ({ changed: new Set(), shifts: new Map(), stamp: 0 }));
  // Der Timer gehört zur letzten echten Änderung (wie useChangedKeys im Web): ein Nachladen ohne Änderung lässt ihn laufen,
  // erst die nächste Änderung oder das Aushängen löscht ihn - sonst bliebe die Markierung stehen (Review #1179).
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    const before = previous.current;
    previous.current = tables;
    if (!before || before === tables) return;
    const next = tableChanges(before, tables);
    if (!next.changed.size && !next.shifts.size) return;
    setState({ ...next, stamp: Date.now() });
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      timer.current = null;
      setState((current) => ({ ...current, changed: new Set() }));
    }, CHANGED_HOLD_MS);
  }, [tables]);
  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);
  return state;
}

export function StandingsTables({ tables, empty, finalNote = "", mineLabel = "Du" }: { tables: StandingsTable[]; empty: string; finalNote?: string; mineLabel?: string }) {
  const changes = useTableChanges(tables);
  const reduce = useReduceMotion();
  if (!tables.length) return <Text style={styles.empty}>{empty}</Text>;
  return (
    <View style={styles.wrap}>
      {finalNote ? (
        <View style={styles.final} testID="standings-final">
          <Text style={styles.finalText}>{finalNote}</Text>
        </View>
      ) : null}
      {tables.map((table) => {
        // Platz für die Pfeile nur, wenn in dieser Tabelle jemand gewandert ist.
        const moves = table.rows.some((row) => row.move && row.move.direction !== "same");
        return (
        <View key={table.key} style={styles.table} testID={`standings-table-${table.key}`}>
          {table.title ? <Text style={styles.title} accessibilityRole="header">{table.title}</Text> : null}
          <View style={[styles.row, styles.headRow]} accessibilityRole="header">
            <Text style={[styles.rank, moves && styles.rankWide, styles.headText]}>#</Text>
            <Text style={[styles.name, styles.headText]}>Name</Text>
            {table.columns.map((column) => (
              <Text key={column} style={[styles.cell, styles.headText, column === "Pkt" && styles.points]} accessibilityLabel={COLUMN_HINTS[column]}>{column}</Text>
            ))}
          </View>
          {table.rows.map((row, rowIndex) => {
            const key = rowKey(table.key, row.id);
            const changed = changes.changed.has(key);
            return (
            <Slide key={row.id} shift={changes.shifts.get(key) || 0} stamp={changes.stamp}>
            <YouFrame
              active={row.mine}
              inset
              style={[styles.row, row.zone ? { borderLeftColor: ZONE_COLORS[row.zone], borderLeftWidth: 3 } : null, changed && reduce ? styles.changedStill : null]}
              testID={`standings-row-${table.title || "all"}-${row.rank}`}
              accessible
              accessibilityLabel={`Platz ${row.rank}${moveLabel(row.move) ? ` (${moveLabel(row.move)})` : ""}: ${row.name}${row.mine ? ` (${youSpeech(mineLabel)})` : ""}${row.out ? `, ${row.out}` : ""}${row.swiss ? `, ${row.swiss.text}` : ""}${row.zone ? `, ${ZONE_LABELS[row.zone]}` : ""}${row.late ? `, ${row.late}` : ""}. ${table.columns.map((column, index) => `${COLUMN_HINTS[column]} ${row.cells[index]}`).join(", ")}`}
            >
              {changed ? <Glow active trigger={changes.stamp} tone="brand" peak={0.28} radius={0} testID={`standings-changed-${row.id}`} /> : null}
              <View style={[styles.rankBox, moves && styles.rankWide]}>
                <Text style={[styles.rankText, row.rank === 1 && styles.first]} maxFontSizeMultiplier={1.4}>{row.rank}</Text>
                <MoveArrow move={row.move} index={rowIndex} id={row.id} />
              </View>
              <View style={styles.nameBox}>
                <Text style={[styles.nameText, row.mine && styles.mineText, row.out && styles.out]} numberOfLines={2} maxFontSizeMultiplier={1.4}>{row.name}</Text>
                {row.mine ? <YouTag label={mineLabel} testID={`standings-you-${row.id}`} /> : null}
                {row.out ? <Text style={styles.outTag}>{row.out}</Text> : null}
                {row.swiss ? <Text style={[styles.swissTag, { color: SWISS_COLORS[row.swiss.tone] }]} testID={`standings-swiss-${row.id}`} maxFontSizeMultiplier={1.4}>{row.swiss.text}</Text> : null}
                {row.late ? <Text style={styles.lateTag} testID={`standings-late-${row.id}`} maxFontSizeMultiplier={1.4}>{row.late}</Text> : null}
              </View>
              {row.cells.map((cell, index) => (table.columns[index] === "Pkt" ? (
                <CountUp key="Pkt" value={cell} delay={countDelay(rowIndex)} play={countsUp(rowIndex)} style={[styles.cell, styles.points]} containerStyle={styles.pointsBox} />
              ) : (
                <Text key={table.columns[index]} style={styles.cell} maxFontSizeMultiplier={1.4}>{cell}</Text>
              )))}
            </YouFrame>
            </Slide>
            );
          })}
          {zoneLegend(table.rows).length ? (
            <View style={styles.legend} testID={`standings-zones-${table.key}`}>
              {zoneLegend(table.rows).map((item) => (
                <View key={item.zone} style={styles.legendItem}>
                  <View style={[styles.legendSwatch, { backgroundColor: ZONE_COLORS[item.zone] }]} />
                  <Text style={styles.legendText}>{item.label}</Text>
                </View>
              ))}
            </View>
          ) : null}
        </View>
        );
      })}
    </View>
  );
}

/** Der Pfeil neben dem Platz: ▲ in Cyan hinauf, ▼ grau hinunter, mit Zahl. Blendet gestaffelt ein (3 px, 200 ms). */
function MoveArrow({ move, index, id }: { move: RankMove | null; index: number; id: string }) {
  const reduce = useReduceMotion();
  const shown = useSharedValue(reduce ? 1 : 0);
  const signature = move ? `${move.direction}${move.by}` : "";
  useEffect(() => {
    if (!signature || signature.startsWith("same")) return;
    if (reduce) {
      shown.set(1);
      return;
    }
    shown.set(0);
    shown.set(withDelay(160 + Math.min(index, 12) * 35, withTiming(1, { duration: 200, easing: EASE_OUT })));
  }, [index, reduce, shown, signature]);
  const up = move?.direction === "up";
  const animated = useAnimatedStyle(() => ({ opacity: shown.get(), transform: [{ translateY: (1 - shown.get()) * (up ? 3 : -3) }] }));
  if (!move || move.direction === "same") return null;
  return (
    <Animated.View style={[styles.move, animated]} testID={`standing-move-${id}`} accessibilityLabel={moveLabel(move)}>
      <Text style={[styles.moveText, up ? styles.moveUp : styles.moveDown]} maxFontSizeMultiplier={1.3}>{up ? "▲" : "▼"}{move.by}</Text>
    </Animated.View>
  );
}

/**
 * Eine Zeile, die beim neuen Stand ihren Platz wechselt, gleitet von dort, wo sie war (`shift` Zeilen höher oder tiefer),
 * an den neuen Platz - die Höhe misst die Zeile selbst. Nur Verschieben, auf dem UI-Thread; reduziert: sofort am Platz.
 */
function Slide({ shift, stamp, children }: { shift: number; stamp: number; children: React.ReactNode }) {
  const reduce = useReduceMotion();
  const offset = useSharedValue(0);
  const height = useRef(40);
  useEffect(() => {
    if (!shift || !stamp || reduce) return;
    offset.set(shift * height.current);
    offset.set(withTiming(0, { duration: motion.slow, easing: EASE_IN_OUT }));
  }, [offset, reduce, shift, stamp]);
  const animated = useAnimatedStyle(() => ({ transform: [{ translateY: offset.get() }] }));
  return (
    <Animated.View style={[shift ? styles.lifted : null, animated]} onLayout={(event) => { if (event.nativeEvent.layout.height > 0) height.current = event.nativeEvent.layout.height; }}>
      {children}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 16 },
  empty: { color: roles.muted, fontSize: 14 },
  table: { backgroundColor: surfaces.s1, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, overflow: "hidden" },
  title: { color: colors.white, fontSize: 15, fontWeight: "900", paddingHorizontal: 10, paddingTop: 10, paddingBottom: 6 },
  row: { alignItems: "center", borderTopColor: "rgba(255,255,255,0.06)", borderTopWidth: 1, flexDirection: "row", minHeight: 40, paddingHorizontal: 8, paddingVertical: 4 },
  headRow: { minHeight: 30 },
  headText: { color: roles.quiet, fontSize: typeScale.label, fontWeight: "900" },
  rank: { color: roles.muted, fontSize: 13, fontVariant: ["tabular-nums"], fontWeight: "900", width: 24 },
  rankBox: { alignItems: "center", flexDirection: "row", gap: 3, width: 24 },
  rankWide: { width: 46 },
  rankText: { color: roles.muted, fontSize: 13, fontVariant: ["tabular-nums"], fontWeight: "900", minWidth: 16 },
  move: { flexDirection: "row" },
  moveText: { fontSize: typeScale.label, fontVariant: ["tabular-nums"], fontWeight: "900" },
  moveUp: { color: roles.brand },
  moveDown: { color: roles.quiet },
  changedStill: { backgroundColor: "rgba(35,170,225,0.18)" },
  lifted: { zIndex: 1 },
  first: { color: roles.honor },
  name: { flex: 1 },
  nameBox: { alignItems: "center", flex: 1, flexDirection: "row", flexWrap: "wrap", gap: 6, minWidth: 0 },
  nameText: { color: colors.white, flexShrink: 1, fontSize: 13, fontWeight: "800" },
  mineText: { color: roles.brand },
  out: { color: roles.quiet, textDecorationLine: "line-through" },
  outTag: { color: roles.warn, fontSize: typeScale.label, fontWeight: "900" },
  lateTag: { color: roles.brand, fontSize: typeScale.label, fontWeight: "800" },
  swissTag: { fontSize: typeScale.label, fontWeight: "800" },
  cell: { color: roles.muted, fontSize: 12, fontVariant: ["tabular-nums"], textAlign: "right", width: 30 },
  points: { ...numeric, color: colors.white, fontWeight: "900", width: 34 },
  pointsBox: { width: 34 },
  final: { alignSelf: "flex-start", borderColor: "rgba(255,215,0,0.4)", borderRadius: radius.sm, borderWidth: 1, paddingHorizontal: 8, paddingVertical: 4 },
  finalText: { color: roles.honor, fontSize: 12, fontWeight: "900" },
  legend: { borderTopColor: "rgba(255,255,255,0.06)", borderTopWidth: 1, flexDirection: "row", flexWrap: "wrap", gap: 12, paddingHorizontal: 10, paddingVertical: 8 },
  legendItem: { alignItems: "center", flexDirection: "row", gap: 6 },
  legendSwatch: { borderRadius: 1, height: 10, width: 4 },
  legendText: { color: roles.muted, fontSize: typeScale.label },
});

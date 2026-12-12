import { Ionicons } from "@expo/vector-icons";
import React, { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import Svg, { Circle, G, Polyline, Rect, Text as SvgText, TSpan } from "react-native-svg";
import { exitLabel, lineRuns, seasonLabelLines, seasonLine, type SeasonLine, type SeasonLineRow } from "../../lib/leagueSeasonLine";
import { colors, roles } from "../../theme";
import { Card } from "../Card";
import { Heading, Muted } from "../Text";

// Saisonverlauf als Linie (#2590; Web: components/tls/league/LeagueSeasonLine.jsx, #1630): je abgeschlossener Season ein Punkt auf der
// Leiter aus Liga N und Platz - ein Aufstieg hebt die Linie, auch wenn der Platz in der höheren Liga N schlechter ist. Liga N steht als
// Band, der Platz am Punkt. Profil: eine Linie für die Person; Teamseite: je Co-Team eine, höchstens vier (die besten zuerst), der Rest
// als Satz darunter. Ein Rückzug ist ein grauer Punkt „ausgetreten“, die Linie dort unterbrochen. Unter zwei Seasons: nichts.
// Gleiche Maße, Farben und Regeln wie im Web; ist die Linie breiter als der Bildschirm, wischt man sie seitlich. Die Breite der Namen
// wird geschätzt (die App misst kein SVG); Vorleser hören den ganzen Verlauf als einen Satz. Ohne Bewegung - die Linie steht einfach da.

const COLORS = ["#23AAE1", "#E5E7EB", "#ADE5FD", "#9CA3AF"];
const DASHES = [undefined, "6 4", "2 4", "10 4 2 4"];
const EXIT_COLOR = "#6B7280";
// Liga-Bänder, Season-Namen und „ausgetreten“ wie im Web (leagueBadge.css): Weiß mit 55 %.
const FAINT = "rgba(255,255,255,0.55)";
const GUTTER = 58;
const BAND = 52;
const TOP = 16;
const BOTTOM = 24;
const LINE = 12;
const STEP = 64;
const LABEL_AIR = 14;
const EXIT_AIR = 6;
const CHAR = 6.2;
const LABEL_GAP = 11;
const EXIT_SHIFT = 11;
const hitsCircle = (spot: number, cy: number) => spot > cy - 9 && spot < cy + 16;

/** Was Vorleser hören: je Linie Season, Liga N und Platz (bzw. der Rückzug). */
export function seasonLineSummary(line: SeasonLine, byTeam: boolean): string {
  return line.series.map((series) => {
    const points = series.points.map((point) => (point.exit
      ? `${point.season}: Liga ${point.level}, ${exitLabel(point.exit)}`
      : `${point.season}: Liga ${point.level}, Platz ${point.rank}${point.of ? ` von ${point.of}` : ""}${point.champion ? ", Meister" : ""}`));
    return `${byTeam ? `${series.name} – ` : ""}${points.join("; ")}`;
  }).join(". ");
}

export function LeagueSeasonLine({ rows, byTeam = false, playing = [], testID = "league-season-line" }: {
  rows?: SeasonLineRow[] | null;
  byTeam?: boolean;
  playing?: Array<string | null | undefined>;
  testID?: string;
}) {
  const [box, setBox] = useState(0);
  const line = seasonLine(rows, { byTeam, limit: COLORS.length, playing });
  if (!line) return null;
  const names = line.seasons.map((season) => seasonLabelLines(season.name));
  const exits = line.series.flatMap((row) => row.points.filter((point) => point.exit).map((point) => exitLabel(point.exit)));
  const labels = { season: Math.max(0, ...names.flat().map((text) => text.length * CHAR)), exit: Math.max(0, ...exits.map((text) => text.length * CHAR)) };
  const first = line.levels[0];
  const last = line.levels[line.levels.length - 1];
  const bands = Array.from({ length: last - first + 1 }, (_, at) => first + at);
  const rowsOfNames = Math.max(...names.map((parts) => parts.length));
  const step = Math.max(STEP, Math.ceil(labels.season) + LABEL_AIR, Math.ceil(labels.exit) + EXIT_AIR);
  const pad = Math.max(28, Math.ceil(Math.max(labels.season, labels.exit) / 2) + 4);
  const width = Math.max(box, GUTTER + 2 * pad + (line.seasons.length - 1) * step);
  const height = TOP + bands.length * BAND + BOTTOM + (rowsOfNames - 1) * LINE;
  const span = width - GUTTER - 2 * pad;
  const x = (index: number) => GUTTER + pad + (line.seasons.length > 1 ? (index * span) / (line.seasons.length - 1) : span / 2);
  const y = (value: number) => TOP + (value - (first - 1)) * BAND + 6;
  const yOf = (point: { exit: string | null; level: number; value: number | null }) => (point.exit ? y(point.level - 0.5) : y(point.value as number));
  const exitGroups = new Map<string, number[]>();
  line.series.forEach((row, at) => row.points.forEach((point) => {
    if (!point.exit) return;
    const key = `${point.index}-${point.level}`;
    exitGroups.set(key, [...(exitGroups.get(key) || []), at]);
  }));
  const shiftOf = (at: number, point: { index: number; level: number }) => {
    const group = exitGroups.get(`${point.index}-${point.level}`) || [at];
    return (group.indexOf(at) - (group.length - 1) / 2) * EXIT_SHIFT;
  };
  const series = line.series;
  // Wo eine Beschriftung steht (wie im Web): über dem Punkt, sonst darunter - stößt sie an eine andere oder an einen Kreis, bleibt sie weg.
  // Rückzüge zuerst; Plätze nur am Anfang, am Ende und bei einem Wechsel. Alles steht im Vorlesetext.
  const bottom = TOP + bands.length * BAND;
  const circles = new Map<number, number[]>();
  series.forEach((row) => row.points.forEach((point) => circles.set(point.index, [...(circles.get(point.index) || []), yOf(point)])));
  const placed = new Map<number, number[]>();
  const spots = new Map<string, number>();
  const place = (at: number, point: SeasonLine["series"][number]["points"][number]) => {
    const taken = placed.get(point.index) || [];
    const dots = circles.get(point.index) || [];
    const free = (spot: number) => spot >= TOP - 6 && spot < bottom && taken.every((other) => Math.abs(other - spot) >= LABEL_GAP)
      && dots.every((cy) => !hitsCircle(spot, cy));
    const spot = [yOf(point) - 10, yOf(point) + 17].find(free);
    if (spot === undefined) return;
    placed.set(point.index, [...taken, spot]);
    spots.set(`${at}-${point.index}`, spot);
  };
  const exitLabeled = new Set<string>();
  series.forEach((row, at) => row.points.forEach((point) => {
    const key = `${point.index}-${point.level}-${point.exit}`;
    if (!point.exit || exitLabeled.has(key)) return;
    exitLabeled.add(key);
    place(at, point);
  }));
  series.forEach((row, at) => row.points.forEach((point, index) => {
    if (point.exit) return;
    const before = row.points[index - 1];
    if (before && !before.exit && index !== row.points.length - 1 && before.rank === point.rank && before.level === point.level) return;
    place(at, point);
  }));
  const more = line.hidden;
  const moreText = more > 0 ? `und ${more} ${more === 1 ? "weiteres Co-Team" : "weitere Co-Teams"}` : "";
  return (
    <Card style={styles.card} testID={testID}>
      <View style={styles.titleRow}>
        <Ionicons name="trending-up" size={18} color={roles.brand} />
        <Heading>Saisonverlauf</Heading>
      </View>
      <View onLayout={(event) => setBox(Math.round(event.nativeEvent.layout.width))}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} accessibilityLabel="Saisonverlauf, seitlich wischbar">
          <View accessible accessibilityRole="image" accessibilityLabel={`Saisonverlauf: ${seasonLineSummary(line, byTeam)}${moreText ? `. ${moreText}` : ""}`}
            testID={`${testID}-chart`}>
            <Svg width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
              {bands.map((level, at) => (
                <G key={level}>
                  <Rect x={0} y={TOP + at * BAND} width={width} height={BAND} fill={at % 2 === 0 ? "rgba(35,170,225,0.05)" : "rgba(255,255,255,0.025)"} />
                  <SvgText x={8} y={TOP + at * BAND + BAND / 2 + 4} fill={FAINT} fontSize={10} fontWeight="800" letterSpacing={1.2}>{`LIGA ${level}`}</SvgText>
                </G>
              ))}
              {line.seasons.map((season, index) => (
                <SvgText key={season.key} x={x(index)} y={bottom + 16} textAnchor="middle" fill={FAINT} fontSize={10} fontWeight="700"
                  testID={`${testID}-season-${index}`}>
                  {names[index].map((part, at) => <TSpan key={`${at}-${part}`} x={x(index)} dy={at ? LINE : 0}>{part}</TSpan>)}
                </SvgText>
              ))}
              {series.map((row, at) => lineRuns(row.points).map((run) => (
                <Polyline key={`line-${row.name}-${run[0].index}`} points={run.map((point) => `${x(point.index)},${y(point.value as number)}`).join(" ")}
                  fill="none" stroke={COLORS[at]} strokeWidth={2.5} strokeDasharray={DASHES[at]} strokeLinejoin="round" strokeLinecap="round" />
              )))}
              {series.map((row, at) => row.points.map((point) => {
                const spot = spots.get(`${at}-${point.index}`);
                if (point.exit) {
                  return (
                    <G key={`${row.name}-${point.index}`} testID={`${testID}-exit-${at}-${point.index}`}>
                      <Circle cx={x(point.index) + shiftOf(at, point)} cy={yOf(point)} r={4.5} fill={EXIT_COLOR} stroke={COLORS[at]} strokeWidth={2} strokeDasharray="2 2" />
                      {spot !== undefined ? (
                        <SvgText x={x(point.index)} y={spot} textAnchor="middle" fill={FAINT} fontSize={10} fontWeight="700">{exitLabel(point.exit)}</SvgText>
                      ) : null}
                    </G>
                  );
                }
                return (
                  <G key={`${row.name}-${point.index}`} testID={`${testID}-point-${at}-${point.index}`}>
                    <Circle cx={x(point.index)} cy={y(point.value as number)} r={point.champion ? 6 : 5} fill={point.champion ? roles.honor : "#0A0A0A"}
                      stroke={point.champion ? roles.honor : COLORS[at]} strokeWidth={2.5} />
                    {spot !== undefined ? (
                      <SvgText x={x(point.index)} y={spot} textAnchor="middle" fill={colors.white} fontSize={10} fontWeight="800"
                        testID={`${testID}-rank-${at}-${point.index}`}>{`${point.rank}.`}</SvgText>
                    ) : null}
                  </G>
                );
              }))}
            </Svg>
          </View>
        </ScrollView>
      </View>
      {byTeam && series.length > 1 ? (
        <View style={styles.legend} testID={`${testID}-legend`}>
          {series.map((row, at) => (
            <View key={row.name} style={styles.legendItem}>
              <View style={[styles.swatch, { backgroundColor: COLORS[at] }]} />
              <Text style={styles.legendText}>{row.name}</Text>
            </View>
          ))}
        </View>
      ) : null}
      {moreText ? <Muted style={styles.more} testID={`${testID}-more`}>{moreText}</Muted> : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 10 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
  legend: { columnGap: 14, flexDirection: "row", flexWrap: "wrap", rowGap: 6 },
  legendItem: { alignItems: "center", flexDirection: "row", gap: 6 },
  swatch: { borderRadius: 2, height: 3, width: 16 },
  legendText: { color: "rgba(255,255,255,0.7)", flexShrink: 1, fontSize: 12 },
  more: { fontSize: 12 },
});

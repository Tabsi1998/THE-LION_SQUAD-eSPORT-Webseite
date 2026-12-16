import { Ionicons } from "@expo/vector-icons";
import React, { useState } from "react";
import { StyleSheet, View } from "react-native";
import { formatWhen } from "../../lib/format";
import {
  autoLineup,
  followLineups,
  gamesProblem,
  isSeries,
  lineupAmendClosed,
  participantsProblem,
  personIds,
  type FormGame,
  type LeagueBlock,
  type LeaguePerson,
} from "../../lib/leagueGames";
import { notPlayedText } from "../../lib/leagueResultRules";
import { colors, radius, roles, typeScale } from "../../theme";
import { Button } from "../Button";
import { MediaImage } from "../MediaImage";
import { Body, Muted } from "../Text";
import { LineupChips, ParticipantsChips } from "./LeagueReportCard";

// Die gespielten Maps eines Liga-Spiels (docs/LIGA.md, #1650; App #2590) - wie frontend/src/components/tls/league/LeagueGamesView.jsx:
// je Map Bild, Name, Modus, Sieger, Punkte und die Aufstellungen beider Seiten. Fehlt die eigene noch, tragen Captain oder Vertreter
// sie darunter nach (bis zur Frist, `PUT /matches/{id}/lineups`). Die Leitung trägt weiter im Web nach.

export type LineupAmendSend = { games: Array<{ position: number; lineup: string[] }> } | { lineup: string[] };

function until(value?: string | null): string {
  try {
    return value ? formatWhen(value) : "";
  } catch {
    return "";
  }
}

function names(people?: LeaguePerson[] | null): string {
  return (people || []).map((person) => person?.name || "Spieler").join(", ");
}

export function LeagueGamesView({ league }: { league: LeagueBlock }) {
  const games = league.games || [];
  if (!games.length) return null;
  const missing = new Set(league.lineups_missing || []);
  const series = isSeries(league);
  const sides = league.sides || [];
  return (
    <View style={styles.stack} testID="league-games">
      {games.map((game) => (
        <View key={game.position} style={styles.game} testID={`league-games-${game.position}`}>
          <View style={styles.head}>
            <MediaImage uri={game.map_image_url} style={styles.image} imageStyle={styles.imageDim} fallback={<View style={styles.image} />} />
            <View style={styles.headText}>
              <Muted style={styles.eyebrow}>Map {game.position}{game.mode_label ? ` · ${game.mode_label}` : ""}</Muted>
              {/* Map und Modus stehen ganz da (#1314). */}
              <Body style={styles.mapName}>{game.map_name || "Map"}</Body>
            </View>
          </View>
          <View style={styles.body}>
            {sides.map((side) => {
              const won = game.winner_registration_id === side.registration_id;
              const score = game.scores?.[side.registration_id];
              const lineup = game.lineups?.[side.registration_id] || [];
              return (
                <View key={side.registration_id} style={styles.side} testID={`league-games-${game.position}-${side.registration_id}`}>
                  <View style={styles.rowBetween}>
                    <View style={styles.sideName}>
                      {won ? <Ionicons name="trophy" size={14} color={roles.honor} accessibilityLabel="Sieger" /> : null}
                      <Body style={[styles.strong, won ? styles.winner : styles.quiet]}>{side.name || "Team"}</Body>
                    </View>
                    {score !== undefined && score !== null && score !== "" ? <Body style={styles.score}>{String(score)}</Body> : null}
                  </View>
                  {series && !lineup.length ? null : lineup.length ? (
                    <Muted>{names(lineup)}</Muted>
                  ) : missing.has(side.registration_id) ? (
                    <Muted style={styles.warn}>Aufstellung fehlt noch</Muted>
                  ) : <Muted>–</Muted>}
                </View>
              );
            })}
            {game.status === "replayed" ? (
              <Muted testID={`league-games-${game.position}-replayed`}>{game.replay_reason ? `Wiederholt: ${game.replay_reason}` : "Map wiederholt"}</Muted>
            ) : null}
            {game.decision === "awarded" ? (
              <Muted style={styles.warn} testID={`league-games-${game.position}-awarded`}>Zugesprochen von der Liga-Leitung</Muted>
            ) : null}
          </View>
        </View>
      ))}
      {(league.not_played || []).length ? <Muted testID="league-games-not-played">{notPlayedText(league.not_played || [])}</Muted> : null}
      {series ? <ParticipantsView league={league} missing={missing} /> : null}
    </View>
  );
}

/** Wer gespielt hat (#2204): einmal je Spiel - nur für Beteiligte und Leitung, der Server schickt es sonst nicht mit. */
function ParticipantsView({ league, missing }: { league: LeagueBlock; missing: Set<string> }) {
  const lists = league.participants || {};
  if (!league.own_registration_id && !Object.keys(lists).length) return null;
  return (
    <View style={[styles.game, styles.body]} testID="league-participants-view">
      <Muted style={styles.eyebrow}>Wer hat gespielt?</Muted>
      {(league.sides || []).map((side) => {
        const people = lists[side.registration_id] || [];
        return (
          <View key={side.registration_id} style={styles.side} testID={`league-participants-${side.registration_id}`}>
            <Body style={styles.strong}>{side.name || "Team"}</Body>
            {people.length ? <Muted>{names(people)}</Muted>
              : missing.has(side.registration_id) ? <Muted style={styles.warn}>Teilnehmerliste fehlt noch</Muted> : <Muted>–</Muted>}
          </View>
        );
      })}
    </View>
  );
}

/** Nach der Frist (#2110, L-D9): statt eines verschwundenen Formulars der Weg über die Leitung. */
export function LineupAmendClosed({ league, onAskStaff = null }: { league: LeagueBlock; onAskStaff?: (() => void) | null }) {
  if (!lineupAmendClosed(league)) return null;
  const series = isSeries(league);
  const deadline = league.amend_until ? `Nachtragen ging bis ${until(league.amend_until)}. ` : "";
  const text = series
    ? `${deadline}Das Ergebnis bleibt gültig. Der Fall liegt jetzt bei der Liga-Leitung${onAskStaff ? " – schreib ihr im Matchchat mit @leitung, wer gespielt hat." : "."}`
    // Den Matchchat schreiben Captain, Vertreter und Teamleitung - der übrige Kader bekommt keinen Verweis darauf.
    : `${deadline}${onAskStaff
      ? "Jetzt trägt sie nur noch die Turnierleitung nach – schreib ihr im Matchchat mit @leitung, wer je Map gespielt hat."
      : "Jetzt trägt sie nur noch die Turnierleitung nach – das klären Captain oder Vertreter eures Teams mit ihr."}`;
  return (
    <View style={[styles.notice, styles.noticeWarn]} accessibilityRole="alert" testID="league-lineup-closed">
      <Ionicons name="alert-circle-outline" size={18} color={roles.warn} />
      <View style={styles.flex}>
        <Body style={styles.strong}>{series ? "Eure Teilnehmerliste fehlt noch – die Frist zum Nachtragen ist vorbei." : "Eure Aufstellung fehlt noch – die Frist zum Nachtragen ist vorbei."}</Body>
        <Muted>{text}</Muted>
        {onAskStaff ? <Button label="@leitung im Matchchat" variant="secondary" compact onPress={onAskStaff} testID="league-lineup-closed-ask" /> : null}
      </View>
    </View>
  );
}

type AmendProps = { league: LeagueBlock; busy?: boolean; onSave: (payload: LineupAmendSend) => Promise<boolean>; onAskStaff?: (() => void) | null };

/** Aufstellung oder Teilnehmerliste nachtragen - je nach Season; Solo-Liga ohne (aufgestellt ist die Person selbst). */
export function LineupAmendForm(props: AmendProps) {
  if (autoLineup(props.league)) return null;
  return isSeries(props.league) ? <ParticipantsAmendForm {...props} /> : <MapLineupAmendForm {...props} />;
}

function canAmend(league: LeagueBlock): boolean {
  return Boolean(league.can_amend_lineup && league.own_registration_id && (league.games || []).length);
}

function AmendFrame({ league, children, title, missingTitle, testID = "league-lineup-amend" }: {
  league: LeagueBlock; children: React.ReactNode; title: string; missingTitle: string; testID?: string;
}) {
  const missing = (league.lineups_missing || []).includes(String(league.own_registration_id));
  return (
    <View style={[styles.notice, styles.column, missing ? styles.noticeWarn : null]} testID={testID}>
      <View style={styles.sideName}>
        {missing ? <Ionicons name="alert-circle-outline" size={18} color={roles.warn} /> : null}
        <Body style={[styles.strong, styles.flex]}>{missing ? missingTitle : title}</Body>
      </View>
      {children}
    </View>
  );
}

/** Teilnehmerliste nachtragen (#2204): Captain oder Vertreter, nur die eigene Seite, bis zur Frist. Das Ergebnis gilt schon. */
function ParticipantsAmendForm({ league, busy = false, onSave, onAskStaff = null }: AmendProps) {
  const own = String(league.own_registration_id || "");
  const [list, setList] = useState<string[]>(() => personIds(league.participants?.[own]));
  const [error, setError] = useState("");
  if (!canAmend(league)) return <LineupAmendClosed league={league} onAskStaff={onAskStaff} />;
  const save = async () => {
    const problem = participantsProblem(list, league);
    setError(problem || "");
    if (!problem) await onSave({ lineup: list });
  };
  return (
    <AmendFrame league={league} title="Teilnehmerliste ändern" missingTitle="Das Ergebnis gilt. Bitte noch eintragen, wer bei euch gespielt hat.">
      {league.amend_until ? <Muted>Möglich bis {until(league.amend_until)}, danach entscheidet die Liga-Leitung.</Muted> : null}
      <ParticipantsChips league={league} value={list} onChange={setList} testID="league-amend-participants" />
      {error ? <Muted style={styles.error} accessibilityRole="alert" testID="league-amend-error">{error}</Muted> : null}
      <Button label={busy ? "Speichert ..." : "Liste speichern"} onPress={() => { void save(); }} disabled={busy} testID="league-amend-save" />
    </AmendFrame>
  );
}

/** Aufstellung nachtragen oder ändern - je Map die eigene Seite, bis zur Frist. Spätere Maps ziehen mit (wie beim Melden). */
function MapLineupAmendForm({ league, busy = false, onSave, onAskStaff = null }: AmendProps) {
  const own = String(league.own_registration_id || "");
  const games = league.games || [];
  const [lineups, setLineups] = useState<Record<number, string[]>>(() => Object.fromEntries(
    games.map((game) => [game.position, personIds(game.lineups?.[own])])));
  const [error, setError] = useState("");
  if (!canAmend(league)) return <LineupAmendClosed league={league} onAskStaff={onAskStaff} />;
  const save = async () => {
    const rows = games.map((game) => ({ position: game.position, lineup: lineups[game.position] || [] }));
    const forCheck: FormGame[] = rows.map((row) => ({ ...row, mode: "", map_id: "", winner: "", scores: {} }));
    const problem = gamesProblem(forCheck, league, { needMaps: false });
    setError(problem || "");
    if (!problem) await onSave({ games: rows });
  };
  return (
    <AmendFrame league={league} title="Aufstellung ändern" missingTitle="Eure Aufstellung fehlt noch – bitte je Map nachtragen.">
      {league.amend_until ? <Muted>Möglich bis {until(league.amend_until)}, danach nur über die Turnierleitung.</Muted> : null}
      {games.map((game) => (
        <LineupChips key={game.position} roster={league.roster || []} value={lineups[game.position] || []} size={league.team_size || 1}
          label={`Map ${game.position} · ${game.map_name || "Map"}`} testID={`league-amend-lineup-${game.position}`}
          onChange={(lineup) => setLineups((current) => followLineups(current, game.position, lineup))} />
      ))}
      {error ? <Muted style={styles.error} accessibilityRole="alert" testID="league-amend-error">{error}</Muted> : null}
      <Button label={busy ? "Speichert ..." : "Aufstellung speichern"} onPress={() => { void save(); }} disabled={busy} testID="league-amend-save" />
    </AmendFrame>
  );
}

const styles = StyleSheet.create({
  body: { gap: 8, padding: 12 },
  column: { flexDirection: "column" },
  error: { color: colors.live, fontWeight: "800" },
  eyebrow: { fontSize: typeScale.label, fontWeight: "900", letterSpacing: 0.5, textTransform: "uppercase" },
  flex: { flex: 1, gap: 6, minWidth: 0 },
  game: { backgroundColor: colors.black, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, overflow: "hidden" },
  head: { justifyContent: "flex-end", minHeight: 80 },
  headText: { gap: 2, paddingHorizontal: 12, paddingVertical: 8 },
  image: { backgroundColor: "rgba(255,255,255,0.05)", bottom: 0, left: 0, position: "absolute", right: 0, top: 0 },
  imageDim: { opacity: 0.45 },
  mapName: { fontSize: 17, fontWeight: "900" },
  notice: { backgroundColor: "rgba(255,255,255,0.02)", borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, flexDirection: "row", gap: 10, padding: 12 },
  noticeWarn: { backgroundColor: "rgba(255,159,67,0.06)", borderColor: "rgba(255,159,67,0.4)" },
  quiet: { color: "rgba(255,255,255,0.7)" },
  rowBetween: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  score: { fontVariant: ["tabular-nums"], fontWeight: "800" },
  side: { gap: 2 },
  sideName: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: 6, minWidth: 0 },
  stack: { gap: 10 },
  strong: { fontWeight: "900" },
  warn: { color: roles.warn },
  winner: { color: roles.honor },
});

// Ergebnis je Map mit Aufstellung (docs/LIGA.md, #1650): was das Melde-Formular der Liga rechnet. Der Server prüft
// alles noch einmal (services/league_games.py) - hier geht es darum, dass man gar nicht erst etwas Falsches eingibt.
import { formatWhen } from "@/lib/datetime";
import { mapRuleProblem, ruleFor } from "./leagueResultRules";

// Zusatzfelder einer Map (docs/LIGA.md, C.3): Stand, Wiederholung, Wertung, Seite, Nachweis.
const GAME_EXTRAS = ["status", "replay_reason", "decision", "host_registration_id", "proof_id"];

/** Teilnehmerliste einmal je Spiel (#2204): Staffeln ohne Feld bleiben bei der Aufstellung je Map. */
export function isSeries(league) {
  return league?.lineup_mode === "series";
}

/** Was an der Teilnehmerliste fehlt - der Satz für die Seite, sonst `null`. Nach oben offen. */
export function participantsProblem(ids, league) {
  // Solo-Liga (#1629, P3): Auf der Liste steht automatisch die Person - der Server trägt sie ein und prüft sie.
  if (autoLineup(league)) return null;
  const minimum = league?.lineup_min_players || 1;
  return (ids || []).length < minimum ? `Bitte mindestens ${minimum} Personen ankreuzen, die gespielt haben.` : null;
}

/** Solo-Liga (#1629, P3): Jede Seite ist eine Person - aufgestellt wird sie automatisch, das Formular zeigt keine Aufstellung. */
export function autoLineup(league) {
  return Boolean(league?.auto_lineup);
}

/** Die Kennungen einer Liste aus Personen - für den Startstand eines Formulars. */
export function personIds(people) {
  return (people || []).map((person) => (typeof person === "string" ? person : person.id)).filter(Boolean);
}

/**
 * Der Standardtermin der Spielwoche als Satz (#2096): „So 15. November · 20:00“ in Wiener Zeit (#1307) - oder leer ohne Wert.
 */
export function defaultTimeText(value) {
  return value ? formatWhen(value) : "";
}

/**
 * Die Seiten in der Reihenfolge der Plätze des Spiels (Heim links, wie Überschrift und Spielplan, #2096). Der Server
 * liefert sie schon so - das hier hält Sieger-Knöpfe, Punkte und Aufstellungen auch bei einem älteren Stand richtig.
 */
export function sidesInSlotOrder(league, match) {
  if (!league?.sides?.length) return league;
  const slots = (match?.slots || []).map((slot) => slot?.registration_id).filter(Boolean);
  if (!slots.length) return league;
  const rank = (side) => {
    const at = slots.indexOf(side.registration_id);
    return at < 0 ? slots.length : at;
  };
  const sides = [...league.sides].sort((a, b) => rank(a) - rank(b));
  return sides.every((side, index) => side === league.sides[index]) ? league : { ...league, sides };
}

/**
 * Nachtragsfrist vorbei, die eigene Aufstellung fehlt noch (#2110, L-D9): dann trägt nur noch die Turnierleitung nach.
 * Für Gäste und Spiele ohne Maps immer false; solange die Frist läuft, ebenfalls.
 */
export function lineupAmendClosed(league, now = Date.now()) {
  const own = league?.own_registration_id;
  if (!own || !(league.games || []).length || !(league.lineups_missing || []).includes(own)) return false;
  if (league.can_amend_lineup) return false;
  const until = Date.parse(league.amend_until || "");
  return Number.isFinite(until) && until < now;
}

/** Die Modi des Pools (ohne „Alle Maps“ eines Spiels ohne Modi). */
export function poolModes(pool) {
  return (pool?.modes || []).filter((group) => group.mode);
}

/** Der Modus einer Position: fest aus der Reihenfolge der Season, sonst der einzige Modus des Pools, sonst frei. */
export function modeFor(position, league) {
  const order = league?.mode_order || [];
  if (order.length) return order[(position - 1) % order.length];
  const modes = poolModes(league?.pool);
  return modes.length === 1 ? modes[0].mode : "";
}

/** Die Maps, die der Pool für diesen Modus freigibt. */
export function mapsFor(pool, mode) {
  const groups = pool?.modes || [];
  const group = groups.find((row) => (row.mode || "") === (mode || "")) || (groups.length === 1 && !groups[0].mode ? groups[0] : null);
  return group?.maps || [];
}

export function modeLabel(pool, mode) {
  return (pool?.modes || []).find((row) => row.mode === mode)?.label || mode || "";
}

/** Das Symbol des Modus aus dem Pool (#2266) - leer ohne Symbol. */
export function modeIcon(pool, mode) {
  return (pool?.modes || []).find((row) => row.mode === mode)?.icon_url || "";
}

/** Die Map, die das Veto für diese Position festgelegt hat (#1618, D.3) - sonst `null`. */
export function plannedFor(position, league) {
  return (league?.planned_games || []).find((row) => Number(row.position) === Number(position)) || null;
}

export function emptyGame(position, league) {
  const plan = plannedFor(position, league);
  if (plan) return { position, mode: plan.mode || "", map_id: plan.map_id, winner: "", scores: {}, lineup: [], planned: true };
  return { position, mode: modeFor(position, league), map_id: "", winner: "", scores: {}, lineup: [] };
}

/** Gewonnene Maps je Seite. */
export function tally(games, sides) {
  const wins = Object.fromEntries((sides || []).map((side) => [side.registration_id, 0]));
  for (const game of games || []) {
    if (game.winner && game.winner in wins) wins[game.winner] += 1;
  }
  return wins;
}

/** Wer die Serie gewonnen hat - oder `null`, solange es noch offen ist. */
export function seriesWinner(games, league) {
  const wins = tally(games, league?.sides);
  return Object.keys(wins).find((side) => wins[side] >= (league?.needed || 1)) || null;
}

/** Trägt die Map schon etwas (Map, Sieger, Punkte)? */
function hasEntries(game) {
  return Boolean(game?.map_id || game?.winner || Object.values(game?.scores || {}).some((value) => String(value ?? "").trim()));
}

/** Das Gedächtnis des Formulars: je Position die zuletzt bearbeitete Map, auch wenn sie gerade ausgeblendet ist. */
export function rememberGames(memory, games) {
  const out = { ...(memory || {}) };
  for (const game of games || []) out[game.position] = game;
  return out;
}

/**
 * Nach einer Änderung: nur so viele Maps, wie gespielt wurden. Ist die Serie entschieden, fallen Maps danach weg;
 * hat die letzte Map einen Sieger und ist noch nichts entschieden, kommt die nächste dazu. `memory` (Position → Map):
 * Eine weggefallene Map kommt mit ihren Angaben zurück, sobald die Serie wieder offen ist - beim Tippen von Punkten
 * kann ein Zwischenstand („1“ statt „160“) die Serie kurz entscheiden, ohne dass Map 3 verloren geht (#2334).
 */
export function settleGames(games, league, memory = {}) {
  const out = [];
  for (const game of games) {
    out.push(game);
    if (seriesWinner(out, league)) return out;
  }
  const bestOf = league?.best_of || 1;
  while (out.length < bestOf) {
    const last = out[out.length - 1];
    if (last && !last.winner) break;
    const kept = memory?.[out.length + 1];
    if (hasEntries(kept)) {
      out.push(kept);
      if (seriesWinner(out, league)) break;
      continue;
    }
    out.push({ ...emptyGame(out.length + 1, league), lineup: [...(last?.lineup || [])] });
    break;
  }
  return out;
}

export function startGames(league) {
  return settleGames([], league);
}

function scoreValue(value) {
  const text = String(value ?? "").trim().replace(",", ".");
  if (!text) return null;
  const number = Number(text);
  return Number.isFinite(number) && number >= 0 ? number : undefined;
}

/** Beide Punkte einer Map als Zahl - sonst `null` (fehlt eine Seite oder ist keine Zahl). */
function bothScores(game, league) {
  const sides = (league?.sides || []).map((side) => side.registration_id);
  if (sides.length !== 2) return null;
  const values = sides.map((id) => scoreValue(game?.scores?.[id]));
  return values.every((value) => typeof value === "number") ? { sides, values } : null;
}

/**
 * Sieger einer Map aus den Punkten: Wer mehr hat, hat gewonnen - in allen Ergebnisregeln (Punkte, Runden, höherer
 * Endstand) gewinnt der höhere Stand. `null`, solange eine Seite fehlt oder beide gleich viel haben.
 */
export function scoreWinner(game, league) {
  const both = bothScores(game, league);
  if (!both || both.values[0] === both.values[1]) return null;
  return both.values[0] > both.values[1] ? both.sides[0] : both.sides[1];
}

/** Gleich viele Punkte auf beiden Seiten - dann muss jemand den Sieger antippen. */
export function scoresTied(game, league) {
  const both = bothScores(game, league);
  return Boolean(both) && both.values[0] === both.values[1];
}

/**
 * Neue Punkte einer Map: Stehen beide da und sind verschieden, setzt das den Sieger. Bei Gleichstand ist er offen; fehlt
 * eine Seite, bleibt ein angetippter Sieger stehen - nur einer, der aus den alten Punkten kam, fällt weg.
 */
export function withScores(game, scores, league) {
  const next = { ...game, scores };
  const auto = scoreWinner(next, league);
  if (auto) return { ...next, winner: auto };
  if (scoresTied(next, league)) return { ...next, winner: "" };
  const before = scoreWinner(game, league);
  return { ...next, winner: before && game.winner === before ? "" : game.winner };
}

/**
 * Darf diese Map an dieser Position noch gewählt werden (Season-Vorgabe „Map-Wiederholung in einer Serie“, #2096)?
 * Gibt die frühere Map zurück, mit der sie sich beißt - sonst `null`. „other_mode“ (Vorgabe): dieselbe Map nur in
 * einem anderen Modus; „never“: jede Map einmal; „always“: frei.
 */
export function repeatedMap(games, position, mode, mapId, league) {
  const rule = league?.map_repeat || "other_mode";
  if (rule === "always" || !mapId) return null;
  return (games || []).find((game) => game.position < position && game.map_id === mapId
    && (rule === "never" || (game.mode || "") === (mode || ""))) || null;
}

/** Was noch fehlt - der erste Satz für die Seite, sonst `null`. `withLineup`: die eigene Aufstellung ist Pflicht. */
export function gamesProblem(games, league, { withLineup = true, needMaps = true, skipRules = false } = {}) {
  for (const game of games) {
    const label = `Map ${game.position}`;
    if (needMaps) {
      if (poolModes(league?.pool).length && !game.mode) return `${label}: bitte den Modus wählen.`;
      if (!game.map_id) return `${label}: bitte die Map wählen.`;
      const earlier = repeatedMap(games, game.position, game.mode, game.map_id, league);
      if (earlier) {
        return league?.map_repeat === "never"
          ? `${label}: diese Map lief schon als Map ${earlier.position} – jede Map nur einmal je Serie.`
          : `${label}: diese Map lief schon als Map ${earlier.position} im selben Modus – bitte eine andere wählen.`;
      }
      for (const value of Object.values(game.scores || {})) {
        if (scoreValue(value) === undefined) return `${label}: Punkte bitte als Zahl ab 0.`;
      }
      if (!game.winner) {
        if (scoresTied(game, league)) {
          const rule = ruleFor(league, game.mode);
          if (rule && !rule.draw_allowed && !skipRules) return mapRuleProblem({ ...game, winner: league.sides[0].registration_id }, league);
          return `${label}: Gleichstand – bitte antippen, wer die Map gewonnen hat.`;
        }
        return league?.scores_required && !skipRules
          ? `${label}: bitte die Punkte beider Seiten eintragen – daraus ergibt sich der Sieger.`
          : `${label}: bitte antippen, wer die Map gewonnen hat.`;
      }
      // Ergebnisregel und Punktepflicht (C.3, #1617) - übergehen darf nur der Superadmin mit Grund.
      const ruleProblem = skipRules ? null : mapRuleProblem(game, league);
      if (ruleProblem) return ruleProblem;
    }
    if (withLineup && !autoLineup(league) && (game.lineup || []).length !== league.team_size) {
      return `${label}: bitte genau ${league.team_size} Spieler aufstellen.`;
    }
  }
  if (needMaps && !seriesWinner(games, league)) {
    return `Best of ${league.best_of}: eine Seite braucht ${league.needed} gewonnene ${league.needed === 1 ? "Map" : "Maps"}.`;
  }
  return null;
}

/** „Loewen · Rudel A gewinnt 2:1“ - der Satz vor dem Absenden. */
export function seriesSentence(games, league) {
  const winner = seriesWinner(games, league);
  if (!winner) return "";
  const wins = tally(games, league.sides);
  const loser = Object.keys(wins).find((side) => side !== winner);
  const name = league.sides.find((side) => side.registration_id === winner)?.name || "Sieger";
  return `${name} gewinnt ${wins[winner]}:${wins[loser] ?? 0}`;
}

/** Was an den Server geht: Ergebnis (Plätze, gewonnene Maps) und je Map Modus, Map, Sieger, Punkte, eigene Aufstellung. */
export function reportPayload(games, league, lineup = null) {
  const wins = tally(games, league.sides);
  const ordered = Object.keys(wins).sort((a, b) => wins[b] - wins[a]);
  const series = isSeries(league);
  return {
    results: ordered.map((side, index) => ({ registration_id: side, rank: index + 1, score: wins[side] })),
    ...(series ? { lineup: lineup || [] } : {}),
    games: games.map((game) => {
      const scores = Object.fromEntries(Object.entries(game.scores || {})
        .map(([side, value]) => [side, scoreValue(value)])
        .filter(([, value]) => value !== null && value !== undefined));
      return {
        position: game.position,
        mode: game.mode || null,
        map_id: game.map_id,
        winner_registration_id: game.winner,
        ...(Object.keys(scores).length ? { scores } : {}),
        ...(series ? {} : { lineup: game.lineup }),
        // Zusatzfelder einer Map (C.3, #1617) - nur, wenn die Map sie schon trägt (Korrektur der Leitung).
        ...Object.fromEntries(GAME_EXTRAS.filter((key) => game[key]).map((key) => [key, game[key]])),
      };
    }),
  };
}

/** Bestätigen: die Maps der Gegenseite übernehmen, je Map die eigene Aufstellung dazu. */
export function confirmPayload(proposalGames, lineups, league) {
  const games = (proposalGames || []).map((game) => ({
    position: game.position,
    mode: game.mode || "",
    map_id: game.map_id,
    winner: game.winner_registration_id,
    scores: {},
    lineup: isSeries(league) ? [] : lineups[game.position] || [],
  }));
  return reportPayload(games, league, isSeries(league) ? lineups : null);
}

/** Ein Spieler-Chip antippen: rein oder raus - nie mehr als die Teamgröße; ohne `size` nach oben offen (#2204). */
export function toggleLineup(lineup, userId, size) {
  if (lineup.includes(userId)) return lineup.filter((id) => id !== userId);
  if (size != null && lineup.length >= size) return lineup;
  return [...lineup, userId];
}

function sameList(first = [], second = []) {
  return first.length === second.length && first.every((item, index) => item === second[index]);
}

/**
 * Eine Aufstellung ändern: spätere Maps, die bisher dieselbe Aufstellung hatten (oder noch keine), ziehen mit - wer
 * Map 1 aufstellt, muss Map 2 und 3 nur ändern, wenn sich dort etwas ändert. `lineups`: Position → Kennungen.
 */
export function followLineups(lineups, position, lineup) {
  const before = lineups[position] || [];
  const next = { ...lineups, [position]: lineup };
  for (const [key, value] of Object.entries(lineups)) {
    if (Number(key) > position && sameList(value || [], before)) next[key] = lineup;
  }
  return next;
}

/** Dasselbe für die Maps des Melde-Formulars. */
export function changeGame(games, position, game) {
  const lineups = followLineups(Object.fromEntries(games.map((row) => [row.position, row.lineup || []])), position, game.lineup || []);
  return games.map((row) => (row.position === position ? game : { ...row, lineup: lineups[row.position] }));
}
// ---------------------------------------------------------------- Turnierleitung (Ergebnis-Fenster)

function lineupIds(people) {
  return (people || []).map((person) => (typeof person === "string" ? person : person.id)).filter(Boolean);
}

/** Startstand des Ergebnis-Fensters: die geltenden Maps, sonst die Meldung einer Seite, sonst leer. */
export function staffStart(league) {
  const source = (league?.games?.length ? league.games : league?.proposal_games) || [];
  if (!source.length) return settleStaffGames([], league);
  return source.map((game) => ({
    position: game.position,
    mode: game.mode || "",
    map_id: game.map_id,
    winner: game.winner_registration_id,
    scores: Object.fromEntries(Object.entries(game.scores || {}).map(([side, value]) => [side, String(value)])),
    lineup: [],
    lineups: Object.fromEntries(Object.entries(game.lineups || {}).map(([side, people]) => [side, lineupIds(people)])),
    ...Object.fromEntries(GAME_EXTRAS.filter((key) => game[key]).map((key) => [key, game[key]])),
  }));
}

/** Wie `settleGames` - eine neue Map übernimmt die Aufstellungen beider Seiten aus der Map davor. */
export function settleStaffGames(games, league, memory = {}) {
  const settled = settleGames(games, league, memory);
  return settled.map((game, index) => (game.lineups ? game : { ...game, lineups: { ...(settled[index - 1]?.lineups || {}) } }));
}

/** Die Teilnehmerlisten beider Seiten als Startstand des Ergebnis-Fensters (#2204). */
export function staffListsStart(league) {
  return Object.fromEntries(Object.entries(league?.participants || {}).map(([side, people]) => [side, personIds(people)]));
}

/** Was fehlt: wie beim Melden, Aufstellungen je Seite aber freiwillig - wenn, dann vollständig. */
export function staffProblem(games, league, lists = {}, { skipRules = false } = {}) {
  const problem = gamesProblem(games, league, { withLineup: false, skipRules });
  if (problem) return problem;
  if (isSeries(league)) {
    const minimum = league.lineup_min_players || 1;
    for (const side of league.sides) {
      const count = (lists[side.registration_id] || []).length;
      if (count && count < minimum) return `Teilnehmerliste ${side.name}: mindestens ${minimum} Personen oder keine.`;
    }
    return null;
  }
  for (const game of games) {
    for (const side of league.sides) {
      const count = (game.lineups?.[side.registration_id] || []).length;
      if (count && count !== league.team_size) {
        return `Map ${game.position}: Aufstellung ${side.name} – genau ${league.team_size} Spieler oder keine.`;
      }
    }
  }
  return null;
}

/** Ergebnis und Maps für POST /matches/{id}/result - mit den vollständigen Aufstellungen beider Seiten. */
export function staffPayload(games, league, lists = {}) {
  const payload = reportPayload(games, league);
  if (isSeries(league)) {
    const lineups = Object.fromEntries(Object.entries(lists).filter(([, ids]) => (ids || []).length));
    return { results: payload.results, games: payload.games, ...(Object.keys(lineups).length ? { lineups } : {}) };
  }
  return {
    results: payload.results,
    games: payload.games.map(({ lineup: _ignored, ...game }, index) => {
      const lineups = Object.fromEntries(Object.entries(games[index].lineups || {})
        .filter(([, ids]) => (ids || []).length === league.team_size));
      return Object.keys(lineups).length ? { ...game, lineups } : game;
    }),
  };
}
/** Wie `changeGame` für die Turnierleitung: je Seite ziehen spätere Maps mit gleicher (oder leerer) Aufstellung mit. */
export function changeStaffGame(games, position, game) {
  let rows = games.map((row) => (row.position === position ? { ...game, lineups: row.lineups || {} } : row));
  for (const [side, lineup] of Object.entries(game.lineups || {})) {
    const followed = followLineups(Object.fromEntries(rows.map((row) => [row.position, row.lineups?.[side] || []])), position, lineup);
    rows = rows.map((row) => ({ ...row, lineups: { ...(row.lineups || {}), [side]: followed[row.position] } }));
  }
  return rows.map((row) => (row.position === position ? { ...game, lineups: { ...row.lineups } } : row));
}
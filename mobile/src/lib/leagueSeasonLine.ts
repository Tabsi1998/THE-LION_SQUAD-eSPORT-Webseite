// Saisonverlauf als Linie in der App (#2590; Web: frontend/src/lib/leagueBadge.js `ladderValue`, `seasonLine`, `lineRuns`, #1630):
// dieselbe Rechnung, abgeschrieben - lib/leagueSeasonLine.test.ts prüft dieselben Fälle wie der Web-Test. Liga N als Stufe, der Platz
// darin als Anteil: 0 ist Liga 1 Platz 1, 1 ist Liga 2 Platz 1 - so steigt die Linie bei einem Aufstieg, auch wenn der Platz in der
// höheren Liga N schlechter ist. Ein Rückzug steht als Punkt ohne Platz auf der Achse.

export type SeasonLineRow = {
  season_id?: string | null;
  season_name?: string | null;
  closed_at?: string | null;
  rank?: number | null;
  of?: number | null;
  badge?: { level?: number | null } | null;
  display_name?: string | null;
  squad_id?: string | null;
  champion?: boolean | null;
  zone?: string | null;
  exit?: string | null;
};

export type SeasonPoint = {
  index: number;
  value: number | null;
  rank: number | null;
  of: number | null;
  level: number;
  champion: boolean;
  zone: string | null;
  season: string;
  team: string;
  exit: string | null;
};
export type SeasonSeries = { name: string; squadId: string | null; points: SeasonPoint[] };
export type SeasonLine = { seasons: Array<{ key: string; name: string }>; levels: number[]; series: SeasonSeries[]; hidden: number };

const EXIT_TEXTS: Record<string, string> = { withdrawn: "ausgetreten", disqualified: "disqualifiziert" };

/** Was am grauen Punkt eines Rückzugs steht - wie `exitText` im Web (lib/leagueTable). */
export function exitLabel(kind?: string | null): string {
  return EXIT_TEXTS[String(kind)] || "ausgetreten";
}

/** Wo eine Season auf der Leiter steht - Ausgeschiedene und Einträge ohne Liga N oder Platz: `null`. */
export function ladderValue(row?: SeasonLineRow | null): number | null {
  const level = Number(row?.badge?.level);
  const rank = Number(row?.rank);
  if (row?.exit || !Number.isInteger(level) || level < 1 || !rank) return null;
  const of = Math.max(Number(row?.of) || rank, rank);
  return level - 1 + (rank - 1) / of;
}

const seasonKey = (row: SeasonLineRow) => row.season_id || row.season_name || "";
const isExit = (row: SeasonLineRow) => Boolean(row?.exit);
function levelOf(row: SeasonLineRow): number | null {
  const level = Number(row?.badge?.level);
  return Number.isInteger(level) && level >= 1 ? level : null;
}

/** Ein Season-Name, nie gekürzt: mit Leerzeichen und mehr als 8 Zeichen in zwei Zeilen, geteilt am Leerzeichen nahe der Mitte. */
export function seasonLabelLines(name?: string | null): string[] {
  const text = String(name || "").split(" ").filter(Boolean).join(" ");
  if (text.length <= 8 || !text.includes(" ")) return [text];
  let best = -1;
  for (let at = text.indexOf(" "); at !== -1; at = text.indexOf(" ", at + 1)) {
    if (best === -1 || Math.abs(at - text.length / 2) < Math.abs(best - text.length / 2)) best = at;
  }
  return [text.slice(0, best), text.slice(best + 1)];
}

type Draft = Omit<SeasonPoint, "level"> & { level: number | null };

/** Ein gewerteter Eintrag schlägt einen Rückzug derselben Season, sonst zählt der Wert auf der Leiter. */
function better(next: Draft, before?: Draft): boolean {
  if (!before) return true;
  if (before.exit !== next.exit) return !next.exit;
  return !next.exit && (next.value as number) < (before.value as number);
}

/**
 * Saisonverlauf aus der Season-Historie - Seasons nach Abschlusszeit. `byTeam`: je Co-Team eine Linie (Teamseite), sonst eine Linie für
 * die Person mit dem besten Eintrag je Season. `limit`: höchstens so viele Linien, die besten zuerst; `hidden` zählt den Rest.
 * `playing`: Co-Teams, die gerade spielen (Kennung oder Name) - sie kommen zuerst. Unter zwei Seasons oder ohne gewerteten Platz: `null`.
 */
export function seasonLine(rows: SeasonLineRow[] | null | undefined, { byTeam = false, limit = 0, playing = [] as Array<string | null | undefined> } = {}): SeasonLine | null {
  const usable = (rows || []).filter((row) => ladderValue(row) !== null || isExit(row));
  const order = new Map<string, { key: string; name: string }>();
  [...usable].sort((a, b) => String(a.closed_at || "").localeCompare(String(b.closed_at || ""))).forEach((row) => {
    if (!order.has(seasonKey(row))) order.set(seasonKey(row), { key: seasonKey(row), name: row.season_name || "Season" });
  });
  const seasons = [...order.values()];
  if (seasons.length < 2) return null;
  const index = new Map(seasons.map((season, at) => [season.key, at]));
  const groups = new Map<string, { squadId: string | null; points: Map<string, Draft> }>();
  for (const row of usable) {
    const name = byTeam ? row.display_name || "Team" : "";
    if (!groups.has(name)) groups.set(name, { squadId: null, points: new Map() });
    const group = groups.get(name)!;
    if (row.squad_id && !group.squadId) group.squadId = row.squad_id;
    const key = seasonKey(row);
    const exit = isExit(row) ? String(row.exit) : null;
    const point: Draft = {
      index: index.get(key) as number, value: exit ? null : ladderValue(row), rank: exit ? null : Number(row.rank), of: Number(row.of) || null,
      level: levelOf(row), champion: !exit && Boolean(row.champion), zone: exit ? null : row.zone || null, season: order.get(key)!.name,
      team: row.display_name || "", exit,
    };
    if (better(point, group.points.get(key))) group.points.set(key, point);
  }
  const lineOf = ([name, group]: [string, { squadId: string | null; points: Map<string, Draft> }]): SeasonSeries => {
    const sorted = [...group.points.values()].sort((a, b) => a.index - b.index);
    // Ein Rückzug ohne Liga N (alter Endstand) steht in der Liga N davor bzw. danach - ohne beide fällt er weg.
    const points = sorted.map((point, at) => {
      if (point.level) return point as SeasonPoint;
      const near = [...sorted.slice(0, at).reverse(), ...sorted.slice(at + 1)].find((other) => other.level);
      return near ? ({ ...point, level: near.level } as SeasonPoint) : null;
    }).filter((point): point is SeasonPoint => Boolean(point));
    return { name, squadId: group.squadId, points };
  };
  // Die besten zuerst: Co-Teams, die gerade spielen, dann die Liga N der letzten Season, dann der Platz darin (ein Rückzug zählt wie
  // der letzte Platz) - bei Gleichstand die jüngere Season, dann der Name.
  const now = new Set((playing || []).filter(Boolean));
  const isPlaying = (row: SeasonSeries) => (now.has(row.squadId) || now.has(row.name) ? 0 : 1);
  const latest = (row: SeasonSeries) => row.points[row.points.length - 1];
  const standing = (row: SeasonSeries) => (latest(row).exit ? latest(row).level : (latest(row).value as number));
  const series = [...groups.entries()].map(lineOf).filter((row) => row.points.length)
    .sort((a, b) => isPlaying(a) - isPlaying(b) || latest(a).level - latest(b).level || standing(a) - standing(b)
      || latest(b).index - latest(a).index || a.name.localeCompare(b.name));
  const shown = limit > 0 ? series.slice(0, limit) : series;
  const used = [...new Set(shown.flatMap((row) => row.points.map((point) => point.index)))].sort((a, b) => a - b);
  if (used.length < 2 || !shown.some((row) => row.points.some((point) => !point.exit))) return null;
  const remap = new Map(used.map((old, at) => [old, at]));
  const visible = shown.map((row) => ({ ...row, points: row.points.map((point) => ({ ...point, index: remap.get(point.index) as number })) }));
  const levels = [...new Set(visible.flatMap((row) => row.points.map((point) => point.level)))].sort((a, b) => a - b);
  return { seasons: used.map((at) => seasons[at]), levels, series: visible, hidden: series.length - shown.length };
}

/** Die Linie einer Reihe in Stücken: Ein Rückzug unterbricht sie. */
export function lineRuns<P extends { exit?: string | null }>(points: P[] | null | undefined): P[][] {
  const runs: P[][] = [];
  let run: P[] = [];
  for (const point of points || []) {
    if (point.exit) {
      if (run.length) runs.push(run);
      run = [];
    } else {
      run.push(point);
    }
  }
  if (run.length) runs.push(run);
  return runs;
}

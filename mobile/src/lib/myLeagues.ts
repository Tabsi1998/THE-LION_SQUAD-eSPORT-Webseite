import { nextMatchText, type LeagueCurrentRow, type LeagueNextMatch } from "./leagueCurrent";
import { viennaDateTime } from "./vienna";

// Meine Ligen (#1643): je laufender Staffel der eigenen Co-Teams Abzeichen, Platz und Zone, nächstes Spiel und offene Aufgaben
// (`/api/mobile/leagues`, backend/services/league_mine.py). Aufgaben bekommen nur die Verantwortlichen der Seite (`can_act`).

export type MyLeagueTaskKind = "veto" | "checkin" | "confirm" | "report" | "schedule" | "reschedule" | "lineup";
export type MyLeagueTask = { kind: MyLeagueTaskKind | string; match_id?: string | null; at?: string | null; opponent?: string | null; series?: boolean };
export type MyLeagueRow = LeagueCurrentRow & { can_act?: boolean; tasks?: MyLeagueTask[] | null };
export type MyNextMatch = LeagueNextMatch & {
  match_id?: string | null;
  registration_id?: string | null;
  squad_name?: string | null;
  badge?: LeagueCurrentRow["badge"];
};
export type MyLeaguesData = { leagues: MyLeagueRow[]; next_match: MyNextMatch | null };

export const EMPTY_MY_LEAGUES: MyLeaguesData = { leagues: [], next_match: null };

/** Ältere Server oder kaputte Antworten: immer eine Liste und ein Spiel oder null. */
export function normalizeMyLeagues(payload: unknown): MyLeaguesData {
  const data = (payload && typeof payload === "object" ? payload : {}) as Partial<MyLeaguesData>;
  const leagues = Array.isArray(data.leagues)
    ? data.leagues.filter((row): row is MyLeagueRow => Boolean(row && typeof row === "object" && row.registration_id))
      .map((row) => ({ ...row, tasks: Array.isArray(row.tasks) ? row.tasks : [] }))
    : [];
  const next = data.next_match && typeof data.next_match === "object" ? data.next_match : null;
  return { leagues, next_match: next };
}

const LABELS: Record<string, string> = {
  veto: "Map-Veto: ihr seid am Zug",
  checkin: "Ready-Check: jetzt einchecken",
  confirm: "Ergebnis bestätigen",
  report: "Ergebnis melden",
  schedule: "Terminvorschlag beantworten",
  reschedule: "Verschiebung beantworten",
};

/** Was zu tun ist - in Worten wie auf der Startseite. */
export function taskLabel(task: MyLeagueTask): string {
  if (task.kind === "lineup") return task.series ? "Teilnehmerliste nachtragen" : "Aufstellung nachtragen";
  return LABELS[String(task.kind)] || "Offene Aufgabe";
}

const when = (value?: string | null) =>
  value ? viennaDateTime(value, { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";

/** „gegen Probe B · bis Mi., 25.11., 20:00“ - bei Termin und Verschiebung der vorgeschlagene Zeitpunkt. */
export function taskDetail(task: MyLeagueTask): string {
  const at = when(task.at);
  const timed = at ? (task.kind === "schedule" || task.kind === "reschedule" ? `Vorschlag ${at}` : `bis ${at}`) : "";
  return [task.opponent ? `gegen ${task.opponent}` : "", timed].filter(Boolean).join(" · ");
}

/** Wie viele Aufgaben über alle Ligen offen sind. */
export function openTaskCount(leagues: MyLeagueRow[]): number {
  return leagues.reduce((sum, row) => sum + (row.tasks?.length || 0), 0);
}

/** Die Zeile „Mein nächstes Spiel“: Gegner und Zeit, davor das Co-Team. */
export function nextMatchLine(match?: MyNextMatch | null): string {
  if (!match) return "";
  return [match.squad_name || "", nextMatchText(match)].filter(Boolean).join(" · ");
}

/** Richtung eines Platzwechsels: -1 nach oben (besser), 1 nach unten, 0 gleich oder unbekannt. */
export function rankShift(previous?: number | null, current?: number | null): -1 | 0 | 1 {
  if (!previous || !current || previous === current) return 0;
  return current < previous ? -1 : 1;
}

import { applyParams, isSelectable, type ApplyView } from "./leagueApply";
import type { ApplicationWindow } from "./leagueTeam";

// „Offene Anmeldungen“ an der Teamseite (#2590): Die App hat keine Ligaseite. Die Seasons kommen aus `/home` (`leagues`, Server
// services/league_home.py - sichtbar wie die Ligaseite, nur mit „auf der Startseite zeigen“), ob ein Co-Team dieses Teams sich anmelden
// kann, sagt die Anmeldesicht der Season. Die Solo-Liga meldet Spieler an, nicht Teams - sie steht hier nie.

export type HomeLeagueRow = {
  id: string;
  title?: string | null;
  apply_url?: string | null;
  application?: (ApplicationWindow & { participant_kind?: string | null }) | null;
};

export type OpenSeason = { row: HomeLeagueRow; target: { league: string; season: string } };

/** Seasons mit offenem Fenster, für Teams, mit gültigem Weg zu den Schritten. */
export function openSeasons(rows?: Array<HomeLeagueRow | null | undefined> | null): OpenSeason[] {
  const out: OpenSeason[] = [];
  for (const row of rows || []) {
    if (!row?.id || row.application?.state !== "open" || row.application.participant_kind === "solo") continue;
    const target = applyParams(row.apply_url);
    if (target) out.push({ row, target });
  }
  return out;
}

/** Wie `canStartApplication`, aber nur mit den Co-Teams dieses Teams. */
export function teamCanApply(view: ApplyView | null | undefined, teamId: string, squadIds: Array<string | null | undefined>): boolean {
  if (view?.application?.state !== "open" || view?.season_problems?.length) return false;
  const own = new Set(squadIds.filter(Boolean));
  return (view?.squads || []).some((row) => (row.team_id === teamId || own.has(row.squad_id)) && isSelectable(row));
}

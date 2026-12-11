import { viennaDateTime } from "./vienna";
import type { LeagueCurrentRow } from "./leagueCurrent";

// Team-Seite (#1191): dieselben Zeilen wie im Web (frontend/src/lib/teamPage.js) - Termine, letzte Spiele und der
// Schlüssel des Einladungs-Links.

export const INVITE_PARAM = "einladung";

export type TeamUpcoming = {
  registration_id: string;
  status?: string;
  status_label?: string;
  tournament: { id?: string; slug?: string | null; title?: string; start_date?: string | null; event_name?: string | null; game_name?: string | null };
};

export type TeamRecent = {
  match_id: string;
  kind?: "duel" | "heat";
  outcome?: "win" | "loss" | "draw" | "placed" | null;
  score?: string | null;
  opponent?: string | null;
  forfeit?: boolean;
  rank?: number | null;
  field?: number | null;
  round_label?: string;
  tournament?: { id?: string; slug?: string | null; title?: string };
};

// `league` (#2590, Web: pages/public/team/TeamLeague.jsx): die Co-Teams in laufenden Seasons - ältere Server ohne das Feld.
export type TeamOverview = { upcoming: TeamUpcoming[]; recent: TeamRecent[]; header?: Record<string, unknown>; league?: LeagueCurrentRow[] };

const OUTCOME_LABELS: Record<string, string> = { win: "Sieg", loss: "Niederlage", draw: "Unentschieden" };

export function outcomeLabel(row?: TeamRecent | null): string {
  if (!row) return "";
  if (row.kind === "heat") return row.rank ? `Platz ${row.rank}` : "Gewertet";
  return OUTCOME_LABELS[String(row.outcome || "")] || "Gewertet";
}

export function recentLine(row?: TeamRecent | null): string {
  if (!row) return "";
  if (row.kind === "heat") return row.rank ? `Platz ${row.rank}${row.field ? ` von ${row.field}` : ""}` : "Durchgang gewertet";
  const against = row.opponent ? `gegen ${row.opponent}` : "";
  if (row.forfeit && !row.score) return `${row.outcome === "win" ? "Gewonnen" : "Verloren"} ${against} (kampflos)`.trim();
  return [row.score, against].filter(Boolean).join(" ");
}

export function upcomingLine(row?: TeamUpcoming | null): string {
  const t = row?.tournament || {};
  const when = t.start_date ? viennaDateTime(t.start_date, { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
  return [t.event_name, when ? when.replace(", ", " · ") : "", !t.event_name ? t.game_name : ""].filter(Boolean).join(" · ");
}

// Wappen-Kopf (#1347): Rollen in Alltagsworten unter den Gesichtern - wie im Web.
export type TeamRole = "captain" | "co_captain" | "player";
// Begriffe wie im Web (#2128 TM1/TM2, Nachzug #2173): Teamleitung, Co-Leitung, Mitglied - die Schlüssel bleiben.
export const ROLE_LABELS: Record<TeamRole, string> = { captain: "Teamleitung", co_captain: "Co-Leitung", player: "Mitglied" };

type FaceTeam = { leader_id?: string | null; co_leader_ids?: string[] | null; members?: Array<{ id: string; username?: string | null; display_name?: string | null; avatar_url?: string | null }> | null };

export function memberRole(team: FaceTeam | null | undefined, member: { id: string } | null | undefined): TeamRole {
  if (!team || !member) return "player";
  if (team.leader_id === member.id) return "captain";
  if ((team.co_leader_ids || []).includes(member.id)) return "co_captain";
  return "player";
}

export function orderedFaces(team: FaceTeam | null | undefined) {
  const order: Record<TeamRole, number> = { captain: 0, co_captain: 1, player: 2 };
  return (team?.members || [])
    .map((member, index) => ({ member, index, role: memberRole(team, member) }))
    .sort((a, b) => order[a.role] - order[b.role] || a.index - b.index)
    .map(({ member, role }) => ({ ...member, role, roleLabel: ROLE_LABELS[role] }));
}

export function initials(name?: string | null): string {
  const text = String(name || "").trim();
  if (!text) return "?";
  const words = text.split(/[\s_.-]+/).filter(Boolean);
  if (words.length > 1) return (words[0][0] + words[1][0]).toUpperCase();
  const capitals = text.match(/[A-ZÄÖÜ]/g) || [];
  if (capitals.length >= 2) return (capitals[0] + capitals[1]).toUpperCase();
  return text.slice(0, 2).toUpperCase();
}

// Länge von Teamname und Kürzel (#2128, TM11) - dieselben Grenzen wie im Server (models.py) und im Web (teamPage.js).
export const TEAM_NAME_MIN = 2;
export const TEAM_NAME_MAX = 60;
export const TEAM_TAG_MIN = 2;
export const TEAM_TAG_MAX = 8;

/**
 * Was an Name oder Kürzel nicht passt - der Satz für die Seite, sonst `null`. Wie der Server (`_team_label`): Ein älterer, unveränderter
 * Wert (`current`, getrimmt verglichen) bleibt gültig, auch außerhalb der Grenzen - geprüft wird nur, was sich ändert.
 */
export function teamFieldsProblem(name?: string | null, tag?: string | null, current?: { name?: string | null; tag?: string | null } | null): string | null {
  const outside = (value: string | null | undefined, before: string | null | undefined, low: number, high: number) => {
    const text = String(value || "").trim();
    if (current && text === String(before || "").trim()) return false;
    return text.length < low || text.length > high;
  };
  if (outside(name, current?.name, TEAM_NAME_MIN, TEAM_NAME_MAX)) return `Name: ${TEAM_NAME_MIN} bis ${TEAM_NAME_MAX} Zeichen.`;
  if (outside(tag, current?.tag, TEAM_TAG_MIN, TEAM_TAG_MAX)) return `Kürzel: ${TEAM_TAG_MIN} bis ${TEAM_TAG_MAX} Zeichen.`;
  return null;
}

// Team auflösen (#1274): derselbe Satz wie im Web - Mitglieder, Chat und kommende Turnier-Anmeldungen, dazu seit #2128
// die Frist zum Wiederherstellen (frontend/src/lib/teamPage.js).
export type DissolvePreview = {
  member_count?: number;
  chat_messages?: number;
  withdraw?: Array<{ registration_id?: string; tournament_id?: string; slug?: string | null; title: string }>;
  blocked?: Array<{ registration_id?: string; tournament_id?: string; slug?: string | null; title: string; reason?: string }>;
  can_dissolve?: boolean;
  // Wie lange sich das Team wiederherstellen lässt (#2128) - ältere Server schicken es nicht.
  restore_days?: number | null;
};

export function dissolveSentence(preview?: DissolvePreview | null): string {
  if (!preview) return "";
  const members = Number(preview.member_count || 0);
  const chat = Number(preview.chat_messages || 0);
  const parts = [
    members === 1 ? "Das Mitglied verliert das Team" : `Alle ${members} Mitglieder verlieren das Team`,
    chat ? `der Team-Chat mit ${chat === 1 ? "einer Nachricht" : `${chat} Nachrichten`} ist nicht mehr erreichbar` : "der Team-Chat ist nicht mehr erreichbar",
  ];
  const titles = (preview.withdraw || []).map((row) => `„${row.title}“`);
  if (titles.length === 1) parts.push(`die Anmeldung für ${titles[0]} wird zurückgezogen`);
  if (titles.length > 1) parts.push(`die Anmeldungen für ${titles.slice(0, -1).join(", ")} und ${titles[titles.length - 1]} werden zurückgezogen`);
  const last = parts.pop();
  const days = Number(preview.restore_days || 0);
  const undo = days ? ` ${days} Tage lang lässt sich das Team wiederherstellen (zurückgezogene Anmeldungen bleiben zurückgezogen), danach ist es endgültig weg.` : "";
  return `${parts.join(", ")} und ${last}. Fertige Turniere und Auszeichnungen bleiben.${undo}`;
}

export function sameTeamName(team: { name?: string | null } | null | undefined, typed?: string | null): boolean {
  const norm = (value?: string | null) => String(value || "").replace(/\s+/g, " ").trim().toLocaleLowerCase("de");
  return Boolean(norm(typed)) && norm(typed) === norm(team?.name);
}

import { viennaDateTime } from "./vienna";

// Aktuelle Ligen in der App (#2590, Web: frontend/src/lib/leagueBadge.js und components/tls/league/LeagueCurrent.jsx, #1630): je
// Co-Team in einer laufenden Staffel Liga N, Platz von N, Zone und nächstes Spiel. Der Server sortiert (beste Liga N oben) und
// entscheidet, was der Betrachter sieht - im Profil `league_current`, auf der Teamseite `league` der Übersicht.

// ``name``: freier Name der Liga N (#2405), sonst „Liga N“.
export type LeagueBadgeInfo = { level?: number | null; nickname?: string | null; name?: string | null; champion?: boolean };
export type LeagueNextMatch = { opponent?: string | null; scheduled_at?: string | null; matchday?: number | null; match_id?: string | null };
export type LeagueCurrentRow = {
  registration_id: string;
  squad_name?: string | null;
  display_name?: string | null;
  /** Das Co-Team - der Saisonverlauf an der Teamseite stellt Co-Teams, die gerade spielen, zuerst. */
  squad_id?: string | null;
  league?: { name?: string | null; slug?: string | null } | null;
  season?: { name?: string | null; slug?: string | null } | null;
  division_label?: string | null;
  staffel?: string | null;
  staffel_label?: string | null;
  badge?: LeagueBadgeInfo | null;
  emblem_url?: string | null;
  link?: string | null;
  internal?: boolean | null;
  status_note?: string | null;
  rank?: number | null;
  of?: number | null;
  zone?: string | null;
  zone_label?: string | null;
  next_match?: LeagueNextMatch | null;
};

const validLevel = (badge?: LeagueBadgeInfo | null) => {
  const level = Number(badge?.level);
  return Number.isInteger(level) && level >= 1 ? level : null;
};

/** „Liga 1 · Elite“ bzw. „Liga 2“ - ohne gültige Liga N leer. */
export function badgeLabel(badge?: LeagueBadgeInfo | null): string {
  const level = validLevel(badge);
  if (!level) return "";
  const nickname = String(badge?.nickname || "").trim();
  const base = String(badge?.name || "").trim() || `Liga ${level}`;
  return nickname ? `${base} · ${nickname}` : base;
}

/** „Platz 3 von 8“ - einen Platz gibt es erst mit dem ersten gewerteten Spiel; vorher der Stand (Warteliste) bzw. die Teamzahl. */
export function currentPlace(row?: Pick<LeagueCurrentRow, "rank" | "of" | "status_note"> | null): string {
  if (row?.rank) return row.of ? `Platz ${row.rank} von ${row.of}` : `Platz ${row.rank}`;
  if (row?.status_note) return row.status_note;
  return row?.of ? `Noch ohne Ergebnis · ${row.of} Teams` : "Noch ohne Ergebnis";
}

/** „gegen Probe B · Mi., 25.11., 20:00“ in Wiener Zeit - ohne Termin der Spieltag. */
export function nextMatchText(match?: LeagueNextMatch | null): string {
  if (!match) return "";
  const when = match.scheduled_at
    ? viennaDateTime(match.scheduled_at, { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })
    : match.matchday ? `Spieltag ${match.matchday}` : "";
  return [match.opponent ? `gegen ${match.opponent}` : "", when].filter(Boolean).join(" · ");
}

/** Die Zeile über dem Namen: der Text des Servers, sonst „Liga N · Beiname · Staffel X“. */
export function currentLabel(row: LeagueCurrentRow): string {
  if (row.staffel_label) return row.staffel_label;
  return [badgeLabel(row.badge) || row.division_label || "", row.staffel ? `Staffel ${row.staffel}` : ""].filter(Boolean).join(" · ");
}

import * as SecureStore from "expo-secure-store";

// Sieger-Moment (#1180) in der App - wie im Web (frontend/src/lib/placementMoment.js): wer nach dem Ende Platz 1 bis 3
// belegt hat, bekommt einmal je Gerät seine Karte. Rangliste und eigene Zeile kommen vom Server (`is_mine`, dazu die
// eigene Anmeldung der Turnierseite); gemerkt wird im Gerät.

// Der Endstand gilt erst mit „Ergebnisse veröffentlicht“ (Statusvertrag); „Beendet“ heißt nur: die Spiele sind durch.
const CONFIRMED = new Set(["results_published", "archived"]);

export type Metal = "gold" | "silver" | "bronze";
export type Placement = {
  key: string;
  rank: 1 | 2 | 3;
  metal: Metal;
  title: string;
  label: string;
  registrationId: string;
  name: string;
  team: boolean;
  tournamentId: string;
  tournamentTitle: string;
  tournamentSlug: string;
};

// Metall nur an Kante, Symbol und Ziffer (#1339) - die Farben stehen in theme (roles.honor, silver, bronze).
export const PLACEMENT_LOOKS: Record<1 | 2 | 3, { metal: Metal; title: string; label: string }> = {
  1: { metal: "gold", title: "Champion", label: "Platz 1" },
  2: { metal: "silver", title: "Zweiter Platz", label: "Platz 2" },
  3: { metal: "bronze", title: "Dritter Platz", label: "Platz 3" },
};

type Row = { registration_id?: unknown; rank?: unknown; is_mine?: unknown; display_name?: unknown; name?: unknown; team_id?: unknown; team_name?: unknown; standings?: unknown };
type TournamentLike = { id?: unknown; slug?: unknown; title?: unknown; status?: unknown; team_mode?: unknown } | null | undefined;

/**
 * Der eigene Platz 1 bis 3 eines Turniers mit veröffentlichten Ergebnissen - oder `null`. `mine`: die eigenen Anmeldungen
 * (ältere Server schicken `is_mine` nicht). Mehrere eigene Anmeldungen (zwei Teams): der beste Podestplatz zählt.
 * Gruppentabellen (`[{group, standings}]`) vergeben keinen Turnierplatz.
 */
export function placementFor(tournament: TournamentLike, standings: unknown, mine: Iterable<string> = []): Placement | null {
  if (!tournament || !CONFIRMED.has(String(tournament.status || ""))) return null;
  const own = new Set(Array.from(mine).filter(Boolean));
  const rows = (Array.isArray(standings) ? standings : []).filter((row): row is Row => Boolean(row) && typeof row === "object" && !Array.isArray((row as Row).standings) && Boolean((row as Row).registration_id));
  const best = rows
    .filter((row) => (row.is_mine === true || own.has(String(row.registration_id))) && [1, 2, 3].includes(Number(row.rank)))
    .sort((a, b) => Number(a.rank) - Number(b.rank))[0];
  if (!best) return null;
  const rank = Number(best.rank) as 1 | 2 | 3;
  const id = String(tournament.id || "");
  // Team: die Zeile nennt ein Team, oder das Turnier spielt in Teams (ältere Ranglisten ohne `team_id`).
  const team = Boolean(best.team_id) || String(tournament.team_mode || "solo") !== "solo";
  return {
    key: `${id}:${String(best.registration_id)}`,
    rank,
    ...PLACEMENT_LOOKS[rank],
    registrationId: String(best.registration_id),
    name: String(best.display_name || best.team_name || best.name || ""),
    team,
    tournamentId: id,
    tournamentTitle: String(tournament.title || ""),
    tournamentSlug: String(tournament.slug || id),
  };
}

/** Der Merker im Gerät - SecureStore nimmt nur Buchstaben, Ziffern, „.“, „-“ und „_“. */
export function placementSeenKey(placement: Pick<Placement, "key">): string {
  return `tls_placement_seen_${placement.key.replace(/[^A-Za-z0-9._-]/g, "_")}`.slice(0, 200);
}

// In dieser Sitzung schon eingereiht: ein zweites Laden, bevor der Merker geschrieben ist, reiht nicht noch einmal ein.
const queued = new Set<string>();

/** Schon gezeigt (oder in dieser Sitzung eingereiht)? Ohne lesbaren Speicher lieber nie als bei jedem Öffnen. */
export async function placementShown(placement: Placement | null | undefined): Promise<boolean> {
  if (!placement) return true;
  if (queued.has(placement.key)) return true;
  try {
    return (await SecureStore.getItemAsync(placementSeenKey(placement))) === "1";
  } catch {
    return true;
  }
}

/** Gesehen merken - gleich beim Einreihen (wie im Web): wer die App vor dem Schließen beendet, sieht ihn nicht noch einmal. */
export async function markPlacementShown(placement: Placement | null | undefined): Promise<void> {
  if (!placement) return;
  queued.add(placement.key);
  try {
    await SecureStore.setItemAsync(placementSeenKey(placement), "1");
  } catch {
    // Gesperrter Speicher: dann eben nur für diese Sitzung gemerkt.
  }
}

/** Nur für Tests: die Sitzung vergessen. */
export function resetPlacementSession(): void {
  queued.clear();
}

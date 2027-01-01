import { gameOptionLabel, isArchivedGame, type GameChoice } from "./gameLabels";

// Neue Turniere (#3298): dieselbe Regel wie frontend/src/lib/followedGames.js - nach Namen sortiert, ohne archivierte; ein schon
// gewähltes archiviertes Spiel bleibt zum Abwählen (der Server lehnt nur das neue Wählen ab).

export type FollowOption = { value: string; label: string };

export function followableGames(games: GameChoice[] | null | undefined, chosen: string[] | null | undefined): FollowOption[] {
  const picked = new Set(Array.isArray(chosen) ? chosen : []);
  return (Array.isArray(games) ? games : [])
    .filter((game) => game?.id && (!isArchivedGame(game) || picked.has(game.id)))
    .map((game) => ({ value: game.id, label: gameOptionLabel(game) }))
    .sort((a, b) => a.label.localeCompare(b.label, "de"));
}

/** Ein Spiel an- oder abwählen - die Reihenfolge der Wahl bleibt. */
export function toggleFollowed(chosen: string[] | null | undefined, id: string): string[] {
  const current = Array.isArray(chosen) ? chosen : [];
  return current.includes(id) ? current.filter((value) => value !== id) : [...current, id];
}

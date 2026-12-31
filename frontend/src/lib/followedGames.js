import { gameOptionLabel, isArchivedGame } from "@/lib/gameLabels";

/**
 * Neue Turniere (#3298): die Spiele für „Benachrichtige mich bei neuen Turnieren für …“ als Optionen für `MultiSelect` -
 * nach Namen sortiert, ohne archivierte. Ein schon gewähltes archiviertes Spiel bleibt drin (mit „– archiviert“), damit es
 * sich abwählen lässt; der Server lehnt nur das neue Wählen ab.
 */
export function followableGames(games, chosen) {
  const picked = new Set(Array.isArray(chosen) ? chosen : []);
  return (Array.isArray(games) ? games : [])
    .filter((game) => game?.id && (!isArchivedGame(game) || picked.has(game.id)))
    .map((game) => ({ value: game.id, label: gameOptionLabel(game) }))
    .sort((a, b) => a.label.localeCompare(b.label, "de"));
}

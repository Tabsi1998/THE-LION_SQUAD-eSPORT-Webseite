// TV der Live-Abstimmung am Event-Abend (#1670): aus dem Stand des Servers die Reihen für die Balken. Die Reihenfolge
// folgt den Stimmen (bei Gleichstand die Reihenfolge der Antworten), der Balken ist der Anteil an der stärksten Antwort.
// Die Seite verschiebt jede Reihe nur über `transform` an ihren Platz - so gleitet sie bei einem Führungswechsel.

// So oft lädt der TV nach, solange eine Abstimmung läuft; sonst seltener.
export const VOTE_RELOAD_MS = 3000;
export const VOTE_IDLE_MS = 15000;
// Bis zu so vielen Antworten in voller Größe; darüber eine Schriftstufe kleiner (je Reihe zwei Zeilen, nie „…“).
export const VOTE_ROWS_FULL = 6;

/** Die Reihen in Platzierung: Code, Name, Stimmen, Platz (ab 0), Anteil an der stärksten (0 … 1) und Prozent der Stimmen. */
export function voteRows(result) {
  const counts = Array.isArray(result?.counts) ? result.counts : [];
  const rows = counts
    .filter((row) => row && row.code)
    .map((row, index) => ({ code: String(row.code), label: String(row.label || row.code), count: Math.max(0, Number(row.count) || 0), order: index }));
  const ranked = [...rows].sort((a, b) => b.count - a.count || a.order - b.order);
  const most = ranked.length ? ranked[0].count : 0;
  const total = rows.reduce((sum, row) => sum + row.count, 0);
  const rank = new Map(ranked.map((row, index) => [row.code, index]));
  // In der Reihenfolge der Antworten zurück: so bleibt jede Reihe im DOM an ihrem Platz und gleitet nur über ihren Rang.
  return rows.map((row) => ({
    ...row,
    rank: rank.get(row.code),
    share: most ? row.count / most : 0,
    percent: total ? Math.round((row.count / total) * 100) : 0,
  }));
}

/** Der Gewinner am Ende - nur bei klarer Mehrheit, sonst leer. */
export function voteWinner(poll) {
  if (poll?.status !== "closed" || poll?.result?.outcome !== "winner") return "";
  return String(poll.result.winner || "");
}

/** Der Satz unter dem Titel: wie viele abgestimmt haben, oder wie es ausging. */
export function voteStatusText(poll) {
  const valid = Number(poll?.result?.valid) || 0;
  const votes = valid === 1 ? "1 Stimme" : `${valid} Stimmen`;
  if (poll?.status !== "closed") return valid ? `${votes} bisher – jetzt am Handy abstimmen` : "Jetzt am Handy abstimmen";
  if (poll?.result?.outcome === "winner") return `Gewonnen mit ${votes} insgesamt`;
  if (poll?.result?.outcome === "tie") return `Gleichstand bei ${votes}`;
  return "Keine Stimmen abgegeben";
}

/** Wie lange bis zum nächsten Laden: schnell, solange eine Abstimmung läuft. */
export function voteReloadDelay(board) {
  return board?.poll?.status === "open" ? VOTE_RELOAD_MS : VOTE_IDLE_MS;
}

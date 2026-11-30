// Tabelle mit Pfeilen (#1179) in der App - wie im Web (lib/standingsTable.js `rankMove`, lib/liveChanges.js
// `standingSignature`): der Pfeil zeigt den Weg seit dem vorigen Spieltag (`previous_rank` vom Server) und bleibt bis zum
// nächsten Ergebnis stehen; frisch geänderte Zeilen leuchten ein paar Sekunden, verschobene gleiten an ihren Platz.
// Der erste Stand zählt nie als Änderung, ein Neuladen ohne Änderung bewegt nichts.

export type RankMove = { direction: "up" | "down" | "same"; by: number };

/** Bewegung seit dem vorigen Spieltag - `null`, solange es keinen gibt (oder die Zahlen fehlen). */
export function rankMove(row: { rank?: unknown; previous_rank?: unknown } | null | undefined, rank: unknown = row?.rank): RankMove | null {
  if (row?.previous_rank === null || row?.previous_rank === undefined || row.previous_rank === "") return null;
  const before = Number(row.previous_rank);
  const now = Number(rank);
  if (!Number.isFinite(before) || !Number.isFinite(now) || before <= 0 || now <= 0) return null;
  const by = before - now;
  if (by > 0) return { direction: "up", by };
  if (by < 0) return { direction: "down", by: -by };
  return { direction: "same", by: 0 };
}

/** „2 Plätze hinauf“, „1 Platz hinunter“ - für Vorleser und als Erklärung des Pfeils. */
export function moveLabel(move: RankMove | null): string {
  if (!move || move.direction === "same") return "";
  return `${move.by} ${move.by === 1 ? "Platz" : "Plätze"} ${move.direction === "up" ? "hinauf" : "hinunter"}`;
}

/** Was an einer Zeile zählt: Platz, Siege, Niederlagen, Punkte (wie im Web) - ändert sich etwas davon, leuchtet sie. */
export function standingSignature(row: Record<string, unknown> | null | undefined): string {
  return [row?.rank, row?.won ?? row?.wins, row?.lost ?? row?.losses, row?.points ?? row?.furthest_round].map((value) => String(value ?? "")).join("|");
}

/** So lange leuchtet eine geänderte Zeile nach (wie `useChangedKeys` im Web). */
export const CHANGED_HOLD_MS = 6000;

type TableLike = { key: string; rows: Array<{ id: string; sig: string }> };

/** Schlüssel einer Zeile über alle Tabellen: Gruppe und Anmeldung. */
export function rowKey(tableKey: string, rowId: string): string {
  return `${tableKey}:${rowId}`;
}

/**
 * Was sich zwischen zwei Ständen geändert hat: `changed` - Zeilen mit neuer Unterschrift (nur solche, die es vorher schon
 * gab); `shifts` - um wie viele Zeilen eine Zeile gewandert ist (positiv: sie kam von weiter unten). Ohne vorigen Stand:
 * nichts.
 */
export function tableChanges(before: TableLike[] | null | undefined, after: TableLike[] | null | undefined): { changed: Set<string>; shifts: Map<string, number> } {
  const changed = new Set<string>();
  const shifts = new Map<string, number>();
  if (!before || !after) return { changed, shifts };
  const old = new Map<string, { sig: string; index: number }>();
  for (const table of before) table.rows.forEach((row, index) => old.set(rowKey(table.key, row.id), { sig: row.sig, index }));
  for (const table of after) {
    table.rows.forEach((row, index) => {
      const key = rowKey(table.key, row.id);
      const prev = old.get(key);
      if (!prev) return;
      if (prev.sig !== row.sig) changed.add(key);
      if (prev.index !== index) shifts.set(key, prev.index - index);
    });
  }
  return { changed, shifts };
}

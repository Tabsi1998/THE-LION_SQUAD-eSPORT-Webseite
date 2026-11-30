import { moveLabel, rankMove, standingSignature, tableChanges } from "./standingsMotion";
import { standingsTables } from "./tournamentView";

// Tabelle mit Pfeilen (#1179): Pfeile aus `previous_rank` wie im Web (rankMove), Vergleich alt/neu für das Aufleuchten
// und Gleiten - der erste Stand und ein Neuladen ohne Änderung bewegen nichts.

test("Pfeile: hinauf, hinunter, gleich - ohne vorigen Spieltag keiner", () => {
  expect(rankMove({ rank: 1, previous_rank: 3 })).toEqual({ direction: "up", by: 2 });
  expect(rankMove({ rank: 4, previous_rank: 3 })).toEqual({ direction: "down", by: 1 });
  expect(rankMove({ rank: 2, previous_rank: 2 })).toEqual({ direction: "same", by: 0 });
  expect(rankMove({ rank: 2 })).toBeNull();
  expect(rankMove({ rank: 2, previous_rank: null })).toBeNull();
  expect(rankMove({ rank: 2, previous_rank: "x" })).toBeNull();
  expect(rankMove(null)).toBeNull();
  // Gleichstand: beide auf Platz 2, einer kam von 4.
  expect(rankMove({ rank: 2, previous_rank: 4 })).toEqual({ direction: "up", by: 2 });
  expect(moveLabel({ direction: "up", by: 2 })).toBe("2 Plätze hinauf");
  expect(moveLabel({ direction: "down", by: 1 })).toBe("1 Platz hinunter");
  expect(moveLabel({ direction: "same", by: 0 })).toBe("");
  expect(moveLabel(null)).toBe("");
});

const ROWS = [
  { registration_id: "a", display_name: "Alpha", rank: 1, previous_rank: 2, played: 3, won: 2, lost: 1, points: 6 },
  { registration_id: "b", display_name: "Bravo", rank: 2, previous_rank: 1, played: 3, won: 2, lost: 1, points: 6 },
  { registration_id: "c", display_name: "Charlie", rank: 3, played: 2, won: 0, lost: 2, points: 0 },
];

test("die Tabelle trägt Pfeil und Unterschrift je Zeile", () => {
  const [table] = standingsTables(ROWS, "round_robin", "a");
  expect(table.rows.map((row) => [row.id, row.move])).toEqual([["a", { direction: "up", by: 1 }], ["b", { direction: "down", by: 1 }], ["c", null]]);
  expect(table.rows[0].sig).toBe(standingSignature(ROWS[0]));
});

test("Vergleich alt/neu: nur echte Änderungen leuchten, Verschobene wandern - erster Stand und Neuladen ohne Änderung: nichts", () => {
  const before = standingsTables(ROWS, "round_robin", null);
  expect(tableChanges(null, before)).toEqual({ changed: new Set(), shifts: new Map() });
  // Neu geladen, nichts anders (neue Objekte): nichts.
  const same = standingsTables(ROWS.map((row) => ({ ...row })), "round_robin", null);
  expect(tableChanges(before, same)).toEqual({ changed: new Set(), shifts: new Map() });
  // Charlie gewinnt und zieht an Bravo vorbei.
  const after = standingsTables([
    ROWS[0],
    { ...ROWS[2], rank: 2, previous_rank: 3, played: 3, won: 1, points: 3 },
    { ...ROWS[1], rank: 3, previous_rank: 2, played: 4, lost: 2 },
  ], "round_robin", null);
  const changes = tableChanges(before, after);
  expect([...changes.changed].sort()).toEqual(["all:b", "all:c"]);
  expect(changes.shifts).toEqual(new Map([["all:c", 1], ["all:b", -1]]));
});

test("Gruppen: Schlüssel je Gruppe - eine neue Zeile ist keine Änderung", () => {
  const group = (key: string, rows: unknown[]) => ({ group: { id: key, name: `Gruppe ${key}` }, standings: rows });
  const before = standingsTables([group("A", [ROWS[0]]), group("B", [ROWS[1]])], "groups", null);
  const after = standingsTables([group("A", [{ ...ROWS[0], points: 9 }]), group("B", [ROWS[1], ROWS[2]])], "groups", null);
  const changes = tableChanges(before, after);
  expect([...changes.changed]).toEqual(["A:a"]);
  expect(changes.shifts.size).toBe(0);
});

import { VOTE_IDLE_MS, VOTE_RELOAD_MS, voteReloadDelay, voteRows, voteStatusText, voteWinner } from "./tvVote";

// TV der Live-Abstimmung (#1670): Reihen, Platz, Balken und die Sätze darunter.

const result = (counts, extra = {}) => ({ counts: counts.map(([code, count]) => ({ code, label: code.toUpperCase(), count })), valid: counts.reduce((sum, [, count]) => sum + count, 0), ...extra });

test("Platz nach Stimmen, bei Gleichstand nach der Reihenfolge der Antworten - die Reihen selbst bleiben in ihrer Reihenfolge", () => {
  const rows = voteRows(result([["a", 1], ["b", 3], ["c", 1]]));
  expect(rows.map((row) => row.code)).toEqual(["a", "b", "c"]);
  expect(rows.map((row) => row.rank)).toEqual([1, 0, 2]);
  expect(rows.map((row) => row.share)).toEqual([1 / 3, 1, 1 / 3]);
  expect(rows.map((row) => row.percent)).toEqual([20, 60, 20]);
});

test("Führungswechsel: dieselben Reihen, nur der Platz tauscht", () => {
  const before = voteRows(result([["a", 2], ["b", 1]]));
  const after = voteRows(result([["a", 2], ["b", 3]]));
  expect(before.map((row) => [row.code, row.rank])).toEqual([["a", 0], ["b", 1]]);
  expect(after.map((row) => [row.code, row.rank])).toEqual([["a", 1], ["b", 0]]);
});

test("ohne Stimmen: leere Balken, nichts Kaputtes", () => {
  expect(voteRows(result([["a", 0], ["b", 0]])).map((row) => [row.share, row.percent])).toEqual([[0, 0], [0, 0]]);
  expect(voteRows(null)).toEqual([]);
  expect(voteRows({ counts: [null, { label: "ohne Code" }] })).toEqual([]);
});

test("Gewinner nur nach dem Ende und nur bei klarer Mehrheit", () => {
  expect(voteWinner({ status: "open", result: { outcome: "winner", winner: "a" } })).toBe("");
  expect(voteWinner({ status: "closed", result: { outcome: "tie", winner: "" } })).toBe("");
  expect(voteWinner({ status: "closed", result: { outcome: "winner", winner: "a" } })).toBe("a");
});

test("Sätze und Takt", () => {
  expect(voteStatusText({ status: "open", result: { valid: 0 } })).toBe("Jetzt am Handy abstimmen");
  expect(voteStatusText({ status: "open", result: { valid: 1 } })).toBe("1 Stimme bisher – jetzt am Handy abstimmen");
  expect(voteStatusText({ status: "closed", result: { valid: 7, outcome: "winner" } })).toBe("Gewonnen mit 7 Stimmen insgesamt");
  expect(voteStatusText({ status: "closed", result: { valid: 4, outcome: "tie" } })).toBe("Gleichstand bei 4 Stimmen");
  expect(voteReloadDelay({ poll: { status: "open" } })).toBe(VOTE_RELOAD_MS);
  expect(voteReloadDelay({ poll: null })).toBe(VOTE_IDLE_MS);
});

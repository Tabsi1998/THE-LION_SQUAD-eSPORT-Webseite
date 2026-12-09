import { disputeReasonLabel } from "./disputeReasons";
import { disputeDecisionText, ownDisputes } from "./ownDisputes";

// Dieselben Fälle wie im Web (OwnDisputes.jsx, #2124 TP4).
const match = {
  disputes: [
    { at: "2026-12-01T10:00:00Z", user_id: "u1", category: "wrong_result", reason: "Falscher Stand" },
    { at: "2026-12-02T10:00:00Z", user_id: "u1", category: "technical", resolved_at: "2026-12-02T12:00:00Z", decision: "keep", decision_note: "Foto passt" },
    { at: "2026-12-03T10:00:00Z", user_id: "u2", category: "other" },
    { at: "2026-12-04T10:00:00Z" },
    { at: "2026-12-05T10:00:00Z", user_id: "u1", kind: "protest", id: "p1" },
    null,
  ],
};

test("nur die eigenen Meldungen, die neueste zuerst, ohne Liga-Verfahren", () => {
  expect(ownDisputes(match, "u1").map((row) => row.at)).toEqual(["2026-12-02T10:00:00Z", "2026-12-01T10:00:00Z"]);
  expect(ownDisputes(match, "u2")).toHaveLength(1);
  expect(ownDisputes(match, null)).toEqual([]);
  expect(ownDisputes({}, "u1")).toEqual([]);
  expect(ownDisputes(null, "u1")).toEqual([]);
});

test("höchstens drei Meldungen", () => {
  const many = { disputes: Array.from({ length: 5 }, (_, index) => ({ at: `2026-12-0${index + 1}`, user_id: "u1" })) };
  expect(ownDisputes(many, "u1")).toHaveLength(3);
});

test("die Entscheidung in einem Satz", () => {
  expect(disputeDecisionText({})).toBe("Die Turnierleitung prüft deine Meldung.");
  expect(disputeDecisionText({}, true)).toBe("Die Liga-Leitung prüft deine Meldung.");
  expect(disputeDecisionText({ resolved_at: "x", decision: "keep" })).toBe("Entschieden: Das Ergebnis bleibt.");
  expect(disputeDecisionText({ resolved_at: "x", decision: "void" })).toBe("Erledigt: Die Meldung ist hinfällig.");
  expect(disputeDecisionText({ resolved_at: "x", decision: "change" })).toBe("Entschieden: Das Ergebnis wurde korrigiert.");
  expect(disputeDecisionText({ resolved_at: "x" })).toBe("Entschieden: Das Ergebnis wurde korrigiert.");
});

test("Grund als Wort, Unbekanntes als „Sonstiges“", () => {
  expect(disputeReasonLabel("technical")).toBe("Technik");
  expect(disputeReasonLabel("neu")).toBe("Sonstiges");
  expect(disputeReasonLabel(null)).toBe("Sonstiges");
});

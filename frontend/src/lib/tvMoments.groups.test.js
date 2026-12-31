import { describe, expect, it } from "vitest";
import { groupsAdvanceText } from "./groupsAdvance";
import { momentsFromChange } from "./tvMoments";

// Gruppenphase → K.-o.-Phase am TV (#1778): Füllt der Server die Plätze „Sieger Gruppe A“ im Baum, ist das keine
// Auslosung, sondern der Moment „Gruppe A beendet – diese ziehen ein“; sind alle Gruppenplätze besetzt,
// „Gruppenphase beendet – diese ziehen ein“. Genau einmal, wie die übrigen Momente.

const seat = (slot, groupKey, rank, registrationId = null, extra = {}) => ({
  slot,
  registration_id: registrationId,
  status: registrationId ? "filled" : "pending",
  source: { type: "group", group_key: groupKey, rank, raw: `G:${groupKey}:${rank}`, ...extra },
});

/** Viertelfinale aus 4 Gruppen über Kreuz (A1–B2, D1–C2, B1–A2, C1–D2); `filled` nennt die schon fertigen Gruppen. */
function quarterfinals(filled = []) {
  const name = (key, rank) => (filled.includes(key) ? `${key}${rank}` : null);
  const pairs = [[["A", 1], ["B", 2]], [["D", 1], ["C", 2]], [["B", 1], ["A", 2]], [["C", 1], ["D", 2]]];
  return pairs.map((pair, index) => ({
    id: `qf${index + 1}`,
    stage_id: "ko",
    round: 1,
    order: index + 1,
    match_key: String.fromCharCode(65 + index),
    status: "pending",
    slots: pair.map(([key, rank], slotIndex) => seat(slotIndex + 1, key, rank, name(key, rank))),
  }));
}

describe("Einzug aus der Gruppenphase (kind groups)", () => {
  it("eine Gruppe fertig: ein Moment mit ihren Platzierten - keine Auslosung", () => {
    const { moments } = momentsFromChange(quarterfinals(), quarterfinals(["A"]));
    expect(moments).toHaveLength(1);
    const [moment] = moments;
    expect(moment).toMatchObject({ type: "draw", kind: "groups", groups: ["A"], done: false });
    expect(moment.rows.map((row) => [row.matchId, row.registrationId, row.slotIndex, row.index])).toEqual([
      ["qf1", "A1", 0, 0], ["qf3", "A2", 1, 1],
    ]);
    expect(groupsAdvanceText(moment)).toBe("Gruppe A beendet – diese ziehen ein");
  });

  it("die letzten Gruppen zugleich: „Gruppenphase beendet“", () => {
    const { moments } = momentsFromChange(quarterfinals(["A", "B"]), quarterfinals(["A", "B", "C", "D"]));
    expect(moments).toHaveLength(1);
    expect(moments[0]).toMatchObject({ kind: "groups", groups: ["C", "D"], done: true });
    expect(moments[0].rows).toHaveLength(4);
    expect(groupsAdvanceText(moments[0])).toBe("Gruppenphase beendet – diese ziehen ein");
  });

  it("mehrere Gruppen, aber noch nicht alle: sie werden genannt", () => {
    expect(groupsAdvanceText({ groups: ["A", "B"], done: false })).toBe("Gruppen A und B beendet – diese ziehen ein");
    expect(groupsAdvanceText({ groups: ["A", "B", "C"], done: false })).toBe("Gruppen A, B und C beendet – diese ziehen ein");
  });

  it("genau einmal - und nicht beim ersten Laden", () => {
    const seen = new Set();
    expect(momentsFromChange(quarterfinals(), quarterfinals(["A"]), { seen }).moments).toHaveLength(1);
    expect(momentsFromChange(quarterfinals(), quarterfinals(["A"]), { seen }).moments).toEqual([]);
    expect(momentsFromChange(null, quarterfinals(["A"])).moments).toEqual([]);
  });

  it("Setzmuster Auslosung: erst wartet der Platz aufs Los, dann lost und füllt der Server zugleich - der Einzug", () => {
    // Wie group_knockout._perform_draw: vor dem Los steht `source.draw` am leeren Platz, beim Füllen ist es weg.
    const before = quarterfinals(["A", "B", "C"]).map((match) => ({
      ...match,
      slots: match.slots.map((slot) => ({ ...slot, registration_id: null, status: "pending", source: { ...slot.source, draw: { group: "groups", label: "Gruppenphase" } } })),
    }));
    const { moments } = momentsFromChange(before, quarterfinals(["A", "B", "C", "D"]));
    expect(moments).toHaveLength(1);
    expect(moments[0]).toMatchObject({ kind: "groups", groups: ["A", "B", "C", "D"], done: true });
    expect(groupsAdvanceText(moments[0])).toBe("Gruppenphase beendet – diese ziehen ein");
  });

  it("Freilos aus einer Gruppe (zu wenige Aktive) zählt als besetzt: mit der letzten Gruppe „Gruppenphase beendet“", () => {
    const withBye = (matches) => matches.map((match) => ({
      ...match,
      slots: match.slots.map((slot) => (slot.source.group_key === "C" && slot.source.rank === 2 ? { ...slot, registration_id: null, status: "bye" } : slot)),
    }));
    const before = withBye(quarterfinals(["A", "B", "C"]));
    const { moments } = momentsFromChange(before, withBye(quarterfinals(["A", "B", "C", "D"])));
    expect(moments[0]).toMatchObject({ kind: "groups", groups: ["D"], done: true });
    expect(groupsAdvanceText(moments[0])).toBe("Gruppenphase beendet – diese ziehen ein");
  });

  it("Platz 2 erst nach dem Gleichstand gefüllt: kein zweites „Gruppe A beendet“, sondern „rückt nach“", () => {
    const partial = quarterfinals(["A"]);
    partial[2].slots[1] = seat(2, "A", 2);
    const { moments } = momentsFromChange(partial, quarterfinals(["A"]));
    expect(moments).toHaveLength(1);
    expect(moments[0]).toMatchObject({ kind: "groups", groups: [], late: ["A"], done: false });
    expect(groupsAdvanceText(moments[0])).toBe("Aus Gruppe A rückt jemand nach");
  });

  it("ein Eingezogener fällt aus, der Nächste aus der Tabelle rückt nach: kein neues „beendet“", () => {
    const before = quarterfinals(["A", "B", "C", "D"]);
    const after = quarterfinals(["A", "B", "C", "D"]);
    after[0].slots[0] = seat(1, "A", 1, "A3");
    const { moments } = momentsFromChange(before, after);
    const groups = moments.filter((moment) => moment.kind === "groups");
    expect(groups).toHaveLength(1);
    expect(groups[0]).toMatchObject({ groups: [], late: ["A"], done: false });
    expect(groupsAdvanceText(groups[0])).toBe("Aus Gruppe A rückt jemand nach");
  });
});

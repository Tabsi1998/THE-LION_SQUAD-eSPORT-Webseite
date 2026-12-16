import { describe, expect, it } from "vitest";
import { bestOfForm, bestOfPayload, formatPath, knockoutRounds, roundLabel } from "./groupKnockout";

describe("groupKnockout", () => {
  it("zählt die Runden des Baums", () => {
    expect(knockoutRounds(4, 2)).toBe(3);
    expect(knockoutRounds(3, 2)).toBe(3);
    expect(knockoutRounds(2, 1)).toBe(1);
    expect(knockoutRounds(1, 1)).toBe(0);
  });

  it("nennt die Runden von hinten", () => {
    expect([1, 2, 3].map((round) => roundLabel(round, 3))).toEqual(["Viertelfinale", "Halbfinale", "Finale"]);
    expect(roundLabel(1, 5)).toBe("Runde 1");
  });

  it("baut die Anfrage ohne leere oder fremde Runden", () => {
    const form = { group: "1", knockout: "3", rounds: { 3: "5", 2: "", 4: "7" }, bronze: "" };
    expect(bestOfPayload(form, 3)).toEqual({
      group_best_of: 1, knockout_best_of: 3, best_of_rounds: [{ round: 3, best_of: 5 }], bronze_best_of: null,
    });
  });

  it("liest die Antwort des Servers ins Formular", () => {
    expect(bestOfForm({ group_best_of: 1, knockout: { best_of: 3, best_of_rounds: [{ round: 3, best_of: 5 }], bronze_best_of: null } }))
      .toEqual({ group: "1", knockout: "3", rounds: { 3: "5" }, bronze: "" });
  });

  it("zeigt den ganzen Weg Gruppen → Baum → Finale", () => {
    const form = { group: "1", knockout: "3", rounds: { 3: "5" }, bronze: "" };
    expect(formatPath(form, 3, 1, { bronze: true }))
      .toBe("Gruppen Bo1 → Viertelfinale Bo3 → Halbfinale Bo3 → Finale Bo5 → Platz 3 Bo5");
    expect(formatPath({}, 2, 3)).toBe("Gruppen Bo3 → Halbfinale Bo3 → Finale Bo3");
  });
});

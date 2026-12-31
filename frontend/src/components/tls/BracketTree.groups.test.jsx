import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { BracketTree } from "./BracketTree";

// Gruppenphase → K.-o.-Phase im Web-Baum (#1778): Füllt der Server „Sieger Gruppe A“ im Baum, steht oben derselbe Satz
// wie am TV - „Gruppe A beendet – diese ziehen ein“, mit der letzten Gruppe „Gruppenphase beendet …“. Auch bei
// „Bewegung reduzieren“ (nur die Bewegung fällt weg), nie beim ersten Laden, und nach ein paar Sekunden wieder weg.

let reduce = false;
const realMatchMedia = window.matchMedia;
const realAnimate = window.Element.prototype.animate;

beforeEach(() => {
  reduce = false;
  window.matchMedia = (query) => ({
    matches: (query.includes("reduce") && reduce) || query.includes("min-width: 768px"),
    media: query,
    addEventListener() {},
    removeEventListener() {},
  });
  window.Element.prototype.animate = vi.fn(() => ({ finished: Promise.resolve(), cancel() {}, onfinish: null }));
});

afterEach(() => {
  window.matchMedia = realMatchMedia;
  window.Element.prototype.animate = realAnimate;
  vi.useRealTimers();
});

const NAMES = ["A1", "A2", "B1", "B2"];
const registrations = NAMES.map((id) => ({ id, display_name: `Team ${id}`, status: "checked_in" }));

/** Halbfinale aus 2 Gruppen über Kreuz (A1–B2, B1–A2) und das Finale; `filled` nennt die schon fertigen Gruppen. */
function bracket(filled = []) {
  const seat = (slot, key, rank) => {
    const id = filled.includes(key) ? `${key}${rank}` : null;
    return { slot, registration_id: id, status: id ? "filled" : "pending", source: { type: "group", group_key: key, rank, raw: `G:${key}:${rank}` } };
  };
  const semi = (index, a, b) => ({
    id: `sf${index}`, stage_id: "ko", round: 1, order: index, match_key: String.fromCharCode(64 + index), status: "pending",
    slots: [seat(1, ...a), seat(2, ...b)],
  });
  return {
    tournament: { id: "t1", slug: "t1", status: "in_progress" },
    stages: [{ id: "ko", name: "K.-o.-Phase", number: 2, stage_type: "single_elimination" }],
    registrations,
    matches_v2: [
      semi(1, ["A", 1], ["B", 2]),
      semi(2, ["B", 1], ["A", 2]),
      {
        id: "f", stage_id: "ko", round: 2, order: 1, match_key: "C", status: "pending",
        slots: [1, 2].map((slot) => ({ slot, registration_id: null, status: "pending", source: { type: "winner", match_key: slot === 1 ? "A" : "B", raw: `W:${slot === 1 ? "A" : "B"}:1` } })),
      },
    ],
  };
}

describe("Einzug aus der Gruppenphase im Web-Baum", () => {
  it("eine Gruppe fertig, dann die letzte: der Satz wie am TV", async () => {
    const { rerender } = render(<BracketTree data={bracket()} layout="tree" />);
    expect(screen.queryByTestId("bracket-groups-advance")).toBeNull();
    rerender(<BracketTree data={bracket(["A"])} layout="tree" />);
    expect(screen.getByTestId("bracket-groups-advance")).toHaveTextContent("Gruppe A beendet – diese ziehen ein");
    rerender(<BracketTree data={bracket(["A", "B"])} layout="tree" />);
    expect(screen.getByTestId("bracket-groups-advance")).toHaveTextContent("Gruppenphase beendet – diese ziehen ein");
  });

  it("rückt aus einer schon eingezogenen Gruppe jemand nach, heißt es nicht noch einmal „beendet“", async () => {
    const before = bracket(["A", "B"]);
    const after = bracket(["A", "B"]);
    after.matches_v2[0].slots[0] = { ...after.matches_v2[0].slots[0], registration_id: "A3" };
    const { rerender } = render(<BracketTree data={before} layout="tree" />);
    rerender(<BracketTree data={{ ...after, registrations: [...registrations, { id: "A3", display_name: "Team A3", status: "checked_in" }] }} layout="tree" />);
    expect(screen.getByTestId("bracket-groups-advance")).toHaveTextContent("Aus Gruppe A rückt jemand nach");
  });

  it("nicht beim ersten Laden", async () => {
    render(<BracketTree data={bracket(["A", "B"])} layout="tree" />);
    expect(screen.queryByTestId("bracket-groups-advance")).toBeNull();
  });

  it("bei „Bewegung reduzieren“ steht der Satz trotzdem - und verschwindet nach ein paar Sekunden", async () => {
    vi.useFakeTimers();
    reduce = true;
    const { rerender } = render(<BracketTree data={bracket()} layout="tree" />);
    rerender(<BracketTree data={bracket(["A"])} layout="tree" />);
    expect(screen.getByRole("status")).toHaveTextContent("Gruppe A beendet – diese ziehen ein");
    act(() => { vi.advanceTimersByTime(9000); });
    expect(screen.queryByTestId("bracket-groups-advance")).toBeNull();
  });

  it("ein Nachladen nach einer Neuverbindung zeigt nichts", async () => {
    const { rerender } = render(<BracketTree data={bracket()} layout="tree" quietUpdate />);
    rerender(<BracketTree data={bracket(["A"])} layout="tree" quietUpdate />);
    expect(screen.queryByTestId("bracket-groups-advance")).toBeNull();
  });
});

// Fabians Wunsch (#1778): die Gruppentabellen stehen mit auf der Baum-Seite - wer einzieht, hebt sich in der Tabelle
// an und gleitet von dort auf seinen Platz im Baum. Bei „Bewegung reduzieren“ steht sofort der Endstand.
function withGroups(data) {
  const group = (key) => ({
    id: `g${key}`, stage_id: "grp", section: `group_${key}`, round: 1, order: 1, match_key: `G${key}`, status: "completed", stage_type: "round_robin_groups",
    slots: [1, 2].map((rank) => ({ slot: rank, registration_id: `${key}${rank}`, status: "filled" })),
  });
  return { ...data, stages: [{ id: "grp", name: "Gruppenphase", number: 1, stage_type: "round_robin_groups" }, ...data.stages], matches_v2: [group("A"), group("B"), ...data.matches_v2] };
}

const tables = ["A", "B"].map((key) => ({
  group: { id: `group-${key}`, group_key: key, name: `Gruppe ${key}` },
  standings: [1, 2].map((rank) => ({ registration_id: `${key}${rank}`, display_name: `Team ${key}${rank}`, rank, played: 1, won: 2 - rank, drawn: 0, lost: rank - 1, points: rank === 1 ? 3 : 0, score_diff: rank === 1 ? 1 : -1 })),
}));

describe("Gruppentabellen auf der Baum-Seite", () => {
  it("zeigt je Gruppe eine Tabelle statt nur des Hinweises", async () => {
    render(<BracketTree data={withGroups(bracket())} layout="tree" groupTables={tables} />);
    expect(screen.getByTestId("bracket-group-tables")).toBeInTheDocument();
    expect(screen.queryByTestId("bracket-table-hint")).toBeNull();
    expect(document.querySelector('[data-group-table="A"] [data-standing-row="A1"]')).not.toBeNull();
    expect(document.querySelector('[data-group-table="B"] [data-standing-row="B2"]')).not.toBeNull();
  });

  it("ohne Tabellen bleibt der Hinweis mit den Wegen zu Tabelle und Spielplan", async () => {
    render(<BracketTree data={withGroups(bracket())} layout="tree" />);
    expect(screen.getByTestId("bracket-table-hint")).toBeInTheDocument();
    expect(screen.queryByTestId("bracket-group-tables")).toBeNull();
  });

  it("die Eingezogenen heben sich in der Tabelle an und gleiten aus ihrer Zeile in den Baum", async () => {
    const { rerender } = render(<BracketTree data={withGroups(bracket())} layout="tree" groupTables={tables} />);
    rerender(<BracketTree data={withGroups(bracket(["A"]))} layout="tree" groupTables={tables} />);
    expect(screen.getByTestId("bracket-groups-advance")).toHaveTextContent("Gruppe A beendet – diese ziehen ein");
    const lifted = [...document.querySelectorAll("[data-group-lift]")].map((row) => row.getAttribute("data-standing-row")).sort();
    expect(lifted).toEqual(["A1", "A2"]);
    expect(document.querySelector('[data-group-table="A"]').contains(document.querySelector('[data-standing-row="A1"][data-group-lift]'))).toBe(true);
    // Je Name ein Flug, kein Auftauchen wie bei der Auslosung.
    expect(window.Element.prototype.animate).toHaveBeenCalledTimes(2);
    expect(document.querySelector('[data-row="sf1:A1"]').getAttribute("data-motion")).toBeNull();
  });

  it("bei „Bewegung reduzieren“ hebt sich nichts und nichts fliegt - der Satz steht trotzdem", async () => {
    reduce = true;
    const { rerender } = render(<BracketTree data={withGroups(bracket())} layout="tree" groupTables={tables} />);
    rerender(<BracketTree data={withGroups(bracket(["A"]))} layout="tree" groupTables={tables} />);
    expect(screen.getByTestId("bracket-groups-advance")).toHaveTextContent("Gruppe A beendet – diese ziehen ein");
    expect(document.querySelector("[data-group-lift]")).toBeNull();
    expect(window.Element.prototype.animate).not.toHaveBeenCalled();
    expect(screen.getAllByText("Team A1").length).toBeGreaterThan(1);
  });
});

import { describe, expect, it } from "vitest";

import { isTableFormat } from "./BracketTree";

describe("isTableFormat", () => {
  it("erkennt Formate, die über Spieltage laufen", () => {
    // Liga, Gruppen und Schweizer System spielen alle gleichzeitig an einem
    // Spieltag - nebeneinander scrollende Runden wären dafür die falsche Form.
    for (const stage_type of ["league", "round_robin_groups", "swiss"]) {
      expect(isTableFormat([{ stage_type }])).toBe(true);
    }
  });

  it("erkennt K.-o.-Bäume, die von links nach rechts fließen", () => {
    for (const stage_type of ["single_elimination", "double_elimination", "custom_bracket", "simple"]) {
      expect(isTableFormat([{ stage_type }])).toBe(false);
    }
  });

  it("fällt auf den Abschnittsnamen zurück, wenn der Typ fehlt", () => {
    expect(isTableFormat([{ section: "group_A" }])).toBe(true);
    expect(isTableFormat([{ section: "LIGA" }])).toBe(true);
    expect(isTableFormat([{ section: "round_robin" }])).toBe(true);
    expect(isTableFormat([{ section: "swiss" }])).toBe(true);
    expect(isTableFormat([{ section: "WB" }])).toBe(false);
    expect(isTableFormat([{ section: "GF" }])).toBe(false);
  });

  it("zieht den Typ dem Abschnittsnamen vor", () => {
    expect(isTableFormat([{ stage_type: "single_elimination", section: "group_A" }])).toBe(false);
  });

  it("kommt mit leeren Angaben zurecht", () => {
    expect(isTableFormat([])).toBe(false);
    expect(isTableFormat()).toBe(false);
    expect(isTableFormat([{}])).toBe(false);
  });
});

// Turnierbaum (#399): Verbindungslinien je Runde, leere Setzplätze, Durchgang-Karten ohne
// „Platz“ vor dem Spiel, Runde für Runde am Handy, „Dein nächstes Spiel“ für Angemeldete.
const { render, screen, act, within } = await import("@testing-library/react");
const userEvent = (await import("@testing-library/user-event")).default;
const { BracketTree, nextMatchFor } = await import("./BracketTree");

function knockout() {
  const reg = (id, name) => ({ id, display_name: name, user: {} });
  const slot = (registration_id) => ({ slot: 1, registration_id, status: registration_id ? "filled" : "empty" });
  return {
    registrations: [reg("r1", "Koblauchgeist"), reg("r2", "DerSushi"), reg("r3", "Angos"), reg("r4", "RyuUu")],
    matches_v2: [
      { id: "m1", section: "WB", round: 1, order: 0, match_key: "WA1", status: "completed", slots: [slot("r1"), { slot: 2, registration_id: "r2", status: "filled" }], results: [{ registration_id: "r1", rank: 1, score: 2 }, { registration_id: "r2", rank: 2, score: 0 }] },
      { id: "m2", section: "WB", round: 1, order: 1, match_key: "WA2", status: "scheduled", scheduled_at: "2026-10-05T18:30:00+02:00", station_label: "Station A", slots: [slot("r3"), { slot: 2, registration_id: "r4", status: "filled" }], results: [] },
      { id: "m3", section: "WB", round: 2, order: 0, match_key: "WF", status: "pending", slots: [slot("r1"), { slot: 2, registration_id: null, status: "empty", source: { raw: "WA2" } }], results: [] },
    ],
  };
}

describe("BracketTree", () => {
  it("sagt bei leeren Plätzen späterer Runden im Klartext, wer kommt (#1113) - Setzplätze bleiben leer", () => {
    const data = knockout();
    data.matches_v2.push(
      { id: "m4", section: "WB", round: 3, order: 0, match_key: "GF", status: "pending", slots: [
        { slot: 1, registration_id: null, status: "pending", source: { type: "rank", flow: "W", match_key: "WF", rank: 1, raw: "W:WF:1" } },
        { slot: 2, registration_id: null, status: "pending", source: { type: "seed", seed: 5, raw: "5" } },
      ], results: [] },
      { id: "m5", section: "BRONZE", round: 3, order: 1, match_key: "P3", status: "pending", slots: [
        { slot: 1, registration_id: null, status: "pending", source: { type: "rank", flow: "L", match_key: "WA1", rank: 1, raw: "L:WA1:1" } },
        { slot: 2, registration_id: null, status: "bye", source: { type: "bye", raw: "bye" } },
      ], results: [] },
    );
    render(<BracketTree data={data} />);
    const final = screen.getByTestId("bracket-match-v2-m4");
    expect(final).toHaveTextContent("Sieger aus WF");
    expect(final).not.toHaveTextContent("W:WF:1");
    expect(final).toHaveTextContent("—");
    const bronze = screen.getByTestId("bracket-match-v2-m5");
    expect(bronze).toHaveTextContent("Verlierer aus WA1");
    expect(bronze).toHaveTextContent("Freilos");
  });

  it("zeigt den Baum mit leeren Setzplätzen, Sieger-Akzent und Uhrzeit", () => {
    render(<BracketTree data={knockout()} />);
    expect(screen.getByTestId("bracket-tree")).toBeInTheDocument();
    expect(screen.getByTestId("bracket-connectors")).toBeInTheDocument();
    // Der Setzplatz aus „WA2“ bleibt leer - kein Kürzel.
    expect(screen.getByTestId("bracket-match-v2-m3")).not.toHaveTextContent("WA2");
    expect(screen.getByTestId("bracket-match-v2-m3")).toHaveTextContent("—");
    expect(screen.getByTestId("bracket-match-v2-m1")).toHaveTextContent("Koblauchgeist");
    expect(screen.getByTestId("bracket-match-v2-m2")).toHaveTextContent("Station A");
  });

  it("Spieldauer ohne eigenen Wert: aus Turnier, sonst aus dem Spiel (#1554)", () => {
    const data = knockout();
    render(<BracketTree data={{ ...data, tournament: { match_duration_minutes: 45 } }} />);
    expect(screen.getByTestId("bracket-match-v2-m2")).toHaveTextContent("45 Min.");
  });

  it("Spieldauer aus dem Modus des Spiels, wenn das Turnier keine nennt (#1554)", () => {
    const data = knockout();
    const game = { match_modes: [{ mode: "gp4", label: "Grand Prix", minutes: 12 }], setup_minutes: 3 };
    render(<BracketTree data={{ ...data, tournament: {}, duration_game: game }} />);
    expect(screen.getByTestId("bracket-match-v2-m2")).toHaveTextContent("15 Min.");
  });

  it("Sieger-Schimmer nur, wenn das Ergebnis gerade eintrifft - und nur über die Siegerzeile (#1076)", () => {
    const { unmount } = render(<BracketTree data={knockout()} />);
    expect(screen.getByTestId("bracket-match-v2-m1").querySelector("[data-sweep]")).toBeNull();
    unmount();
    render(<BracketTree data={knockout()} changedMatchIds={new Set(["m1", "m2"])} />);
    const swept = screen.getByTestId("bracket-match-v2-m1").querySelectorAll("[data-sweep='1']");
    expect(swept).toHaveLength(1);
    expect(swept[0]).toHaveTextContent("Koblauchgeist");
    expect(swept[0]).toHaveClass("tls-winner-sweep");
    // Eine geänderte Partie ohne Ergebnis hat keine Siegerzeile.
    expect(screen.getByTestId("bracket-match-v2-m2").querySelector("[data-sweep]")).toBeNull();
  });

  it("am Handy Runde für Runde mit „Runde x von y“", async () => {
    render(<BracketTree data={knockout()} layout="steps" />);
    expect(screen.getByTestId("bracket-step-label")).toHaveTextContent("Runde 1 von 2");
    expect(screen.getByTestId("bracket-match-v2-m1")).toBeInTheDocument();
    expect(screen.queryByTestId("bracket-match-v2-m3")).toBeNull();
    await act(async () => { await userEvent.click(screen.getByTestId("bracket-step-next")); });
    expect(screen.getByTestId("bracket-step-label")).toHaveTextContent("Runde 2 von 2");
    expect(screen.getByTestId("bracket-match-v2-m3")).toBeInTheDocument();
  });

  it("markiert das eigene nächste Spiel", () => {
    const data = knockout();
    expect(nextMatchFor(data.matches_v2, "r1")?.id).toBe("m3");
    expect(nextMatchFor(data.matches_v2, "r2")).toBeNull();
    render(<BracketTree data={data} mineId="r3" />);
    expect(screen.getByTestId("bracket-next-match")).toHaveTextContent("Dein nächstes Spiel");
    expect(screen.getByTestId("bracket-next-match")).toHaveTextContent("gegen RyuUu");
    expect(screen.getByTestId("bracket-match-v2-m2")).toHaveAttribute("data-mine", "true");
  });

  it("Ecken-Klammern (#1316): nur dein Match trägt Ecken und „Du“, statt zu leuchten - auf dem TV kein „du“", () => {
    const data = knockout();
    const { unmount } = render(<BracketTree data={data} mineId="r3" />);
    const own = screen.getByTestId("bracket-match-v2-m2");
    expect(own).toHaveClass("tls-you");
    expect(within(own).getByText("Du")).toHaveClass("tls-you-tag");
    for (const id of ["m1", "m3"]) expect(screen.getByTestId(`bracket-match-v2-${id}`)).not.toHaveClass("tls-you");
    expect(document.querySelectorAll(".tls-you")).toHaveLength(1);
    unmount();
    // Auf dem TV zählt `is_mine` aus der Anzeige-Antwort nicht.
    render(<BracketTree data={{ ...data, registrations: data.registrations.map((reg) => (reg.id === "r3" ? { ...reg, is_mine: true } : reg)) }} viewMode="tv" />);
    expect(document.querySelectorAll(".tls-you, [data-mine='true']")).toHaveLength(0);
    expect(screen.queryByTestId("bracket-next-match")).toBeNull();
  });

  it("vorgeplant im Vorschau-Baum: „Dein nächstes Spiel“ und Runden-Kopf sagen „voraussichtlich“ (Fabian live 14.10.)", () => {
    const data = knockout();
    data.matches_v2 = data.matches_v2.map((match) => ({ ...match, is_preview: true, status: match.status === "completed" ? "completed" : "preview" }));
    render(<BracketTree data={data} mineId="r3" />);
    expect(screen.getByTestId("bracket-next-match")).toHaveTextContent(/voraussichtlich/i);
    expect(screen.getAllByText(/voraussichtlich 18:30/i).length).toBeGreaterThan(0);
  });

  it("Durchgang: Titel mit Spielerzahl, vor dem Spiel keine Plätze, danach sortiert", () => {
    const reg = (id, name) => ({ id, display_name: name, user: {} });
    const data = {
      registrations: [reg("a", "Anna"), reg("b", "Ben"), reg("c", "Cem"), reg("d", "Dana")],
      matches_v2: [
        { id: "h1", section: "MAIN", round: 1, order: 0, match_key: "A", match_type: "ffa", status: "scheduled", settings: { qualifiers_per_match: 2 }, slots: [{ slot: 1, registration_id: "a" }, { slot: 2, registration_id: "b" }, { slot: 3, registration_id: "c" }, { slot: 4, registration_id: "d" }], results: [] },
        { id: "h2", section: "MAIN", round: 1, order: 1, match_key: "B", match_type: "ffa", status: "completed", settings: { qualifiers_per_match: 2 }, slots: [{ slot: 1, registration_id: "a" }, { slot: 2, registration_id: "b" }], results: [{ registration_id: "b", rank: 1, score: 15 }, { registration_id: "a", rank: 2, score: 12 }] },
      ],
    };
    render(<BracketTree data={data} />);
    // Zweizeilig statt abgeschnitten (#833): der Name oben, Spielerzahl und Weiterkommer darunter.
    expect(screen.getByTestId("bracket-heat-title-h1")).toHaveTextContent("Lauf A");
    expect(screen.getByTestId("bracket-heat-meta-h1")).toHaveTextContent("4 Spieler · 2 kommen weiter");
    expect(screen.getByTestId("bracket-heat-h1")).not.toHaveTextContent("Platz");
    expect(screen.getByTestId("bracket-heat-h1")).not.toHaveTextContent("#");
    const played = screen.getByTestId("bracket-heat-h2").textContent;
    expect(played.indexOf("Ben")).toBeLessThan(played.indexOf("Anna"));
    expect(screen.getByTestId("bracket-heat-h2").querySelector("[data-rank='1']")).toHaveTextContent("1");
  });

  it("Lauf mit „nicht erschienen“ (#1823): offen, die Person steht ausgefallen da, die anderen nicht", () => {
    const reg = (id, name) => ({ id, display_name: name, user: {} });
    const data = {
      registrations: [reg("a", "Anna"), reg("b", "Ben"), reg("c", "Cem"), reg("d", "Dana")],
      matches_v2: [
        { id: "h1", section: "MAIN", round: 1, order: 0, match_key: "A", match_type: "ffa", status: "scheduled", settings: { qualifiers_per_match: 2 }, slots: [{ slot: 1, registration_id: "a" }, { slot: 2, registration_id: "b" }, { slot: 3, registration_id: "c" }, { slot: 4, registration_id: "d" }], results: [], no_show_registration_ids: ["b"] },
      ],
    };
    render(<BracketTree data={data} />);
    const card = screen.getByTestId("bracket-heat-h1");
    expect(card.querySelector("[data-row='h1:b']")).toHaveAttribute("data-out", "1");
    expect(["a", "c", "d"].map((id) => card.querySelector(`[data-row='h1:${id}']`).getAttribute("data-out"))).toEqual([null, null, null]);
    expect(card).not.toHaveTextContent("#");
  });
});

// Turniere I (#833): Kürzel statt leerer Quadrate, der Weg eines Spielers, „nicht gespielt“ nach dem Ende,
// „Spiel um Platz 3“ statt „TP“, atmende Live-Partien.
const { initials, pathState, roundTitle } = await import("./BracketTree");
const { formatBracketSection, formatRoundName } = await import("@/lib/tournamentLabels");

describe("Turniere I", () => {
  it("rechnet Kürzel, Weg und Runden-Kopf", () => {
    expect(initials("Joey Jo-Jo Junior")).toBe("JJ");
    // Zusammengeschriebene Namen geben seit #1113 zwei Buchstaben - wie am TV.
    expect(initials("MrBelt")).toBe("MB");
    expect(initials("NeonFalke")).toBe("NF");
    expect(initials("c1resa")).toBe("C");
    expect(initials("  ")).toBe("");
    expect(pathState(null, ["a"])).toBe("");
    expect(pathState(new Set(["a"]), ["a", "b"])).toBe("on");
    expect(pathState(new Set(["a"]), ["b", null])).toBe("off");
    expect(formatBracketSection("TP")).toBe("Spiel um Platz 3");
    expect(formatRoundName("Platz 3 Match", 1)).toBe("Spiel um Platz 3");
    expect(roundTitle({ round_name: "Platz 3 Match" }, 1, "Spiel um Platz 3")).toBe("");
    expect(roundTitle({ round_name: "Round 2" }, 2, "Winner Bracket")).toBe("Runde 2");
  });

  it("zeigt Kürzel statt leerer Quadrate - leere Plätze bleiben gestrichelt", () => {
    render(<BracketTree data={knockout()} />);
    const node = screen.getByTestId("bracket-match-v2-m1");
    expect(node.querySelector("[data-testid='bracket-initials']")).toHaveTextContent("K");
    const open = screen.getByTestId("bracket-match-v2-m3");
    expect(open.querySelectorAll("[data-testid='bracket-initials']")).toHaveLength(1);
  });

  it("Fahren über einen Namen hebt den Weg hervor, Fokus auf einer Partie die Wege ihrer Spieler", async () => {
    const original = window.matchMedia;
    window.matchMedia = (query) => ({ matches: query === "(hover: hover)", addEventListener() {}, removeEventListener() {} });
    try {
      render(<BracketTree data={knockout()} layout="tree" />);
      await userEvent.hover(screen.getAllByText("Koblauchgeist")[0]);
      expect(screen.getByTestId("bracket-match-v2-m1")).toHaveAttribute("data-path", "on");
      expect(screen.getByTestId("bracket-match-v2-m3")).toHaveAttribute("data-path", "on");
      expect(screen.getByTestId("bracket-match-v2-m2")).toHaveAttribute("data-path", "off");
      await userEvent.unhover(screen.getAllByText("Koblauchgeist")[0]);
      expect(screen.getByTestId("bracket-match-v2-m2")).not.toHaveAttribute("data-path");

      // Fokus wie nach einem Tippen (nicht „focus-visible“): kein Vorschau-Weg - das Tippen selbst entscheidet.
      // jsdom 31 meldet „:focus-visible“ auch bei Fokus per Skript; ein Tippen wird deshalb ausdrücklich nachgestellt.
      const row = (name) => screen.getAllByText(name)[0].closest("button");
      const realMatches = window.Element.prototype.matches;
      const focusVisible = (value) => {
        window.Element.prototype.matches = function matches(selector) { return selector === ":focus-visible" ? value : realMatches.call(this, selector); };
      };
      try {
        focusVisible(false);
        act(() => row("Angos").focus());
        expect(screen.getByTestId("bracket-match-v2-m1")).not.toHaveAttribute("data-path");
        act(() => row("Angos").blur());
        // Tastatur-Fokus auf einem Namen: der Weg dieses Spielers.
        focusVisible(true);
        act(() => row("Angos").focus());
        expect(screen.getByTestId("bracket-match-v2-m2")).toHaveAttribute("data-path", "on");
        expect(screen.getByTestId("bracket-match-v2-m1")).toHaveAttribute("data-path", "off");
        act(() => row("Angos").blur());
        expect(screen.getByTestId("bracket-match-v2-m1")).not.toHaveAttribute("data-path");
      } finally {
        window.Element.prototype.matches = realMatches;
      }
    } finally {
      window.matchMedia = original;
    }
  });

  it("nach dem Ende heißt Ungespieltes „nicht gespielt“, und es gibt kein „Dein nächstes Spiel“", () => {
    render(<BracketTree data={{ ...knockout(), tournament: { status: "archived" } }} mineId="r3" />);
    expect(screen.getAllByTestId("bracket-not-played")).toHaveLength(2);
    expect(screen.queryByTestId("bracket-next-match")).toBeNull();
  });

  it("eine laufende Partie atmet - nach dem Ende nicht mehr", () => {
    const data = knockout();
    data.matches_v2[1].status = "in_progress";
    const { unmount } = render(<BracketTree data={data} />);
    expect(screen.getByTestId("bracket-match-v2-m2").className).toContain("tls-bracket-live");
    unmount();
    render(<BracketTree data={{ ...data, tournament: { status: "completed" } }} />);
    expect(screen.getByTestId("bracket-match-v2-m2").className).not.toContain("tls-bracket-live");
  });
});

describe("Podium bei mehreren Phasen (#833)", () => {
  it("nur die letzte Phase vergibt Plätze - Vorrunden-Sieger stehen nicht auf dem Podest", async () => {
    const { buildPodiumMap, lastStageId } = await import("./BracketTree");
    const heat = (id, a, b) => ({ id, stage_id: "s0", section: "MAIN", round: 1, status: "completed", slots: [{ registration_id: a }, { registration_id: b }],
      results: [{ registration_id: a, rank: 1 }, { registration_id: b, rank: 2 }] });
    const final = { id: "f", stage_id: "s1", section: "WB", round: 1, status: "completed", slots: [{ registration_id: "c" }, { registration_id: "a" }],
      results: [{ registration_id: "c", rank: 1 }, { registration_id: "a", rank: 2 }] };
    const stages = [{ id: "s0", number: 1 }, { id: "s1", number: 2 }];
    expect(lastStageId([heat("h1", "a", "b"), final], stages)).toBe("s1");
    expect(lastStageId([final], stages)).toBeNull();
    const podium = buildPodiumMap([heat("h1", "a", "b"), heat("h2", "c", "d"), final], stages);
    expect(podium.get("c")).toBe(1);
    expect(podium.get("a")).toBe(2);
    expect(podium.has("b")).toBe(false);
    expect(podium.has("d")).toBe(false);
  });
});

describe("Turnierbaum am TV (#1115)", () => {
  it("stellt kleine Blöcke neben andere, Liga allein, und alles in eine Reihe, wenn nur so der Baum ins Bild passt", async () => {
    const { arrangeTvBlocks } = await import("./BracketTree");
    const { doubleElimination, heatDoubleElimination, singleElimination } = await import("../../../e2e/fixtures/tvBrackets.mjs");
    const blocksOf = (bracket) => {
      const bySection = new Map();
      for (const match of bracket.matches_v2) {
        const rounds = bySection.get(match.section) || {};
        (rounds[match.round] = rounds[match.round] || []).push(match);
        bySection.set(match.section, rounds);
      }
      return [...bySection.entries()].map(([name, rounds]) => ({ name, rounds }));
    };
    const names = (rows) => rows.map((row) => row.map((block) => block.name));
    // K.-o. mit Spiel um Platz 3: der kleine Block steht neben dem Winner Bracket.
    expect(names(arrangeTvBlocks(blocksOf(singleElimination(8, { bronze: true })), { columns: 4 }))).toEqual([["WB", "BRONZE"]]);
    // Doppel-K.-o.: Grand Final neben dem Winner Bracket, das Loser Bracket darunter.
    expect(names(arrangeTvBlocks(blocksOf(doubleElimination(8)), { columns: 4 }))).toEqual([["WB", "GF"], ["LB"]]);
    // Durchgänge mit Loser Bracket: übereinander zu hoch, nebeneinander passt der ganze Baum - also nebeneinander.
    const heats = blocksOf(heatDoubleElimination());
    expect(names(arrangeTvBlocks(heats, { columns: 4 }))).toEqual([["WB", "GF"], ["LB"]]);
    expect(names(arrangeTvBlocks(heats, { columns: 4, viewport: { w: 173, h: 66 }, minZoom: 0.769, textSize: "normal" }))).toEqual([["WB", "LB", "GF"]]);
    // Passt der Baum auch übereinander, bleibt er so wie auf der Turnierseite.
    expect(names(arrangeTvBlocks(heats, { columns: 4, viewport: { w: 173, h: 90 }, minZoom: 0.769, textSize: "normal" }))).toEqual([["WB", "GF"], ["LB"]]);
    // Liga und Gruppen stehen immer allein.
    const league = blocksOf(singleElimination(4)).map((block) => ({ ...block, rounds: Object.fromEntries(Object.entries(block.rounds).map(([round, list]) => [round, list.map((match) => ({ ...match, stage_type: "league" }))])) }));
    expect(names(arrangeTvBlocks([...league, { name: "GF", rounds: { 9: [{ id: "x", slots: [{}, {}] }] } }], { columns: 4 }))).toEqual([["WB"], ["GF"]]);
  });

  it("zeichnet am TV den echten Baum mit Linien und der TV-Karte", () => {
    const Card = ({ match }) => <div data-testid={`karte-${match.id}`}>{match.match_key}</div>;
    render(<BracketTree data={knockout()} viewMode="tv" nodeRenderer={Card} tvLayout={{ columns: 4 }} />);
    expect(screen.getByTestId("tv-tree")).toBeInTheDocument();
    expect(screen.getByTestId("karte-m1")).toHaveTextContent("WA1");
    expect(screen.getByTestId("bracket-section-title-wb")).toHaveTextContent("Winner Bracket");
    expect(document.querySelector("[data-tv-card='m3']")).not.toBeNull();
    expect(screen.queryByTestId("bracket-next-match")).toBeNull();
  });
});

describe("Grand Final Reset (#1549)", () => {
  it("nennt im Grand Final den Reset und zeigt ein nicht nötiges Reset-Spiel als „nicht nötig“", () => {
    const data = knockout();
    data.matches_v2.push(
      { id: "gf", section: "GF", round: 3, order: 0, match_key: "GF", status: "completed", slots: [
        { slot: 1, registration_id: "r1", status: "filled", source: { type: "rank", flow: "W", match_key: "WF", rank: 1, raw: "W:WF:1" } },
        { slot: 2, registration_id: "r2", status: "filled", source: { type: "rank", flow: "W", match_key: "LF", rank: 1, raw: "W:LF:1" } },
      ], results: [{ registration_id: "r1", rank: 1 }, { registration_id: "r2", rank: 2 }] },
      { id: "gfr", section: "GF", round: 4, order: 1, match_key: "GFR", round_name: "Grand Final Reset", status: "cancelled",
        settings: { bracket_reset: { of_match_key: "GF", upper_slot: 1 } }, result_meta: { source: "bracket_reset", needed: false }, slots: [
          { slot: 1, registration_id: "r1", status: "filled", source: { type: "rank", flow: "W", match_key: "GF", rank: 1, raw: "W:GF:1" } },
          { slot: 2, registration_id: "r2", status: "filled", source: { type: "rank", flow: "W", match_key: "GF", rank: 2, raw: "W:GF:2" } },
        ], results: [] },
      { id: "lb1", section: "LB", round: 2, order: 0, match_key: "LA", status: "completed", slots: [
        { slot: 1, registration_id: "r2", status: "filled", source: { type: "rank", flow: "L", match_key: "WA1", rank: 1, raw: "L:WA1:1" } },
        { slot: 2, registration_id: null, status: "bye", source: { type: "bye", raw: "bye" } },
      ], results: [{ registration_id: "r2", rank: 1 }] },
    );
    render(<BracketTree data={data} />);
    expect(screen.getByText(/folgt ein Reset-Spiel/)).toBeInTheDocument();
    expect(screen.getByTestId("bracket-reset-not-needed")).toHaveTextContent("nicht nötig");
  });
});

// #2906: Im eigenen Schema führt nur Runde 1 des Winner Bracket ins Loser Bracket - der Satz über dem Baum nennt das.
const { sectionFlowHint: hint } = await import("./BracketTree");
describe("Hinweis über dem Winner Bracket (#2906)", () => {
  const rounds = {
    1: [{ id: "w1", section: "WB", round: 1 }, { id: "w2", section: "WB", round: 1 }],
    2: [{ id: "w3", section: "WB", round: 2 }],
    3: [{ id: "w4", section: "WB", round: 3 }],
  };

  it("nennt nur die Runde, aus der es ins Loser Bracket geht", () => {
    expect(hint("WB", true, false, rounds, new Set(["w1", "w2"])))
      .toBe("Wer in Runde 1 verliert, spielt im Loser Bracket weiter; danach scheidet aus, wer verliert.");
  });

  it("zählt mehrere Runden auf und sagt bei Lücken „in den anderen Runden“", () => {
    expect(hint("WB", true, false, rounds, new Set(["w1", "w4"])))
      .toBe("Wer in Runde 1 oder Runde 3 verliert, spielt im Loser Bracket weiter; in den anderen Runden scheidet aus, wer verliert.");
  });

  it("bleibt beim allgemeinen Satz, wenn jede Runde ins Loser Bracket führt oder Wege fehlen", () => {
    const general = "Wer hier verliert, spielt im Loser Bracket weiter.";
    expect(hint("WB", true, false, rounds, new Set(["w1", "w3", "w4"]))).toBe(general);
    expect(hint("WB", true, false, rounds, new Set())).toBe(general);
    expect(hint("WB", true)).toBe(general);
    expect(hint("WB", false, false, rounds, new Set(["w1"]))).toBe("");
  });

  it("zeigt im Baum den Satz aus den echten Wegen (advancement)", () => {
    const filled = (registration_id, slot) => ({ slot, registration_id, status: "filled" });
    const empty = (slot) => ({ slot, registration_id: null, status: "empty" });
    const data = {
      registrations: ["r1", "r2", "r3", "r4"].map((id) => ({ id, display_name: id, user: {} })),
      matches_v2: [
        { id: "a", section: "WB", round: 1, order: 0, match_key: "A", status: "scheduled", slots: [filled("r1", 1), filled("r2", 2)], results: [],
          advancement: [{ to_match_id: "c", to_slot: 1, flow: "W", rank: 1 }, { to_match_id: "l", to_slot: 1, flow: "L", rank: 2 }] },
        { id: "b", section: "WB", round: 1, order: 1, match_key: "B", status: "scheduled", slots: [filled("r3", 1), filled("r4", 2)], results: [],
          advancement: [{ to_match_id: "c", to_slot: 2, flow: "W", rank: 1 }, { to_match_id: "l", to_slot: 2, flow: "L", rank: 2 }] },
        { id: "c", section: "WB", round: 2, order: 0, match_key: "C", status: "pending", slots: [empty(1), empty(2)], results: [],
          advancement: [{ to_match_id: "g", to_slot: 1, flow: "W", rank: 1 }] },
        { id: "l", section: "LB", round: 1, order: 0, match_key: "L", status: "pending", slots: [empty(1), empty(2)], results: [],
          advancement: [{ to_match_id: "g", to_slot: 2, flow: "W", rank: 1 }] },
        { id: "g", section: "GF", round: 1, order: 0, match_key: "GF", status: "pending", slots: [empty(1), empty(2)], results: [] },
      ],
    };
    render(<BracketTree data={data} />);
    expect(screen.getByText("Wer in Runde 1 verliert, spielt im Loser Bracket weiter; danach scheidet aus, wer verliert.")).toBeInTheDocument();
    expect(screen.queryByText("Wer hier verliert, spielt im Loser Bracket weiter.")).not.toBeInTheDocument();
  });
});

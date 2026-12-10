// Druckansicht (#1283): Aufteilung auf A4 - nichts darf über den Rand, Rundennamen wie im Web-Baum, Teile und Rechte.
import { describe, expect, test } from "vitest";
import { displayRoundLabels, roundName } from "@/lib/bracketNames";
import {
  CHECKIN, DAYPLAN, PRINT_DEFAULTS, STANDINGS, bracketBlocks, bracketPages, cardHeight, checkinPages, columnHeight, dayPlanPages, eventCheckinSections, listCapacity,
  TITLE_MAX, TREE, dutyRowHeight, paginate, standingsRowHeight, parseParts, partLabel, printParts, scheduleRowHeight, standingsPages, standingsSections, tableMode, schedulePages, sheetBody, splitBands, stampText, titleTier, tournamentCheckinSections, treeColumnCapacity, treeColumns,
  estimateTextWidth, measuredLines, treeSlotFit,
} from "@/lib/printView";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

let next = 0;
const reg = (name) => ({ id: `r-${name}`, display_name: name });

function match({ section = "WB", round, order, key, slots = 2, regs = [], stage = "s1", label, ...rest }) {
  next += 1;
  return {
    id: `m-${next}`, stage_id: stage, section, round, order, match_key: key ?? `M${next}`, round_label: label, status: "pending",
    slots: Array.from({ length: slots }, (_, index) => ({ slot: index + 1, registration_id: regs[index] ? `r-${regs[index]}` : null })),
    ...rest,
  };
}

/** Einfaches K.-o. mit `size` Plätzen: Runde 1 hat size/2 Spiele, dann halbiert. */
function singleElim(size) {
  const matches = [];
  let count = size / 2;
  for (let round = 1; count >= 1; round += 1, count /= 2) {
    for (let order = 0; order < count; order += 1) matches.push(match({ round, order, label: `Runde ${round}` }));
  }
  return { stages: [{ id: "s1", number: 1, name: "K.-o." }], matches_v2: matches, registrations: [] };
}

/** Doppel-K.-o. mit 8: Winner 4-2-1, Loser 2-2-1-1, Grand Final mit Reset. Loser-Runden nach der Uhr benannt. */
function doubleElim() {
  const players = ["Anna", "Ben", "Cleo", "Dino", "Ella", "Finn", "Gina", "Hugo"];
  const matches = [
    ...[0, 1, 2, 3].map((order) => match({ round: 1, order, key: "ABCD"[order], regs: players.slice(order * 2, order * 2 + 2), label: "Viertelfinale" })),
    ...[0, 1].map((order) => match({ round: 2, order, key: "EF"[order], label: "Halbfinale" })),
    match({ round: 3, order: 0, key: "G", label: "Winner Final" }),
    ...[0, 1].map((order) => match({ section: "LB", round: 2, order, key: `L${order + 1}`, label: "Loser Runde 2" })),
    ...[0, 1].map((order) => match({ section: "LB", round: 3, order, key: `L${order + 3}`, label: "Loser Runde 3" })),
    match({ section: "LB", round: 4, order: 0, key: "L5", label: "Loser Runde 4" }),
    match({ section: "LB", round: 5, order: 0, key: "L6", label: "Loser Final" }),
    match({ section: "GF", round: 6, order: 0, key: "GF", label: "Grand Final" }),
    match({ section: "GF", round: 7, order: 0, key: "GFR", label: "Grand Final Reset", settings: { bracket_reset: true } }),
  ];
  return { stages: [{ id: "s1", number: 1, name: "Doppel-K.-o." }], matches_v2: matches, registrations: players.map(reg) };
}

/** Läufe (FFA): 32 Plätze in Läufen zu 8, dann 2 Läufe, dann Finale. */
function heats() {
  const matches = [
    ...[0, 1, 2, 3].map((order) => match({ round: 1, order, slots: 8, key: `H${order + 1}`, label: "Runde 1", match_type: "ffa" })),
    ...[0, 1].map((order) => match({ round: 2, order, slots: 8, key: `S${order + 1}`, label: "Runde 2", match_type: "ffa" })),
    match({ round: 3, order: 0, slots: 8, key: "F", label: "Finale", match_type: "ffa" }),
  ];
  return { stages: [{ id: "s1", number: 1, name: "Läufe" }], matches_v2: matches, registrations: [] };
}

function everyColumnFits(pages, orientation) {
  const capacity = treeColumnCapacity(orientation);
  const max = treeColumns(orientation);
  for (const page of pages) {
    expect(page.blocks.reduce((sum, block) => sum + block.columns.length, 0)).toBeLessThanOrEqual(max);
    for (const block of page.blocks) for (const column of block.columns) expect(columnHeight(column.matches)).toBeLessThanOrEqual(capacity);
  }
}

describe("Blatt", () => {
  test("A4 quer und hoch: Inhalt ist kleiner als das Papier, quer passen mehr Runden nebeneinander", () => {
    expect(sheetBody("landscape")).toEqual({ width: 277, height: 148 });
    expect(sheetBody("portrait")).toEqual({ width: 190, height: 235 });
    expect(treeColumns("landscape")).toBe(4);
    expect(treeColumns("portrait")).toBe(3);
  });

  test("Name im Kopf: stufenweise kleiner statt abgeschnitten - bis 80 Zeichen hoch und quer", () => {
    expect(TITLE_MAX).toBe(80);
    expect(titleTier("Herbst-Cup", "portrait")).toBe("normal");
    expect(titleTier("Abnahme Doppel-K.-o. (19.10. 19:01)", "portrait")).toBe("long");
    expect(titleTier("Abnahme Doppel-K.-o. (19.10. 19:01)", "landscape")).toBe("long");
    expect(titleTier("x".repeat(80), "portrait")).toBe("longer");
    expect(titleTier("x".repeat(80), "landscape")).toBe("longer");
  });

  test("Druckzeit mit Datum und Uhrzeit in Wiener Zeit", () => {
    expect(stampText(Date.parse("2026-10-30T18:05:00Z"))).toBe("Stand Fr 30. Oktober · 19:05");
  });
});

describe("Teile und Rechte", () => {
  test("ohne Recht gibt es die Check-in-Liste nicht - auch nicht über die Adresse", () => {
    expect(parseParts("baum,liste", "tournament")).toEqual(["baum"]);
    expect(parseParts("liste", "tournament")).toEqual(["baum", "spielplan"]);
    expect(parseParts("liste", "event")).toEqual(["tagesplan"]);
  });

  test("mit Recht auf Wunsch dazu, immer in Papier-Reihenfolge; ohne Auswahl nur Öffentliches", () => {
    expect(parseParts("liste,baum", "tournament", { staff: true })).toEqual(["baum", "liste"]);
    expect(parseParts("", "tournament", { staff: true })).toEqual(["baum", "spielplan"]);
    expect(parseParts("tagesplan,liste,quatsch", "event", { staff: true })).toEqual(["tagesplan", "liste"]);
    expect(parseParts("baum", "event", { staff: true })).toEqual(["tagesplan"]);
    expect(parseParts("none", "tournament", { staff: true })).toEqual([]);
  });

  test("Tabelle (#2121): ohne Baum kein Teil Turnierbaum - „baum“ führt zur Tabelle; beim K.-o. heißt sie Rangliste", () => {
    expect(parseParts("", "tournament", { mode: "pure" })).toEqual(["tabelle", "spielplan"]);
    expect(parseParts("baum", "tournament", { mode: "pure" })).toEqual(["tabelle"]);
    expect(parseParts("", "tournament", { mode: "mixed" })).toEqual(["baum", "tabelle", "spielplan"]);
    expect(parseParts("tabelle", "tournament")).toEqual(["tabelle"]);
    expect(printParts("tournament", { mode: "pure" }).map((part) => part.key)).toEqual(["tabelle", "spielplan"]);
    expect(partLabel("tabelle", "none")).toBe("Rangliste");
    expect(partLabel("tabelle", "pure")).toBe("Tabelle");
    expect(partLabel("baum")).toBe("Turnierbaum");
  });
});

describe("Tabelle (#2121)", () => {
  const row = (id, rank, extra = {}) => ({ registration_id: id, display_name: id, rank, played: 2, won: 1, drawn: 0, lost: 1, score_diff: rank === 1 ? 3 : -3, points: 3, form: ["W", "L"], ...extra });

  test("dieselben Spalten wie die Website, ohne Form; Gruppen mit Namen", () => {
    const [league] = standingsSections([row("Nordlicht", 1), row("Steinbock", 2)]);
    expect(league.title).toBe("");
    expect(league.heads.map((head) => head.label)).toEqual(["Sp", "S", "U", "N", "Diff", "Pkt"]);
    expect(league.rows[1]).toMatchObject({ rank: 2, name: "Steinbock", cells: ["2", "1", "0", "1", "−3", "3"] });
    const groups = standingsSections([{ group: { id: "g1", group_key: "a" }, standings: [row("Nordlicht", 1)] }, { group: { id: "g2", group_key: "b" }, standings: [] }]);
    expect(groups.map((section) => section.title)).toEqual(["Gruppe A"]);
    const [knockout] = standingsSections([{ registration_id: "r1", display_name: "Nordlicht", rank: 1, won: 2, lost: 0, points: 0, furthest_round: 2 }]);
    expect(knockout.heads.map((head) => head.label)).toEqual(["S", "N", "Erreicht"]);
    expect(knockout.rows[0].cells).toEqual(["2", "0", "2"]);
  });

  test("Liga-Staffel (E.1, #1625): am Tabellenende steht, wer ausschied", () => {
    const [league] = standingsSections([row("Nordlicht", 1), row("Steinbock", 2, { exit: { kind: "withdrawn" } }), row("Eisfuchs", 3, { exit: { kind: "disqualified" } })]);
    expect(league.rows.map((item) => item.name)).toEqual(["Nordlicht", "Steinbock (ausgetreten)", "Eisfuchs (disqualifiziert)"]);
  });

  test("Schweizer System (#1559): Median-Buchholz als Spalte, weiter und ausgeschieden am Namen", () => {
    const swiss = (name, rank, extra) => ({ registration_id: `r-${name}`, display_name: name, rank, played: 3, won: 2, drawn: 0, lost: 1, buchholz: 5, median_buchholz: 2, points: 2, ...extra });
    const [table] = standingsSections([swiss("Nordlicht", 1, { swiss_status: "advanced" }), swiss("Steinbock", 2), swiss("Eisfuchs", 3, { swiss_status: "eliminated" }), swiss("Bergdohle", 2, { swiss_status: "tied" })]);
    expect(table.heads.map((head) => head.label)).toEqual(["Sp", "S", "U", "N", "MBHZ", "BHZ", "Pkt"]);
    expect(table.rows.map((item) => item.name)).toEqual(["Nordlicht (weiter)", "Steinbock", "Eisfuchs (ausgeschieden)", "Bergdohle (Gleichstand an der Grenze)"]);
  });

  test("Nachmeldung (#2422): die Zeile sagt, ab welcher Woche das Team dabei ist", () => {
    const [league] = standingsSections([row("Nordlicht", 1), row("Neuling", 2, { late_entry: true, late_from_week: 4 })]);
    expect(league.rows.map((item) => item.name)).toEqual(["Nordlicht", "Neuling (Nachgemeldet ab Woche 4)"]);
  });

  test("lange Tabellen gehen auf der nächsten Seite weiter, nichts über den Rand", () => {
    const rows = Array.from({ length: 60 }, (_, index) => row(`Spieler ${index + 1}`, index + 1));
    const pages = standingsPages(rows, { orientation: "portrait" });
    expect(pages.length).toBeGreaterThan(1);
    expect(pages.every((page) => page.kind === "tabelle")).toBe(true);
    expect(pages.flatMap((page) => page.sections.flatMap((section) => section.rows))).toHaveLength(60);
    for (const page of pages) {
      const used = page.sections.reduce((sum, section) => sum + section.rows.length * STANDINGS.row, STANDINGS.tableHead);
      expect(used).toBeLessThanOrEqual(listCapacity("portrait"));
    }
    expect(standingsPages([])).toEqual([]);
  });
});

describe("Baum", () => {
  test("Lauf mit „nicht erschienen“ (#1823): kleiner Zusatz „n. e.“ beim Platz - vor und nach dem Eintragen", () => {
    const names = ["Anna", "Ben", "Cem", "Dana"];
    const open = match({ round: 1, order: 0, key: "A", slots: 4, regs: names, match_type: "ffa", status: "scheduled", no_show_registration_ids: ["r-Ben"] });
    const played = match({
      round: 1, order: 1, key: "B", slots: 4, regs: names, match_type: "ffa", status: "completed",
      results: [{ registration_id: "r-Dana", rank: 1 }, { registration_id: "r-Anna", rank: 2 }, { registration_id: "r-Cem", rank: 3 }, { registration_id: "r-Ben", rank: 4, forfeit: true }],
    });
    const bracket = { stages: [{ id: "s1", number: 1, name: "Läufe" }], matches_v2: [open, played], registrations: names.map(reg) };
    const [first, second] = bracketBlocks(bracket)[0].columns[0].matches;
    expect(first.slots.map((slot) => [slot.score, slot.note || ""])).toEqual([["", ""], ["", "n. e."], ["", ""], ["", ""]]);
    expect(second.slots.map((slot) => [slot.score, slot.note || ""])).toEqual([["2.", ""], ["4.", "n. e."], ["3.", ""], ["1.", ""]]);
  });

  test("Rundennamen wie im Web-Baum - auch die Loser-Runden nach der Uhr heißen fortlaufend", () => {
    const bracket = doubleElim();
    const web = displayRoundLabels(bracket.matches_v2);
    const blocks = bracketBlocks(bracket);
    expect(blocks.map((block) => block.title)).toEqual(["Winner Bracket", "Loser Bracket", "Grand Final"]);
    expect(blocks[0].columns.map((column) => column.title)).toEqual(["Viertelfinale", "Halbfinale", "Winner Final"]);
    const loserWeb = [...new Set(web.filter((item) => item.section === "LB").map((item) => roundName(item)))];
    expect(blocks[1].columns.map((column) => column.title)).toEqual(loserWeb);
    expect(loserWeb).toEqual(["Loser Runde 1", "Loser Runde 2", "Loser Runde 3", "Loser Final"]);
    // Der Abschnitt heißt schon „Grand Final“ - die erste Spalte wiederholt es nicht, der Reset schon.
    expect(blocks[2].columns.map((column) => column.title)).toEqual(["", "Grand Final Reset"]);
  });

  test("Doppel-K.-o. auf A4 quer: Winner und Grand Final passen, Loser bekommt eigene Seite, nichts zu hoch", () => {
    const pages = bracketPages(doubleElim(), { orientation: "landscape" });
    everyColumnFits(pages, "landscape");
    expect(pages.flatMap((page) => page.blocks.map((block) => block.title))).toEqual(["Winner Bracket", "Loser Bracket", "Grand Final"]);
    expect(pages.every((page) => page.blocks.every((block) => !block.overflow))).toBe(true);
    // Namen und wer kommt: die Plätze der ersten Runde tragen Namen, später „Sieger aus A“.
    const first = pages[0].blocks[0].columns[0].matches[0];
    expect(first.slots.map((slot) => slot.label)).toEqual(["Anna", "Ben"]);
  });

  test("32er-Baum: mehr Runden als Spalten → zweite Seite; Runde 1 zu hoch → Bänder mit wiederholtem Rundennamen", () => {
    const pages = bracketPages(singleElim(32), { orientation: "landscape" });
    everyColumnFits(pages, "landscape");
    const titles = pages.map((page) => page.blocks[0].columns.map((column) => column.title));
    // 5 Runden, 4 nebeneinander: erst Runden 1-4 in Bändern, dann Runde 5.
    expect(titles[0]).toEqual(["Runde 1", "Runde 2", "Runde 3", "Runde 4"]);
    expect(titles[titles.length - 1]).toEqual(["Runde 5"]);
    const roundOnePages = pages.filter((page) => page.blocks[0].columns[0].title === "Runde 1");
    expect(roundOnePages.length).toBeGreaterThan(1);
    roundOnePages.forEach((page, index) => expect(page.blocks[0].columns[0].continued).toEqual({ band: index + 1, of: roundOnePages.length }));
    // Alle 16 Spiele der ersten Runde stehen genau einmal auf dem Papier.
    expect(roundOnePages.flatMap((page) => page.blocks[0].columns[0].matches).length).toBe(16);
    expect(pages[0].blocks[0].part).toEqual({ index: 1, of: pages.length });
  });

  test("Spalten mit wenigen Spielen stehen auf der ersten Seite; keine Seite zeigt eine leere Spalte", () => {
    for (const bracket of [singleElim(32), singleElim(16), doubleElim()]) {
      const pages = bracketPages(bracket, { orientation: "landscape" });
      for (const page of pages) for (const block of page.blocks) for (const column of block.columns) expect(column.matches.length).toBeGreaterThan(0);
    }
    const pages = bracketPages(singleElim(16), { orientation: "landscape" });
    // 16er: Runde 1 in zwei Bändern - das Finale (Runde 4, ein Spiel) steht auf Seite 1, ohne „1/2“.
    const final = pages[0].blocks[0].columns.find((column) => column.title === "Runde 4");
    expect(final.matches).toHaveLength(1);
    expect(final.continued).toBeNull();
    expect(pages[1].blocks[0].columns.map((column) => column.title)).not.toContain("Runde 4");
  });

  test("hochkant passen weniger Spalten - trotzdem nichts abgeschnitten", () => {
    const pages = bracketPages(singleElim(16), { orientation: "portrait" });
    everyColumnFits(pages, "portrait");
    expect(pages[0].blocks[0].columns.length).toBe(3);
  });

  test("Läufe (FFA): Karten mit 8 Plätzen sind höher und verteilen sich auf Bänder", () => {
    expect(cardHeight(8)).toBeGreaterThan(cardHeight(2) * 3);
    const pages = bracketPages(heats(), { orientation: "landscape" });
    everyColumnFits(pages, "landscape");
    const all = pages.flatMap((page) => page.blocks.flatMap((block) => block.columns.flatMap((column) => column.matches)));
    expect(all.length).toBe(7);
    expect(all.every((item) => item.heat && item.slots.length === 8)).toBe(true);
  });

  test("Gruppen sind kein Baum (#2121): der Baum druckt nur die Finalrunde, die Gruppen kommen in die Tabelle", () => {
    const bracket = {
      stages: [{ id: "g", number: 1, name: "Gruppenphase" }, { id: "k", number: 2, name: "Finalrunde" }],
      matches_v2: [
        match({ stage: "g", section: "group_a", round: 1, order: 0, label: "Spieltag 1" }),
        match({ stage: "g", section: "group_a", round: 2, order: 0, label: "Spieltag 2" }),
        match({ stage: "g", section: "group_b", round: 1, order: 0, label: "Spieltag 1" }),
        match({ stage: "k", section: "WB", round: 1, order: 0, label: "Finale" }),
      ],
      registrations: [],
    };
    const blocks = bracketBlocks(bracket);
    expect(blocks.map((block) => block.title)).toEqual(["Finalrunde · Winner Bracket"]);
    expect(tableMode({ format: "groups" }, bracket)).toBe("mixed");
    expect(tableMode({ format: "league" }, { matches_v2: bracket.matches_v2.slice(0, 3) })).toBe("pure");
    expect(tableMode({ format: "league" }, { matches_v2: [] })).toBe("pure");
    expect(tableMode({ format: "single_elim" }, singleElim(4))).toBe("none");
    expect(bracketPages({ ...bracket, matches_v2: bracket.matches_v2.slice(0, 3) })).toEqual([]);
  });

  test("Bänder: jede Spalte gibt ihren Anteil ab, eine zu hohe Einzelkarte meldet overflow", () => {
    const columns = [{ title: "R1", matches: Array.from({ length: 8 }, () => ({ slots: [1, 2] })) }, { title: "R2", matches: Array.from({ length: 4 }, () => ({ slots: [1, 2] })) }];
    const { bands, overflow } = splitBands(columns, columnHeight(columns[0].matches.slice(0, 4)));
    expect(overflow).toBe(false);
    expect(bands.map((band) => band.map((column) => column.matches.length))).toEqual([[4, 2], [4, 2]]);
    expect(splitBands([{ title: "X", matches: [{ slots: Array(40).fill(0) }] }], 100).overflow).toBe(true);
  });
});

describe("Großer Lauf (64 Plätze in einem Lauf)", () => {
  function bigHeat() {
    const regs = Array.from({ length: 64 }, (_, index) => `P${index + 1}`);
    return {
      stages: [{ id: "s1", number: 1 }],
      registrations: regs.map(reg),
      matches_v2: [match({ round: 1, order: 0, slots: 64, regs, key: "A", label: "Runde 1", match_type: "ffa", scheduled_at: "2026-10-31T09:00:00Z" })],
    };
  }

  test("Baum: die Karte wird in Teilkarten geteilt, alle 64 Plätze genau einmal, nichts zu hoch", () => {
    for (const orientation of ["landscape", "portrait"]) {
      const pages = bracketPages(bigHeat(), { orientation });
      everyColumnFits(pages, orientation);
      const cards = pages.flatMap((page) => page.blocks.flatMap((block) => block.columns.flatMap((column) => column.matches)));
      expect(cards.length).toBeGreaterThan(1);
      expect(cards.every((card) => card.piece && card.piece.of === cards.length)).toBe(true);
      expect(cards.flatMap((card) => card.slots.map((slot) => slot.label))).toEqual(Array.from({ length: 64 }, (_, index) => `P${index + 1}`));
      expect(pages.every((page) => page.blocks.every((block) => !block.overflow))).toBe(true);
    }
  });

  test("Spielplan: die Zeile geht in Teilzeilen weiter, jede Seite passt", () => {
    const pages = schedulePages(bigHeat(), { orientation: "portrait" });
    const rows = pages.flatMap((page) => page.sections.flatMap((section) => section.rows));
    expect(rows.length).toBeGreaterThan(1);
    expect(rows.flatMap((row) => row.sides).length).toBe(64);
    for (const page of pages) {
      const used = 8 + page.sections.reduce((sum, section) => sum + 9 + section.rows.reduce((total, row) => total + scheduleRowHeight(row), 0), 0);
      expect(used).toBeLessThanOrEqual(listCapacity("portrait"));
    }
  });
});

describe("Listen", () => {
  test("Abschnitt läuft auf der nächsten Seite mit Fortsetzung weiter, Kopf nie allein am Seitenende", () => {
    const rows = Array.from({ length: 30 }, (_, index) => ({ id: index }));
    const pages = paginate([{ key: "a", title: "A", rows: rows.slice(0, 5) }, { key: "b", title: "B", rows }], { capacity: 100, tableHead: 10, sectionHead: 10, rowHeight: () => 8 });
    for (const page of pages) {
      const used = 10 + page.sections.reduce((sum, section) => sum + 10 + section.rows.length * 8, 0);
      expect(used).toBeLessThanOrEqual(100);
      page.sections.forEach((section) => expect(section.rows.length).toBeGreaterThan(0));
    }
    expect(pages.flatMap((page) => page.sections).filter((section) => section.key === "b").map((section) => section.continued)).toEqual([false, true, true, true]);
    expect(pages.flatMap((page) => page.sections.flatMap((section) => section.rows)).length).toBe(35);
  });

  test("Spielplan nach Zeit: Läufe sind so hoch wie ihre Plätze, nichts über den Rand", () => {
    const bracket = heats();
    bracket.matches_v2.forEach((item, index) => { item.scheduled_at = `2026-10-31T${String(9 + index).padStart(2, "0")}:00:00Z`; });
    const pages = schedulePages(bracket, { orientation: "portrait" });
    const rows = pages.flatMap((page) => page.sections.flatMap((section) => section.rows));
    expect(rows.length).toBe(7);
    expect(rows[0].time).toBe("10:00");
    expect(scheduleRowHeight(rows[0])).toBeGreaterThan(scheduleRowHeight({ heat: false, sides: [{}, {}] }));
    expect(pages[0].sections[0].title).toBe("Sa 31. Oktober");
  });

  test("Spielplan nach Station: je Station ein Abschnitt", () => {
    const bracket = doubleElim();
    bracket.matches_v2[0].station_text = "Station 1";
    bracket.matches_v2[1].station_text = "Station 2";
    const pages = schedulePages(bracket, { order: "station" });
    expect(pages[0].sections.map((section) => section.title).slice(0, 2)).toEqual(["Station 1", "Station 2"]);
  });

  test("Check-in-Liste Turnier: Kästchen-Stand, Warteliste darunter; 100 Namen → mehrere Seiten, alle passen", () => {
    const expected = Array.from({ length: 100 }, (_, index) => ({ id: `e${index}`, name: `Spieler ${index}`, seed: index + 1, checked_in: index < 3 }));
    const sections = tournamentCheckinSections({ expected, waitlist: [{ id: "w", name: "Wanda" }], counts: { expected: 100, checked_in: 3, waitlist: 1 } });
    expect(sections.map((section) => section.title)).toEqual(["Erwartet", "Warteliste"]);
    expect(sections[0].note).toBe("3 von 100 schon da");
    const pages = checkinPages(sections, { orientation: PRINT_DEFAULTS.listOrientation });
    expect(pages.length).toBeGreaterThan(3);
    for (const page of pages) {
      const used = CHECKIN.tableHead + page.sections.reduce((sum, section) => sum + CHECKIN.sectionHead + section.rows.length * CHECKIN.row, 0);
      expect(used).toBeLessThanOrEqual(listCapacity("portrait"));
    }
  });

  test("Check-in-Liste Event: Begleitpersonen und Warteliste, Stornierte fehlen", () => {
    const sections = eventCheckinSections({ registrations: [
      { id: "1", display_name: "Paula", status: "registered", companion_count: 1 },
      { id: "2", display_name: "Max", status: "checked_in", companion_count: 0 },
      { id: "3", display_name: "Zoe", status: "waitlist" },
      { id: "4", display_name: "Weg", status: "cancelled" },
    ] });
    expect(sections[0].rows.map((row) => [row.name, row.checked, row.extra])).toEqual([["Paula", false, "+1 Begleitung"], ["Max", true, ""]]);
    expect(sections[1].rows.map((row) => row.name)).toEqual(["Zoe"]);
  });

  test("Tagesplan: Einlass, Turniere und Fast Lap je Tag nach Zeit, mit Check-in", () => {
    const event = {
      start_date: "2026-10-31T08:00:00Z", end_date: "2026-10-31T20:00:00Z", door_time: "2026-10-31T07:30:00Z",
      tournaments: [{ id: "t", title: "Herbst-Cup", start_date: "2026-10-31T10:00:00Z", end_date: "2026-10-31T14:00:00Z", check_in_from: "2026-10-31T09:00:00Z" }],
      f1_challenges: [{ id: "f", title: "Fast Lap", start_date: "2026-10-31T09:00:00Z" }],
    };
    const pages = dayPlanPages(event);
    expect(pages).toHaveLength(1);
    expect(pages[0].sections[0].rows.map((row) => [row.time, row.title, row.note])).toEqual([
      ["08:30", "Einlass", ""], ["ab 10:00", "Fast Lap", ""], ["11:00–15:00", "Herbst-Cup", "Check-in ab 10:00"],
    ]);
  });
});

// Nichts abschneiden (#2719): In den Listen brechen lange Namen um; die Zeile wird um je eine Textzeile höher, kurze Zeilen
// bleiben genau so hoch wie bisher, und jede Seite passt weiter auf A4. Erfundene Namen.
describe("Listen mit langen Namen (#2719)", () => {
  const LONG = "Donaudampfschifffahrtsgesellschaftskapitäne Esports Akademie Probeberg Ost";
  const usedOf = (page, head, section) => head + page.sections.reduce((sum, item) => sum + section + item.rows.reduce((total, row) => total + row.height, 0), 0);

  test("Tabelle: langer Name macht nur seine Zeile höher, jede Seite passt", () => {
    for (const orientation of ["portrait", "landscape"]) {
      const standings = Array.from({ length: 40 }, (_, index) => ({ registration_id: `r${index}`, display_name: index % 4 ? `Team ${index}` : `${LONG} ${LONG} ${index}`, rank: index + 1, played: 3, won: 2, drawn: 0, lost: 1, score_diff: 2, points: 6 }));
      const pages = standingsPages(standings, { orientation });
      const rows = pages.flatMap((page) => page.sections.flatMap((section) => section.rows));
      expect(rows).toHaveLength(40);
      expect(rows[1].height).toBe(STANDINGS.row);
      expect(rows[0].height).toBeGreaterThan(STANDINGS.row);
      for (const page of pages) expect(usedOf(page, STANDINGS.tableHead, 0)).toBeLessThanOrEqual(listCapacity(orientation));
    }
  });

  test("Check-in-Liste: Name samt Zusatz bricht um, kurze Zeilen unverändert", () => {
    const expected = Array.from({ length: 60 }, (_, index) => ({ id: `e${index}`, name: index % 3 ? `Spieler ${index}` : LONG, ingame_name: index % 3 ? "" : "Sehr langer Ingame-Name mit Zusatz", seed: index + 1 }));
    const pages = checkinPages(tournamentCheckinSections({ expected, waitlist: [], counts: { expected: 60, checked_in: 0 } }));
    const rows = pages.flatMap((page) => page.sections.flatMap((section) => section.rows));
    expect(rows).toHaveLength(60);
    expect(rows[1].height).toBe(CHECKIN.row);
    expect(rows[0].height).toBeGreaterThan(CHECKIN.row);
    for (const page of pages) expect(usedOf(page, CHECKIN.tableHead, CHECKIN.sectionHead)).toBeLessThanOrEqual(listCapacity("portrait"));
  });

  test("breite Zeichen zählen mehr: lauter „M“ und CJK brauchen mehr Zeilen als gleich viele schmale Buchstaben", () => {
    const row = (name) => ({ name });
    expect(standingsRowHeight(row("M".repeat(80)), 6)).toBeGreaterThan(standingsRowHeight(row("a".repeat(80)), 6));
    expect(standingsRowHeight(row("東".repeat(60)), 6)).toBeGreaterThan(standingsRowHeight(row("a".repeat(60)), 6));
    // Umbruch nach Wörtern: ein Wort, das nicht mehr passt, beginnt eine neue Zeile.
    expect(standingsRowHeight(row("Team"), 6)).toBe(STANDINGS.row);
    // Der Dienstplan rechnet mit derselben Zählung - auch dort wird die Zeile mit breiten Namen höher.
    expect(dutyRowHeight({ name: "W".repeat(70), pause: "", time: "10:00" })).toBeGreaterThan(dutyRowHeight({ name: "i".repeat(70), pause: "", time: "10:00" }));
  });

  test("Tagesplan: langer Programmpunkt bricht um", () => {
    const event = {
      start_date: "2026-10-31T08:00:00Z", end_date: "2026-10-31T20:00:00Z",
      tournaments: [{ id: "t", title: `${LONG} Herbst-Cup`, start_date: "2026-10-31T10:00:00Z", end_date: "2026-10-31T14:00:00Z" }],
      f1_challenges: [{ id: "f", title: "Fast Lap", start_date: "2026-10-31T09:00:00Z" }],
    };
    const rows = dayPlanPages(event)[0].sections[0].rows;
    expect(rows.find((row) => row.title === "Fast Lap").height).toBe(DAYPLAN.row);
    expect(rows.find((row) => row.title.startsWith("Donau")).height).toBeGreaterThan(DAYPLAN.row);
  });

  test("Spielplan: lange Namen und Stationen machen die Zeile höher; ein Lauf mit langen Namen teilt sich nach Höhe", () => {
    const bracket = doubleElim();
    bracket.registrations[0].display_name = LONG;
    bracket.matches_v2[1].station_text = "Rennsimulator-Cockpit hinten links beim Notausgang";
    const pages = schedulePages(bracket, { orientation: "portrait" });
    const rows = pages.flatMap((page) => page.sections.flatMap((section) => section.rows));
    const plain = rows.find((row) => row.sides.every((side) => side.label !== LONG) && !String(row.station || "").startsWith("Renn"));
    expect(scheduleRowHeight(plain)).toBe(8);
    expect(rows.find((row) => row.sides.some((side) => side.label === LONG)).height).toBeGreaterThan(8);
    expect(rows.find((row) => String(row.station || "").startsWith("Renn")).height).toBeGreaterThan(8);

    const regs = Array.from({ length: 64 }, (_, index) => `${LONG} ${index + 1}`);
    const big = { stages: [{ id: "s1", number: 1 }], registrations: regs.map(reg), matches_v2: [match({ round: 1, order: 0, slots: 64, regs, key: "A", label: "Runde 1", match_type: "ffa", scheduled_at: "2026-10-31T09:00:00Z" })] };
    const heatPages = schedulePages(big, { orientation: "portrait" });
    const parts = heatPages.flatMap((page) => page.sections.flatMap((section) => section.rows));
    expect(parts.flatMap((row) => row.sides).length).toBe(64);
    for (const page of heatPages) expect(usedOf(page, 8, 9)).toBeLessThanOrEqual(listCapacity("portrait"));
  });
});

// Nichts abschneiden im Baum (#2719): ein langer Name steht eine Stufe kleiner, bricht notfalls um und macht nur seinen Platz
// höher; jede Spalte passt weiter auf ihr Blatt, ein großer Lauf teilt sich nach Höhe. Erfundene Namen.
describe("Baum mit langen Namen (#2719)", () => {
  const LONG = "Donaudampfschifffahrtsgesellschaftskapitäne Esports Akademie Probeberg Ost";

  function longCup() {
    const bracket = doubleElim();
    bracket.registrations[0].display_name = LONG;
    bracket.registrations[1].display_name = "Donaudampfschiff Esports";
    bracket.registrations[2].display_name = "M".repeat(45);
    return bracket;
  }

  test("kurz wie bisher, mittel eine Stufe kleiner, lang zusätzlich höher - und jede Spalte passt", () => {
    for (const orientation of ["landscape", "portrait"]) {
      const pages = bracketPages(longCup(), { orientation });
      everyColumnFits(pages, orientation);
      const slots = pages.flatMap((page) => page.blocks.flatMap((block) => block.columns.flatMap((column) => column.matches.flatMap((match) => match.slots))));
      const by = (label) => slots.find((slot) => slot.label === label);
      expect(by("Dino")).toMatchObject({ fit: undefined, height: TREE.cardRow });
      expect(by(LONG).fit).toBe("small");
      expect(by(LONG).height).toBeGreaterThan(TREE.cardRow);
      expect(by("M".repeat(45)).height).toBeGreaterThan(TREE.cardRow);
    }
  });

  test("Karte so hoch wie ihre Plätze: ein langer Name macht nur seine Karte höher", () => {
    const pages = bracketPages(longCup(), { orientation: "landscape" });
    const cards = pages.flatMap((page) => page.blocks.flatMap((block) => block.columns.flatMap((column) => column.matches)));
    const withLong = cards.find((card) => card.slots.some((slot) => slot.label === LONG));
    const plain = cards.find((card) => card.slots.every((slot) => slot.height === TREE.cardRow) && card.slots.length === 2);
    expect(cardHeight(plain)).toBe(cardHeight(2));
    expect(cardHeight(withLong)).toBeGreaterThan(cardHeight(2));
  });

  test("großer Lauf mit langen Namen teilt sich nach Höhe, alle Plätze genau einmal, nichts zu hoch", () => {
    const regs = Array.from({ length: 64 }, (_, index) => `${LONG} ${index + 1}`);
    const big = { stages: [{ id: "s1", number: 1 }], registrations: regs.map(reg), matches_v2: [match({ round: 1, order: 0, slots: 64, regs, key: "A", label: "Runde 1", match_type: "ffa" })] };
    for (const orientation of ["landscape", "portrait"]) {
      const pages = bracketPages(big, { orientation });
      everyColumnFits(pages, orientation);
      const cards = pages.flatMap((page) => page.blocks.flatMap((block) => block.columns.flatMap((column) => column.matches)));
      expect(cards.flatMap((card) => card.slots.map((slot) => slot.label))).toEqual(regs);
      expect(cards.every((card) => card.piece.of === cards.length)).toBe(true);
      expect(pages.every((page) => page.blocks.every((block) => !block.overflow))).toBe(true);
    }
  });

  test("langer Rundenname: eine Stufe kleiner in zwei Zeilen", () => {
    const bracket = longCup();
    bracket.matches_v2.filter((item) => item.round === 1 && item.section === "WB").forEach((item) => { item.round_label = "Viertelfinale der oberen Hälfte am Samstagvormittag"; });
    const page = bracketPages(bracket, { orientation: "landscape" })[0];
    const columns = page.blocks.flatMap((block) => block.columns);
    expect(columns.find((column) => column.title.startsWith("Viertelfinale der")).titleFit).toBe("small");
    expect(columns.find((column) => column.title === "Halbfinale").titleFit).toBeUndefined();
  });
});

// Großbuchstaben (QA zu #2719): breiter, als die Zählung der Listen annimmt - sie wurden ohne „…“ mitten im Wort
// abgeschnitten. Im Browser misst ein Canvas (e2e/druck-lange-namen.spec.js); ohne Canvas (hier, jsdom) muss die Schätzung
// mindestens so breit rechnen wie der Browser gemessen hat. Erfundene Namen.
describe("Baum: Großbuchstaben ohne Messung (#2719)", () => {
  const CAPS = ["THE UNSTOPPABLE BROTHERHOOD", "GOODGUYS GAMING CREW", "ABCDEFGHJKNOPQRSTUVD", "Q".repeat(22)];
  const px = (value) => (value * 25.4) / 96;

  test("die im Browser abgeschnittenen Fälle stehen kleiner - kurze Namen bleiben wie bisher", () => {
    // Abgeschnitten waren (Chromium): der fette Sieger quer, die anderen hoch, lauter „Q“ in beiden Richtungen.
    expect(treeSlotFit({ label: CAPS[0], kind: "player", winner: true }, "landscape").fit).toBe("small");
    for (const label of CAPS.slice(1)) expect(treeSlotFit({ label, kind: "player" }, "portrait").fit).toBe("small");
    expect(treeSlotFit({ label: CAPS[3], kind: "player" }, "landscape").fit).toBe("small");
    for (const orientation of ["landscape", "portrait"]) {
      for (const label of ["Dino", "Spieler 12", "Team Probeberg"]) expect(treeSlotFit({ label, kind: "player" }, orientation)).toEqual({ fit: undefined, height: TREE.cardRow });
    }
  });

  test("die Schätzung liegt nicht unter der im Browser gemessenen Breite (9 pt)", () => {
    expect(estimateTextWidth(CAPS[0], { pt: 9, weight: 800 })).toBeGreaterThan(px(227));
    expect(estimateTextWidth(CAPS[1], { pt: 9 })).toBeGreaterThan(px(169));
    expect(estimateTextWidth(CAPS[2], { pt: 9 })).toBeGreaterThan(px(172));
    expect(estimateTextWidth(CAPS[3], { pt: 9 })).toBeGreaterThan(px(231));
    expect(estimateTextWidth("ABCDEFGH")).toBeGreaterThan(estimateTextWidth("abcdefgh"));
    expect(estimateTextWidth("abcdefgh", { weight: 800 })).toBeGreaterThan(estimateTextWidth("abcdefgh"));
    expect(estimateTextWidth("abcdefgh", { pt: 7.5 })).toBeLessThan(estimateTextWidth("abcdefgh"));
  });

  test("Umbruch wie im Browser: nach Wörtern, ein zu langes Wort mitten drin", () => {
    const word = estimateTextWidth("abcde");
    expect(measuredLines("abcde abcde", word * 3)).toBe(1);
    expect(measuredLines("abcde abcde", word * 1.5)).toBe(2);
    expect(measuredLines("abcdeabcdeabcde", word * 1.2)).toBe(3);
    expect(measuredLines("", 10)).toBe(1);
  });
});

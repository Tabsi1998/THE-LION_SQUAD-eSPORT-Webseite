// Druckansicht (#1283): Plan B auf Papier für den Eventtag. Am Vorabend werden Baum, Spielplan, Check-in-Liste und
// Tagesplan gedruckt; fällt am Event Netz oder Server aus, läuft das Turnier auf dem Ausdruck weiter.
//
// Hier steht nur Rechnung: wie viel auf ein A4-Blatt passt und wie sich Baum und Listen auf Seiten verteilen. Alle Maße
// in Millimetern - die Seite zeichnet Karten und Zeilen in genau diesen Höhen (feste Höhe, Namen einzeilig mit „…“),
// deshalb kann nichts über den Rand laufen. Rundennamen kommen aus derselben Regel wie im Web-Baum (lib/bracketNames).
import { displayRoundLabels, roundName, treeSlotLabel } from "@/lib/bracketNames";
import { isTableFormat, sectionKind } from "@/lib/bracketSections";
import { STANDING_COLUMNS, standingCell, standingSections, tableKind } from "@/lib/standingsTable";
import { deductionText, lateEntryText } from "@/lib/leagueTable";
import { isCancelled, isDone, markedNoShow } from "@/lib/bracketGraph";
import { describeSlot, finderFor } from "@/lib/slotSource";
import { formatBracketSection, stationText } from "@/lib/tournamentLabels";
import { groupByStation, scheduleEntries } from "@/lib/scheduleView";
import { dayIndexOf, eventDays, planItems } from "@/lib/tvDayPlan";
import { formatClock, formatWhen } from "@/lib/datetime";
import { dayLabel } from "@/lib/dutyRoster";
import { viennaDay } from "@/lib/vienna";

// ------------------------------------------------------------------------------------------------------- Teile, Seite

/** Die Teile der Druckansicht in der Reihenfolge auf dem Papier. `staff`: nur mit Turnier-Recht (Check-in-Liste). */
export const PRINT_PARTS = [
  { key: "baum", label: "Turnierbaum", scope: "tournament" },
  { key: "tabelle", label: "Tabelle", scope: "tournament" },
  { key: "spielplan", label: "Spielplan", scope: "tournament" },
  { key: "tagesplan", label: "Tagesplan", scope: "event" },
  { key: "liste", label: "Check-in-Liste", scope: "both", staff: true },
  // Dienstplan (#2635, Stufe 2): nur für Turnierleitung und Vereinsverwaltung (`duty`) - der Server prüft es selbst.
  { key: "dienstplan", label: "Dienstplan", scope: "event", duty: true },
];

const TABLE_FORMATS = new Set(["league", "round_robin", "swiss", "groups"]);

/**
 * Hat das Turnier einen Baum, eine Tabelle oder beides (#2121)? „pure“: nur Tabelle (Liga, Jeder gegen jeden, Schweizer
 * System, Gruppen ohne K.-o.) - dann gibt es keinen Teil „Turnierbaum“; „mixed“: Gruppen und danach ein Baum; „none“:
 * nur ein Baum - die Tabelle heißt dann „Rangliste“. Mit Spielen entscheiden die Spiele, sonst das Format.
 */
export function tableMode(tournament, bracket) {
  const matches = bracket?.matches_v2 || [];
  if (!matches.length) return TABLE_FORMATS.has(String(tournament?.format || "")) ? "pure" : "none";
  const tables = matches.filter((match) => isTableFormat([match])).length;
  if (tables === matches.length) return "pure";
  return tables ? "mixed" : "none";
}

/** Wie ein Teil auf dem Papier und in der Auswahl heißt - die Tabelle eines K.-o.-Turniers ist seine Rangliste. */
export function partLabel(key, mode = "none") {
  if (key === "tabelle" && mode === "none") return "Rangliste";
  return (PRINT_PARTS.find((part) => part.key === key) || {}).label || key;
}

/** Vorgaben, wenn die Adresse nichts sagt: Baum quer, Listen hoch, Spielplan nach Zeit. */
export const PRINT_DEFAULTS = { treeOrientation: "landscape", listOrientation: "portrait", scheduleOrder: "time" };

export const PAPER = {
  portrait: { width: 210, height: 297 },
  landscape: { width: 297, height: 210 },
};

/** Rahmen eines Blatts: Rand, Kopf, Fuß (Druckzeit und QR-Code) und die Abstände dazwischen. */
export const SHEET = { margin: 10, header: 14, footer: 20, gap: 4 };

/** Der Platz für den Inhalt eines Blatts. */
export function sheetBody(orientation = "portrait") {
  const paper = PAPER[orientation] || PAPER.portrait;
  return {
    width: paper.width - 2 * SHEET.margin,
    height: paper.height - 2 * SHEET.margin - SHEET.header - SHEET.footer - 2 * SHEET.gap,
  };
}

/** Längster Name, für den der Kopf ausgelegt ist (Turnier- und Event-Namen). */
export const TITLE_MAX = 80;

/**
 * Wie groß der Name im Kopf steht: „normal“ (14 pt, eine Zeile), „long“ (10,5 pt, bis zwei Zeilen) oder „longer“
 * (8,5 pt, bis drei Zeilen). Quer ist mehr Platz. Bis TITLE_MAX Zeichen fehlt so nie etwas (Abnahme prüft es).
 */
export function titleTier(title, orientation = "portrait") {
  const length = String(title || "").length;
  const [normal, long] = orientation === "landscape" ? [30, 60] : [22, 40];
  if (length <= normal) return "normal";
  if (length <= long) return "long";
  return "longer";
}

/** Welche Teile es gibt: je Bereich, die Liste nur mit Recht, der Dienstplan nur für die Leitung (`duty`), ohne Baum kein
 * „Turnierbaum“ (`mode` aus `tableMode`). */
export function printParts(scope = "tournament", { staff = false, mode = "none", duty = false } = {}) {
  return PRINT_PARTS.filter((part) => (part.scope === scope || part.scope === "both") && (!part.staff || staff) && (!part.duty || duty)
    && !(part.key === "baum" && mode === "pure"));
}

/**
 * Welche Teile die Adresse wählt (`?teile=baum,liste`) - nur bekannte, in Papier-Reihenfolge, ohne Dopplung. Ohne Baum
 * (`mode` „pure“) wird aus „baum“ die Tabelle: der Druck-Knopf am Turnierbaum einer Liga führt so zur Tabelle.
 */
export function parseParts(value, scope = "tournament", { staff = false, mode = "none", duty = false } = {}) {
  const allowed = printParts(scope, { staff, mode, duty });
  const wanted = new Set(String(value || "").split(",").map((item) => item.trim().toLowerCase()).filter(Boolean));
  // „none“: bewusst alles abgewählt - dann bleibt es leer, statt wieder die Vorgabe zu zeigen.
  if (wanted.has("none")) return [];
  if (mode === "pure" && wanted.has("baum")) wanted.add("tabelle");
  const picked = allowed.filter((part) => wanted.has(part.key)).map((part) => part.key);
  if (picked.length) return picked;
  // Ohne Auswahl: alles, was öffentlich ist - Liste und Dienstplan nur auf Wunsch, die Rangliste eines K.-o. auch.
  return allowed.filter((part) => !part.staff && !part.duty && !(part.key === "tabelle" && mode === "none")).map((part) => part.key);
}

/** „Stand 30.10. 19:12“ - Datum dazu, weil am Vorabend gedruckt wird. */
export function stampText(now = Date.now()) {
  return `Stand ${formatWhen(now, { relative: false })}`;
}

// ------------------------------------------------------------------------------------------------------------- Baum

/** Maße im Baum: Abschnitts-Titel, Rundenkopf, Spalten-Abstand, kleinste Spaltenbreite, Karte (Kopf, Zeile, Rand). */
export const TREE = { blockTitle: 8, columnTitle: 7, columnGap: 6, minColumnWidth: 58, cardHead: 4.5, cardRow: 6, cardPad: 1, cardGap: 3, scoreCol: 9, noteCol: 6, smallLine: 3.2 };

/**
 * Höhe einer Karte: mit einer Zahl (Plätze) wie bisher je Platz eine Zeile; mit einer Karte so hoch, wie ihre Plätze
 * gerechnet sind (`slot.height`, siehe treeSlotFit) - ein langer Name macht nur seinen Platz höher (#2719).
 */
export function cardHeight(matchOrCount) {
  if (typeof matchOrCount === "number") return TREE.cardHead + Math.max(1, matchOrCount) * TREE.cardRow + TREE.cardPad;
  const slots = matchOrCount?.slots || [];
  const rows = slots.length ? slots.reduce((sum, slot) => sum + (slot.height ?? TREE.cardRow), 0) : TREE.cardRow;
  return TREE.cardHead + rows + TREE.cardPad;
}

/** Breite einer Spalte im Baum. */
export function treeColumnWidth(orientation = "landscape") {
  const max = treeColumns(orientation);
  return (sheetBody(orientation).width - (max - 1) * TREE.columnGap) / max;
}

// Echte Messung (#2719, QA): Großbuchstaben und fette Sieger sind breiter, als eine Schätzung je Zeichen annimmt. Im Browser
// misst ein Canvas mit der Druckschrift (Outfit, wie .tls-paper-sheet); PrintPage rechnet neu, sobald die Schrift geladen
// ist. Ohne Canvas (Tests, Server) schätzt estimateTextWidth vorsichtig.
const PRINT_FONT = `Outfit, "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif`;
const PX_MM = 25.4 / 96;
let measureCanvas;

function measureContext() {
  if (measureCanvas !== undefined) return measureCanvas;
  measureCanvas = null;
  if (typeof document === "undefined" || /jsdom/i.test(globalThis.navigator?.userAgent || "")) return measureCanvas;
  try {
    measureCanvas = document.createElement("canvas").getContext("2d") || null;
  } catch {
    measureCanvas = null;
  }
  return measureCanvas;
}

/** Breite eines Textes in Millimetern in der Druckschrift - `null`, wenn es nichts zum Messen gibt. */
export function textWidthMm(text, { pt = 9, weight = 400, italic = false } = {}) {
  const context = measureContext();
  if (!context) return null;
  context.font = `${italic ? "italic " : ""}${weight} ${pt}pt ${PRINT_FONT}`;
  return context.measureText(String(text)).width * PX_MM;
}

/**
 * Breite ohne Messung (Tests, Server): Breiten der Druckschrift Outfit, je Gruppe aufgerundet - Großbuchstaben und Ziffern
 * 0,88 em (die Zählung der Listen nimmt für sie nur 0,61 em), M, W, @, % 1 em, Kleinbuchstaben 0,6 em, fett 5 % breiter.
 * Lieber eine Zeile zu viel als ein abgeschnittener Name (QA zu #2719).
 */
export function estimateTextWidth(text, { pt = 9, weight = 400 } = {}) {
  let em = 0;
  for (const char of Array.from(String(text || ""))) {
    if (FULL_WIDTH.test(char)) em += 1.05;
    else if (WIDE_LATIN.test(char)) em += 1;
    else if (/\s/u.test(char)) em += 0.25;
    else if (/[\p{Lu}\p{N}]/u.test(char)) em += 0.88;
    else em += 0.6;
  }
  return em * pt * (25.4 / 72) * (weight >= 700 ? 1.05 : 1);
}

const widthOf = (text, style) => textWidthMm(text, style) ?? estimateTextWidth(text, style);

/** Zeilen nach Breite, umbrochen wie im Browser (nach Wörtern, ein zu langes Wort mitten drin) - gemessen, sonst geschätzt. */
export function measuredLines(text, widthMm, style = {}) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  if (!words.length) return 1;
  const space = widthOf(" ", style);
  let lines = 1;
  let used = 0;
  for (const word of words) {
    const width = widthOf(word, style);
    if (used && used + space + width <= widthMm) {
      used += space + width;
      continue;
    }
    if (used) lines += 1;
    lines += Math.max(1, Math.ceil(width / widthMm)) - 1;
    used = width > widthMm ? width % widthMm || widthMm : width;
  }
  return lines;
}

/**
 * Wie ein Name in seinen Platz passt (#2719): in einer Zeile wie bisher; sonst eine Stufe kleiner; passt er auch so nicht,
 * bricht er um und der Platz wird um eine kleine Zeile je Umbruch höher. Nie „…“. Gemessen in der Schrift des Platzes (Sieger
 * fett, offene Plätze kursiv und kleiner), mit etwas Luft; ohne Canvas vorsichtig geschätzt (estimateTextWidth).
 */
export function treeSlotFit(slot, orientation = "landscape") {
  const width = treeColumnWidth(orientation) - TREE.scoreCol - (slot?.note ? TREE.noteCol : 0);
  const label = String(slot?.label || "");
  const pending = slot?.kind && slot.kind !== "player";
  const style = { pt: pending ? 8 : 9, weight: slot?.winner ? 800 : 400, italic: Boolean(pending) };
  // Platz für den Namen: ohne Innenabstand (2 × 1,5 mm), 3 % und ein halber Millimeter Luft für Rundungen der Schrift.
  const room = (width - 3) * 0.97 - 0.5;
  if (measuredLines(label, room, style) <= 1) return { fit: undefined, height: TREE.cardRow };
  const lines = measuredLines(label, room, { ...style, pt: 7.5 });
  return { fit: "small", height: TREE.cardRow + (lines - 1) * TREE.smallLine };
}

/** Rundenname über der Spalte: lang eine Stufe kleiner und in zwei Zeilen (der Kopf ist dafür hoch genug). */
export function treeTitleFit(title, orientation = "landscape") {
  const room = (treeColumnWidth(orientation) - 10) * 0.97;
  return measuredLines(title, room, { pt: 8.5, weight: 800 }) > 1 ? "small" : undefined;
}

/** Wie viele Spalten (Runden) nebeneinander passen. */
export function treeColumns(orientation = "landscape") {
  const { width } = sheetBody(orientation);
  return Math.max(1, Math.floor((width + TREE.columnGap) / (TREE.minColumnWidth + TREE.columnGap)));
}

/** Wie hoch eine Spalte für Karten sein darf. */
export function treeColumnCapacity(orientation = "landscape") {
  return sheetBody(orientation).height - TREE.blockTitle - TREE.columnTitle;
}

/** Höhe einer Spalte mit diesen Karten (inklusive Mindestabstand). */
export function columnHeight(matches) {
  if (!matches.length) return 0;
  return matches.reduce((sum, match) => sum + cardHeight(match), 0) + (matches.length - 1) * TREE.cardGap;
}

const SECTION_ORDER = { main: 0, group: 1, loser: 2, grand_final: 3, bronze: 4 };

function scoreOf(match, registrationId) {
  const row = (match.results || []).find((result) => result?.registration_id && result.registration_id === registrationId);
  if (!row) return "";
  if (row.score != null && row.score !== "" && Number.isFinite(Number(row.score))) return String(row.score);
  if (row.rank != null && Number(row.rank) > 0 && (match.slots || []).length > 2) return `${row.rank}.`;
  return "";
}

/** Nicht erschienen (#1823): als Wertung im Ergebnis - oder im offenen Lauf markiert. Auf Papier kurz „n. e.“. */
function noShowNote(match, registrationId) {
  if (!registrationId) return "";
  const row = (match.results || []).find((result) => result?.registration_id === registrationId);
  return row?.forfeit || markedNoShow(match, registrationId) ? "n. e." : "";
}

function winnerIdOf(match) {
  if (match.winner_id) return match.winner_id;
  const first = (match.results || []).filter((row) => Number(row?.rank) === 1);
  return first.length === 1 ? first[0].registration_id : null;
}

/** Eine Karte für Papier: Kürzel, Zeit, Station und die Plätze mit Namen - oder wer kommt („Sieger aus A“). */
export function printMatch(match, regMap, findMatch) {
  const done = isDone(match);
  const winnerId = done ? winnerIdOf(match) : null;
  const slots = [...(match.slots || [])].sort((a, b) => Number(a.slot ?? a.position ?? 0) - Number(b.slot ?? b.position ?? 0));
  const nameOf = (id) => {
    const reg = regMap.get(id);
    return reg ? (reg.display_name || reg.user?.display_name || reg.ingame_name || "-") : "";
  };
  return {
    id: match.id,
    key: String(match.match_key || ""),
    time: match.scheduled_at && !done ? formatClock(match.scheduled_at) : "",
    forecast: Boolean((match.is_preview || match.schedule_forecast) && !done),
    station: stationText(match),
    done,
    cancelled: isCancelled(match),
    heat: slots.length > 2,
    slots: (slots.length ? slots : [{}, {}]).map((slot) => {
      const info = describeSlot(slot, nameOf, findMatch);
      const pending = info.kind === "pending" ? (treeSlotLabel(slot, findMatch) || info.label) : "";
      return {
        label: info.kind === "player" ? info.label : pending || info.label,
        kind: info.kind,
        score: done && slot.registration_id ? scoreOf(match, slot.registration_id) : "",
        note: noShowNote(match, slot.registration_id),
        winner: Boolean(winnerId && slot.registration_id === winnerId),
      };
    }),
  };
}

/** Eine Runde, die der Umbau ganz gestrichen hat, fällt weg - wie im Web-Baum. */
function droppedRound(list) {
  return list.length > 0 && list.every((match) => isCancelled(match) && match.result_meta?.source === "heat_rebuild");
}

/**
 * Die Abschnitte des Baums als Blöcke: je Phase und Abschnitt (Winner, Loser, Grand Final, Gruppe A …) die Runden als
 * Spalten mit Rundennamen wie im Web-Baum. Läufe (FFA) sind Karten mit mehr Plätzen, Gruppen Runden je Gruppe.
 */
export function bracketBlocks(bracket) {
  const matches = displayRoundLabels(bracket?.matches_v2 || []);
  const stages = [...(bracket?.stages || [])].sort((a, b) => Number(a?.number || 0) - Number(b?.number || 0));
  const regMap = new Map((bracket?.registrations || []).map((reg) => [reg.id, reg]));
  const finder = finderFor(matches);
  const stageIndex = new Map(stages.map((stage, index) => [stage.id, index]));
  const multi = stages.length > 1;
  const groups = new Map();
  for (const match of matches) {
    const stageId = match.stage_id || "__default";
    const section = String(match.section || "MAIN");
    const key = `${stageId}|${section}`;
    if (!groups.has(key)) groups.set(key, { key, stageId, section, rounds: new Map() });
    const round = Number(match.round) || 1;
    const rounds = groups.get(key).rounds;
    if (!rounds.has(round)) rounds.set(round, []);
    rounds.get(round).push(match);
  }
  const blocks = [];
  for (const group of groups.values()) {
    // Liga, Gruppen und Schweizer System sind kein Baum (#2121): ihre Spieltage stehen im Spielplan, der Stand im Teil
    // „Tabelle“ - als Baumspalten gedruckt waren sie nur eine lange Reihe Karten.
    if (isTableFormat([...group.rounds.values()].flat())) continue;
    const numbers = [...group.rounds.keys()].sort((a, b) => a - b);
    const sectionTitle = formatBracketSection(group.section);
    const stage = stages.find((item) => item.id === group.stageId);
    const columns = numbers
      .map((number) => group.rounds.get(number).sort((a, b) => Number(a.order || 0) - Number(b.order || 0)))
      .filter((list) => !droppedRound(list))
      .map((list) => {
        const title = roundName(list[0], Number(list[0].round) || 1);
        return { title: title.toLowerCase() === sectionTitle.toLowerCase() ? "" : title, matches: list.map((match) => printMatch(match, regMap, finder(match))) };
      });
    if (!columns.length) continue;
    blocks.push({
      key: group.key,
      kind: sectionKind(group.section),
      stageOrder: stageIndex.has(group.stageId) ? stageIndex.get(group.stageId) : 0,
      title: multi && stage?.name ? `${stage.name} · ${sectionTitle}` : sectionTitle,
      columns,
    });
  }
  return blocks.sort((a, b) => a.stageOrder - b.stageOrder || SECTION_ORDER[a.kind] - SECTION_ORDER[b.kind] || a.title.localeCompare(b.title, "de", { numeric: true }));
}

/**
 * Teilt Spalten in Bänder (übereinander liegende Seiten), damit jede Spalte in die Höhe passt. Jede Spalte gibt ihren
 * Anteil ab: Band b bekommt die Karten [b·n/B, (b+1)·n/B) - so bleibt der Baum lesbar (obere Hälfte, untere Hälfte).
 * Eine einzelne Karte, die allein zu hoch ist, wird nicht geteilt (`overflow`).
 */
/** Wie viele Plätze eine Karte höchstens haben darf, damit sie allein in eine Spalte passt. */
export function slotsPerCard(capacity) {
  return Math.max(1, Math.floor((capacity - TREE.cardHead - TREE.cardPad) / TREE.cardRow));
}

/**
 * Ein Lauf mit mehr Plätzen, als eine Spalte hoch ist (z. B. 64 in einem Lauf), wird in Teilkarten geteilt - die
 * Plätze gehen auf der nächsten Karte weiter („Teil 2/3“). Nie still abschneiden.
 */
export function splitTallCards(columns, capacity) {
  // Geteilt wird nach Höhe: ein Platz mit umbrochenem Namen ist höher (#2719).
  const room = capacity - TREE.cardHead - TREE.cardPad;
  return columns.map((column) => ({
    ...column,
    matches: column.matches.flatMap((match) => {
      if (cardHeight(match) <= capacity) return [match];
      const parts = [];
      let used = 0;
      for (const slot of match.slots) {
        const height = slot.height ?? TREE.cardRow;
        if (!parts.length || (used + height > room && parts[parts.length - 1].length)) {
          parts.push([]);
          used = 0;
        }
        parts[parts.length - 1].push(slot);
        used += height;
      }
      let from = 1;
      return parts.map((slots, index) => {
        const piece = { ...match, id: `${match.id}#${index + 1}`, piece: { index: index + 1, of: parts.length, from }, slots };
        from += slots.length;
        return piece;
      });
    }),
  }));
}

export function splitBands(columns, capacity) {
  const most = Math.max(1, ...columns.map((column) => column.matches.length));
  const slice = (bands) => Array.from({ length: bands }, (_, band) => columns.map((column) => {
    const n = column.matches.length;
    // Aufgerundet: eine Spalte mit wenigen Spielen (Finale) steht schon auf der ersten Seite, nicht erst auf der letzten.
    return { ...column, matches: column.matches.slice(Math.ceil((band * n) / bands), Math.ceil(((band + 1) * n) / bands)) };
  }));
  for (let bands = 1; bands <= most; bands += 1) {
    const sliced = slice(bands);
    if (sliced.every((band) => band.every((column) => columnHeight(column.matches) <= capacity))) return { bands: sliced, overflow: false };
  }
  return { bands: slice(most), overflow: true };
}

/**
 * Die Seiten des Baums: Spalten in Gruppen zu so vielen, wie nebeneinander passen; jede Gruppe in Bänder, bis alles in
 * die Höhe passt. Jede Seite trägt die Rundennamen ihrer Spalten (wiederholt, mit „Fortsetzung“). Kleine Abschnitte
 * (Grand Final, Spiel um Platz 3) rücken neben den vorigen, wenn Platz ist.
 */
export function bracketPages(bracket, { orientation = PRINT_DEFAULTS.treeOrientation } = {}) {
  const maxColumns = treeColumns(orientation);
  const capacity = treeColumnCapacity(orientation);
  const pages = [];
  for (const block of bracketBlocks(bracket)) {
    const chunks = [];
    for (let start = 0; start < block.columns.length; start += maxColumns) chunks.push(block.columns.slice(start, start + maxColumns));
    const parts = [];
    for (const plain of chunks) {
      // Jeder Platz weiß, wie hoch er ist und ob sein Name eine Stufe kleiner steht (#2719).
      const chunk = plain.map((column) => ({
        ...column,
        titleFit: treeTitleFit(column.title || block.title, orientation),
        matches: column.matches.map((match) => ({ ...match, slots: match.slots.map((slot) => ({ ...slot, ...treeSlotFit(slot, orientation) })) })),
      }));
      const { bands, overflow } = splitBands(splitTallCards(chunk, capacity), capacity);
      // Je Spalte: auf wie vielen Seiten sie Spiele hat. Nur dort steht ihr Kopf - mit „1/2“, „2/2“ nur, wenn es mehrere
      // sind. Eine Seite zeigt keine leere Spalte.
      const spread = chunk.map((_, index) => bands.filter((band) => band[index].matches.length).length);
      const seen = chunk.map(() => 0);
      bands.forEach((band) => {
        const columns = band.flatMap((column, index) => {
          if (!column.matches.length) return [];
          seen[index] += 1;
          return [{ ...column, continued: spread[index] > 1 ? { band: seen[index], of: spread[index] } : null }];
        });
        if (columns.length) parts.push({ columns, overflow });
      });
    }
    parts.forEach((part, index) => {
      const piece = { key: `${block.key}#${index}`, title: block.title, kind: block.kind, part: parts.length > 1 ? { index: index + 1, of: parts.length } : null, columns: part.columns, overflow: part.overflow };
      const last = pages[pages.length - 1];
      const used = last ? last.blocks.reduce((sum, item) => sum + item.columns.length, 0) : 0;
      const fitsBeside = last && parts.length === 1 && last.blocks.every((item) => !item.part || item.part.index === item.part.of)
        && used + piece.columns.length <= maxColumns;
      if (fitsBeside) last.blocks.push(piece);
      else pages.push({ kind: "baum", orientation, blocks: [piece] });
    });
  }
  return pages;
}

// --------------------------------------------------------------------------------------------------- Listen allgemein

/**
 * Verteilt Abschnitte mit Zeilen auf Seiten. Jede Seite beginnt mit dem Tabellenkopf (`tableHead`); ein Abschnitt
 * beginnt nur, wenn sein Kopf und mindestens eine Zeile noch Platz haben, und geht auf der nächsten Seite mit
 * „Fortsetzung“ weiter. `rowHeight(row)` sagt die Höhe einer Zeile.
 */
export function paginate(sections, { capacity, tableHead = 0, sectionHead = 0, rowHeight = () => 8 }) {
  const pages = [];
  let page = null;
  let left = 0;
  const open = () => {
    page = { sections: [] };
    pages.push(page);
    left = capacity - tableHead;
  };
  for (const section of sections) {
    const rows = section.rows || [];
    let current = null;
    let seen = false;
    for (const row of rows) {
      const height = rowHeight(row);
      if (!page || left < (current ? height : sectionHead + height)) {
        open();
        current = null;
      }
      if (!current) {
        current = { key: section.key, title: section.title, note: section.note || "", continued: seen, rows: [] };
        page.sections.push(current);
        left -= sectionHead;
        seen = true;
      }
      current.rows.push(row);
      left -= height;
    }
    if (!rows.length && section.keepEmpty) {
      const height = sectionHead + rowHeight(null);
      if (!page || left < height) open();
      page.sections.push({ key: section.key, title: section.title, note: section.note || "", continued: false, rows: [], empty: true });
      left -= height;
    }
  }
  return pages;
}

export function listCapacity(orientation = PRINT_DEFAULTS.listOrientation) {
  return sheetBody(orientation).height;
}

// -------------------------------------------------------------------------------------------------------- Spielplan

export const SCHEDULE = { tableHead: 8, sectionHead: 9, linePerSide: 5, rowPad: 2, minRow: 8, timeCol: 19, stationCol: 32, roundCol: 34, resultCol: 24, scoreBox: 10 };

// Nichts abschneiden (#2719): Namen und Texte in den Listen brechen um. Jede Zeile ist so hoch wie gewohnt und wächst um eine
// Textzeile (PRINT_LINE) je Umbruch in ihrer längsten Zelle - gerechnet wie beim Dienstplan (lineCount), eher großzügig.
const PRINT_LINE = 4.2;
const extraLines = (...cells) => Math.max(0, ...cells.map(([text, width]) => lineCount(text, width) - 1));

/** Breite der Teilnehmer-Spalte im Spielplan. */
export function scheduleSidesWidth(orientation = PRINT_DEFAULTS.listOrientation) {
  return sheetBody(orientation).width - SCHEDULE.timeCol - SCHEDULE.stationCol - SCHEDULE.roundCol - SCHEDULE.resultCol;
}

function scheduleSideText(side) {
  return `${side.label || ""}${side.score ? ` (${side.score})` : ""}`;
}

/** Höhe eines Platzes in einem Lauf: eine Zeile, lange Namen umbrochen. */
export function scheduleSideHeight(side, orientation = PRINT_DEFAULTS.listOrientation) {
  return SCHEDULE.linePerSide + (lineCount(side?.label, scheduleSidesWidth(orientation) - SCHEDULE.scoreBox) - 1) * PRINT_LINE;
}

function scheduleMeta(row) {
  return [row.group, row.heat ? `Lauf ${row.key}` : `Spiel ${row.key}`, row.piece ? `Teil ${row.piece.index}/${row.piece.of}` : ""].filter(Boolean).join(" · ");
}

export function scheduleRowHeight(row, orientation = PRINT_DEFAULTS.listOrientation) {
  if (!row) return SCHEDULE.minRow;
  const cells = extraLines([row.station, SCHEDULE.stationCol], [row.round, SCHEDULE.roundCol], [scheduleMeta(row), SCHEDULE.roundCol]) * PRINT_LINE;
  if (row.heat) {
    const sides = row.sides.reduce((sum, side) => sum + scheduleSideHeight(side, orientation), 0);
    return Math.max(SCHEDULE.minRow, SCHEDULE.rowPad + sides, SCHEDULE.minRow + cells);
  }
  const sides = extraLines([row.sides.map(scheduleSideText).join(" – "), scheduleSidesWidth(orientation)]) * PRINT_LINE;
  return SCHEDULE.minRow + Math.max(cells, sides);
}

function scheduleRow(entry) {
  const sides = entry.sides.map((side) => ({ label: side.label, known: side.known, score: side.score == null ? "" : String(side.score), winner: side.winner }));
  return {
    id: entry.id,
    time: entry.scheduledAt ? formatClock(entry.scheduledAt) : "",
    forecast: entry.forecast,
    station: entry.stationLabel,
    round: entry.roundLabel,
    group: entry.groupLabel,
    key: String(entry.match?.match_key || ""),
    heat: sides.length > 2,
    sides,
    done: entry.tone === "done",
    cancelled: entry.tone === "cancelled",
  };
}

/** Der Spielplan als Abschnitte: nach Zeit (je Tag) oder je Station; Rundennamen wie im Baum. */
export function scheduleSections(bracket, { order = PRINT_DEFAULTS.scheduleOrder } = {}) {
  const named = { ...(bracket || {}), matches_v2: displayRoundLabels(bracket?.matches_v2 || []) };
  const entries = scheduleEntries(named).filter((entry) => entry.tone !== "cancelled");
  if (order === "station") {
    return groupByStation(entries).map((group) => ({ key: `s-${group.key}`, title: group.label, rows: group.entries.map(scheduleRow) }));
  }
  const timed = [...entries].sort((a, b) => {
    if (a.scheduledAt && b.scheduledAt && a.scheduledAt !== b.scheduledAt) return a.scheduledAt < b.scheduledAt ? -1 : 1;
    if (!a.scheduledAt !== !b.scheduledAt) return a.scheduledAt ? -1 : 1;
    return a.round - b.round || a.order - b.order;
  });
  const sections = new Map();
  for (const entry of timed) {
    const key = entry.scheduledAt ? formatWhen(entry.scheduledAt, { time: false, relative: false }) : "Ohne Termin";
    if (!sections.has(key)) sections.set(key, { key: `d-${key}`, title: key, rows: [] });
    sections.get(key).rows.push(scheduleRow(entry));
  }
  return [...sections.values()];
}

/** Ein Lauf mit mehr Plätzen, als auf eine Seite passen, geht in Teilzeilen weiter („Teil 2/2“) - nie abgeschnitten. Lange
 * Namen brechen um und machen ihren Platz höher - geteilt wird nach Höhe, nicht nach Zahl. */
export function splitTallRows(rows, capacity, orientation = PRINT_DEFAULTS.listOrientation) {
  const room = capacity - SCHEDULE.tableHead - SCHEDULE.sectionHead - SCHEDULE.rowPad;
  return rows.flatMap((row) => {
    if (!row.heat) return [row];
    const parts = [];
    let used = 0;
    for (const side of row.sides) {
      const height = scheduleSideHeight(side, orientation);
      if (!parts.length || (used + height > room && parts[parts.length - 1].length)) {
        parts.push([]);
        used = 0;
      }
      parts[parts.length - 1].push(side);
      used += height;
    }
    if (parts.length <= 1) return [row];
    return parts.map((sides, index) => ({ ...row, id: `${row.id}#${index + 1}`, piece: { index: index + 1, of: parts.length }, sides }));
  });
}

export function schedulePages(bracket, { orientation = PRINT_DEFAULTS.listOrientation, order = PRINT_DEFAULTS.scheduleOrder } = {}) {
  const capacity = listCapacity(orientation);
  const sections = scheduleSections(bracket, { order }).map((section) => ({
    ...section, rows: splitTallRows(section.rows, capacity, orientation).map((row) => ({ ...row, height: scheduleRowHeight(row, orientation) })),
  }));
  return paginate(sections, {
    capacity: listCapacity(orientation), tableHead: SCHEDULE.tableHead, sectionHead: SCHEDULE.sectionHead, rowHeight: (row) => row?.height ?? SCHEDULE.minRow,
  }).map((page) => ({ ...page, kind: "spielplan", orientation }));
}

// ------------------------------------------------------------------------------------------------- Tabelle (#2121)

export const STANDINGS = { tableHead: 8, sectionHead: 9, row: 7, rankCol: 12 };

/** Breite einer Zahlen-Spalte der Tabelle - schmaler, wenn es viele sind. */
export function standingsNumberCol(count) {
  return count > 4 ? 13 : 20;
}

/** Höhe einer Zeile der Tabelle: lange Namen brechen um (#2719). */
export function standingsRowHeight(row, columns = 0, orientation = PRINT_DEFAULTS.listOrientation) {
  if (!row) return STANDINGS.row;
  const width = sheetBody(orientation).width - STANDINGS.rankCol - columns * standingsNumberCol(columns);
  return STANDINGS.row + extraLines([row.name, width]) * PRINT_LINE;
}

/**
 * Die Tabelle (bzw. Rangliste) für Papier: je Gruppe ein Abschnitt mit Namen, sonst einer ohne Kopf. Spalten wie auf der
 * Website (lib/standingsTable), ohne die Form. `heats`: das Turnier spielt in Läufen (FFA).
 */
const EXIT_SUFFIX = { withdrawn: "ausgetreten", disqualified: "disqualifiziert" };
// Schweizer System (#1559): weiter oder raus nach der Abschlussregel - dieselben Wörter wie Website, TV und PDF.
const SWISS_STATUS_SUFFIX = { advanced: "weiter", eliminated: "ausgeschieden", tied: "Gleichstand an der Grenze" };

export function standingsSections(standings, { heats = false } = {}) {
  return standingSections(standings)
    .filter((section) => section.rows.length)
    .map((section) => {
      const columns = (STANDING_COLUMNS[tableKind(section.rows, { heats })] || STANDING_COLUMNS.league).filter((column) => column.key !== "form");
      return {
        key: section.key,
        title: section.label,
        heads: columns.map((column) => ({ key: column.key, label: column.label, title: column.title })),
        rows: section.rows.map((row, index) => ({
          id: row.registration_id || `${section.key}-${index}`,
          rank: row.rank ?? "",
          // Tabellenende der Liga-Staffel (E.1, #1625): wer ausschied, steht mit dem Grund da.
          // Punktabzug (E.3): steht wie auf der Website an der Zeile - die Höhe, nicht der Grund.
          // Nachmeldung (#2422): „Nachgemeldet ab Woche X“ wie auf der Website - erklärt die kleinere Spielzahl.
          name: `${row.display_name || "Teilnehmer"}${EXIT_SUFFIX[row.exit?.kind] ? ` (${EXIT_SUFFIX[row.exit.kind]})` : ""}${SWISS_STATUS_SUFFIX[row.swiss_status] ? ` (${SWISS_STATUS_SUFFIX[row.swiss_status]})` : ""}${deductionText(row) ? ` (${deductionText(row)})` : ""}${lateEntryText(row) ? ` (${lateEntryText(row)})` : ""}`,
          cells: columns.map((column) => String(standingCell(column, row))),
        })),
      };
    });
}

export function standingsPages(standings, { orientation = PRINT_DEFAULTS.listOrientation, heats = false } = {}) {
  const sections = standingsSections(standings, { heats });
  const grouped = sections.some((section) => section.title);
  // Die Spalten kommen vom ersten Abschnitt mit Zeilen (wie in PrintSheets) - danach richtet sich die Breite des Namens.
  const columns = sections[0]?.heads.length || 0;
  return paginate(sections.map((section) => ({
    ...section, rows: section.rows.map((row) => ({ ...row, heads: section.heads, height: standingsRowHeight(row, columns, orientation) })),
  })), {
    capacity: listCapacity(orientation), tableHead: STANDINGS.tableHead, sectionHead: grouped ? STANDINGS.sectionHead : 0, rowHeight: (row) => row?.height ?? STANDINGS.row,
  }).map((page) => ({ ...page, kind: "tabelle", orientation }));
}

// ------------------------------------------------------------------------------------------------- Check-in-Liste

export const CHECKIN = { tableHead: 8, sectionHead: 9, row: 8, boxCol: 9, numberCol: 9, seedCol: 16, extraCol: 28, noteCol: 40 };

/** Höhe einer Zeile der Check-in-Liste: Name samt Zusatz und Begleitung brechen um (#2719). */
export function checkinRowHeight(row, orientation = PRINT_DEFAULTS.listOrientation) {
  if (!row) return CHECKIN.row;
  const width = sheetBody(orientation).width - CHECKIN.boxCol - CHECKIN.numberCol - CHECKIN.seedCol - CHECKIN.extraCol - CHECKIN.noteCol;
  return CHECKIN.row + extraLines([`${row.name}${row.detail ? ` · ${row.detail}` : ""}`, width], [row.extra, CHECKIN.extraCol]) * PRINT_LINE;
}

/** Turnier: Antwort von GET /api/tournaments/:id/print/checkin. */
export function tournamentCheckinSections(list) {
  const row = (item, index) => ({
    id: item.id, number: index + 1, name: item.name, detail: [item.ingame_name, item.team_tag ? `[${item.team_tag}]` : "", item.member_count ? `${item.member_count} Spieler` : ""].filter(Boolean).join(" · "),
    seed: item.seed ? String(item.seed) : "", checked: Boolean(item.checked_in), extra: "",
  });
  return [
    { key: "erwartet", title: "Erwartet", note: `${list?.counts?.checked_in || 0} von ${list?.counts?.expected || 0} schon da`, rows: (list?.expected || []).map(row), keepEmpty: true },
    ...((list?.waitlist || []).length ? [{ key: "warteliste", title: "Warteliste", note: "in Reihenfolge der Anmeldung", rows: list.waitlist.map(row) }] : []),
  ];
}

/** Event: Antwort von GET /api/events/:slug/lead?filter=all - mit Begleitpersonen. */
export function eventCheckinSections(lead) {
  const rows = lead?.registrations || [];
  const companions = (item) => {
    const count = Number(item.companion_count) || 0;
    return count ? `+${count} Begleitung` : "";
  };
  const row = (item, index) => ({ id: item.id, number: index + 1, name: item.display_name || "Teilnehmer", detail: "", seed: "", checked: item.status === "checked_in", extra: companions(item) });
  const expected = rows.filter((item) => item.status === "registered" || item.status === "checked_in");
  const waitlist = rows.filter((item) => item.status === "waitlist");
  const here = expected.filter((item) => item.status === "checked_in").length;
  return [
    { key: "erwartet", title: "Erwartet", note: `${here} von ${expected.length} schon da`, rows: expected.map(row), keepEmpty: true },
    ...(waitlist.length ? [{ key: "warteliste", title: "Warteliste", note: "in Reihenfolge der Anmeldung", rows: waitlist.map(row) }] : []),
  ];
}

export function checkinPages(sections, { orientation = PRINT_DEFAULTS.listOrientation } = {}) {
  const sized = sections.map((section) => ({ ...section, rows: (section.rows || []).map((row) => ({ ...row, height: checkinRowHeight(row, orientation) })) }));
  return paginate(sized, { capacity: listCapacity(orientation), tableHead: CHECKIN.tableHead, sectionHead: CHECKIN.sectionHead, rowHeight: (row) => row?.height ?? CHECKIN.row })
    .map((page) => ({ ...page, kind: "liste", orientation }));
}

// ------------------------------------------------------------------------------------------------------ Tagesplan

export const DAYPLAN = { tableHead: 8, sectionHead: 9, row: 9, timeCol: 26, kindCol: 20, hintCol: 40, noteCol: 36 };

/** Höhe einer Zeile des Tagesplans: Programmpunkt und Hinweis brechen um (#2719). */
export function dayPlanRowHeight(row, orientation = PRINT_DEFAULTS.listOrientation) {
  if (!row) return DAYPLAN.row;
  const width = sheetBody(orientation).width - DAYPLAN.timeCol - DAYPLAN.kindCol - DAYPLAN.hintCol - DAYPLAN.noteCol;
  return DAYPLAN.row + extraLines([row.title, width], [row.note, DAYPLAN.hintCol]) * PRINT_LINE;
}

function clock(time) {
  return formatClock(time);
}

/** Der Tagesplan je Tag: Einlass, Turniere und Fast Laps mit Zeit und Check-in - aus der Event-Antwort. */
export function dayPlanSections(event) {
  const items = planItems(event);
  const days = eventDays(event, items);
  return days.map((day) => {
    const own = items.filter((item) => (days.length > 1 ? dayIndexOf(days, item.from) === day.index : true));
    const rows = [];
    if (day.doorAt !== null && day.doorAt !== undefined) rows.push({ id: `door-${day.index}`, from: day.doorAt, time: clock(day.doorAt), title: "Einlass", kind: "", note: "" });
    for (const item of own) {
      const source = item.source || {};
      const checkIn = source.check_in_from ? `Check-in ab ${clock(source.check_in_from)}` : "";
      rows.push({
        id: item.id,
        from: item.from,
        time: item.to ? `${clock(item.from)}–${clock(item.to)}` : `ab ${clock(item.from)}`,
        title: item.title,
        kind: item.kind === "fastlap" ? "Fast Lap" : "Turnier",
        note: checkIn,
      });
    }
    rows.sort((a, b) => a.from - b.from);
    const weekday = formatWhen(day.startAt, { time: false, relative: false });
    return {
      key: `tag-${day.index}`,
      title: days.length > 1 ? `Tag ${day.index + 1} von ${days.length} · ${weekday}` : weekday,
      note: `${clock(day.startAt)}–${clock(day.endAt)}`,
      rows,
      keepEmpty: true,
    };
  });
}

export function dayPlanPages(event, { orientation = PRINT_DEFAULTS.listOrientation } = {}) {
  const sections = dayPlanSections(event).map((section) => ({ ...section, rows: section.rows.map((row) => ({ ...row, height: dayPlanRowHeight(row, orientation) })) }));
  return paginate(sections, { capacity: listCapacity(orientation), tableHead: DAYPLAN.tableHead, sectionHead: DAYPLAN.sectionHead, rowHeight: (row) => row?.height ?? DAYPLAN.row })
    .map((page) => ({ ...page, kind: "tagesplan", orientation }));
}

// ------------------------------------------------------------------------------------------------------ Dienstplan

/**
 * Dienstplan auf Papier (#2635, Stufe 2): je Bereich (jeder Bereich auf eigenen Seiten - zum Aushängen an der Station) oder je Tag
 * (alle Bereiche des Tages). Je Dienst eine Zeile mit Zeit, Name, den Pausen der Person darin und Platz für eine Notiz; eine Pause
 * ohne Dienst steht für sich. Namen und lange Zeilen brechen um - die Höhe jeder Zeile wird aus der Länge gerechnet, damit nichts
 * über den Rand läuft und nichts mit „…“ endet. Telefon nur, wenn der Server es geliefert hat (Häkchen).
 */
export const DUTYPLAN = { tableHead: 8, line: 4.2, pad: 3, minRow: 8, sectionPad: 4, minSection: 9, charMm: 1.95, timeCol: 32, pauseCol: 38, noteCol: 30 };

// Breite eines Zeichens in „Durchschnittszeichen“ (#2719): breite Buchstaben und Zeichen (M, W, @ …) etwa anderthalb,
// chinesische, japanische und koreanische Schrift, Vollbreite und Emoji etwa zwei - sonst fehlten unten Zeilen im Ausdruck.
const WIDE_LATIN = /[MWmw@%ÆŒæœ]/u;
const FULL_WIDTH = /[\u1100-\u115F\u2E80-\uA4CF\uAC00-\uD7A3\uF900-\uFAFF\uFE30-\uFE4F\uFF00-\uFF60\uFFE0-\uFFE6\u{1F300}-\u{1FAFF}]/u;

function charUnits(char) {
  if (FULL_WIDTH.test(char)) return 2;
  return WIDE_LATIN.test(char) ? 1.5 : 1;
}

/** Zeilen eines Textes in einer Spalte: nach Wörtern umbrochen wie im Browser, ein zu langes Wort bricht mitten drin. */
function lineCount(text, widthMm) {
  const perLine = Math.max(6, Math.floor((widthMm - 3) / DUTYPLAN.charMm));
  const linesOf = (part) => {
    let lines = 1;
    let used = 0;
    for (const word of part.split(/\s+/).filter(Boolean)) {
      const width = Array.from(word).reduce((sum, char) => sum + charUnits(char), 0);
      if (used && used + 1 + width <= perLine) {
        used += 1 + width;
        continue;
      }
      if (used) lines += 1;
      lines += Math.ceil(width / perLine) - 1;
      used = width % perLine || perLine;
    }
    return lines;
  };
  return Math.max(1, String(text || "").split("\n").reduce((sum, part) => sum + linesOf(part), 0));
}

/** Breite der Namensspalte - der Rest neben Zeit, Pause und Notiz. */
export function dutyNameWidth(orientation = PRINT_DEFAULTS.listOrientation) {
  return sheetBody(orientation).width - DUTYPLAN.timeCol - DUTYPLAN.pauseCol - DUTYPLAN.noteCol;
}

export function dutyRowHeight(row, orientation = PRINT_DEFAULTS.listOrientation) {
  if (!row) return DUTYPLAN.minRow;
  const lines = Math.max(lineCount(row.name, dutyNameWidth(orientation)), lineCount(row.pause, DUTYPLAN.pauseCol), lineCount(row.time, DUTYPLAN.timeCol));
  return Math.max(DUTYPLAN.minRow, DUTYPLAN.pad + lines * DUTYPLAN.line);
}

export function dutySectionHeight(section, orientation = PRINT_DEFAULTS.listOrientation) {
  const text = `${section.title}${section.note ? `  ${section.note}` : ""}`;
  return Math.max(DUTYPLAN.minSection, DUTYPLAN.sectionPad + lineCount(text, sheetBody(orientation).width) * DUTYPLAN.line);
}

function clockRange(startAt, endAt) {
  const next = viennaDay(endAt) !== viennaDay(startAt) && formatClock(endAt) !== "00:00";
  return `${formatClock(startAt)}–${formatClock(endAt)}${next ? " (+1)" : ""}`;
}

function areaNote(area) {
  const spot = [area.location, area.place].filter(Boolean).join(" · ");
  const contact = area.contact_name ? `Ansprechperson ${area.contact_name}${area.contact_phone ? `, ${area.contact_phone}` : ""}` : "";
  return [spot, contact].filter(Boolean).join(" · ");
}

/** Die Zeilen eines Bereichs an einem Tag: Dienste mit den Pausen der Person darin, Pausen ohne Dienst für sich - nach Beginn. */
export function dutyRows(blocks = [], areaId, date) {
  const here = blocks.filter((block) => block.area_id === areaId && block.event_day === date);
  const duties = here.filter((block) => block.kind !== "break");
  const breaks = blocks.filter((block) => block.kind === "break" && block.event_day === date);
  const used = new Set();
  const rows = duties.map((duty) => {
    const inside = breaks.filter((pause) => pause.user_id === duty.user_id && Date.parse(pause.start_at) >= Date.parse(duty.start_at)
      && Date.parse(pause.start_at) < Date.parse(duty.end_at)).sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at));
    inside.forEach((pause) => used.add(pause.id));
    return { id: duty.id, from: Date.parse(duty.start_at), time: clockRange(duty.start_at, duty.end_at), name: duty.name,
      pause: inside.map((pause) => `Pause ${clockRange(pause.start_at, pause.end_at)}`).join("\n") };
  });
  const loose = here.filter((block) => block.kind === "break" && !used.has(block.id)).map((pause) => ({
    id: pause.id, from: Date.parse(pause.start_at), time: clockRange(pause.start_at, pause.end_at), name: pause.name, pause: "Pause" }));
  return [...rows, ...loose].sort((a, b) => a.from - b.from || String(a.name).localeCompare(String(b.name), "de"));
}

function dayTitle(day) {
  return `${dayLabel(day.date)}${day.title ? ` · ${day.title}` : ""}`;
}

/** Die Gruppen des Drucks (jede beginnt auf einer neuen Seite) mit ihren Abschnitten. `group`: „bereich“ oder „tag“. Je Bereich
 * steht Ort und Ansprechperson beim ersten Tag des Bereichs, je Tag bei jedem Bereich. */
export function dutyGroups(data, { group = "bereich" } = {}) {
  const areas = data?.areas || [];
  const blocks = data?.blocks || [];
  const known = new Set((data?.event?.days || []).map((day) => day.date));
  const extra = [...new Set(blocks.map((block) => block.event_day))].filter((date) => date && !known.has(date)).sort();
  const days = [...(data?.event?.days || []), ...extra.map((date) => ({ date, title: "" }))];
  if (group === "tag") {
    return days.map((day) => ({
      key: `tag-${day.date}`, kicker: `Dienstplan · ${dayTitle(day)}`,
      sections: areas.map((area) => ({ key: `${day.date}-${area.id}`, title: area.name, note: areaNote(area), rows: dutyRows(blocks, area.id, day.date) }))
        .filter((section) => section.rows.length),
    })).filter((entry) => entry.sections.length);
  }
  return areas.map((area) => {
    const sections = days.map((day) => ({ key: `${area.id}-${day.date}`, title: dayTitle(day), note: "", rows: dutyRows(blocks, area.id, day.date) }))
      .filter((section) => section.rows.length);
    if (sections.length) sections[0] = { ...sections[0], note: areaNote(area) };
    return { key: `bereich-${area.id}`, kicker: `Dienstplan · ${area.name}`, sections };
  }).filter((entry) => entry.sections.length);
}

/** Seiten wie `paginate`, aber mit eigener Höhe je Zeile und je Abschnittskopf (beides bricht um). */
function paginateDuty(sections, orientation) {
  const capacity = listCapacity(orientation);
  const pages = [];
  let page = null;
  let left = 0;
  const open = () => {
    page = { sections: [] };
    pages.push(page);
    left = capacity - DUTYPLAN.tableHead;
  };
  for (const section of sections) {
    let current = null;
    let seen = false;
    for (const row of section.rows) {
      const height = dutyRowHeight(row, orientation);
      const head = dutySectionHeight({ ...section, title: seen ? `${section.title} (Fortsetzung)` : section.title }, orientation);
      if (!page || left < (current ? height : head + height)) {
        open();
        current = null;
      }
      if (!current) {
        current = { key: section.key, title: section.title, note: section.note || "", continued: seen, rows: [], headHeight: head };
        page.sections.push(current);
        left -= head;
        seen = true;
      }
      current.rows.push({ ...row, height });
      left -= height;
    }
  }
  return pages;
}

export function dutyPrintPages(data, { orientation = PRINT_DEFAULTS.listOrientation, group = "bereich" } = {}) {
  if (group === "schicht") return dutyShiftPages(data, { orientation });
  return dutyGroups(data, { group }).flatMap((entry) => paginateDuty(entry.sections, orientation)
    .map((page) => ({ ...page, kind: "dienstplan", orientation, kicker: entry.kicker })));
}

// ------------------------------------------------------------------------------------------------ Schicht-Spalten (#2718)

/** Breite der Spalte „Bereich“ im Druck mit Schicht-Spalten (mm). */
export const DUTY_SHIFT_AREA_COL = 34;

/** Je Tag eine Tabelle Bereich × Schicht (#2718): in jeder Zelle die Namen der Eingeteilten (einer je Zeile), bei eigenen Zeiten des
 * Bereichs die Zeit darüber; „—“, wo die Schicht nicht gilt. Dienste mit freier Uhrzeit stehen in einer letzten Spalte „Freie Uhrzeit“ mit
 * Zeit. Ohne Schichten im Plan leer - dann bleibt der Druck je Bereich oder je Tag. */
export function dutyShiftGroups(data) {
  const defs = data?.shift_defs || [];
  const cells = data?.shift_cells || [];
  if (!defs.length || !cells.length) return [];
  const areas = data?.areas || [];
  const blocks = (data?.blocks || []).filter((block) => block.kind !== "break");
  const days = data?.event?.days || [];
  return days.map((day) => {
    const columns = defs.filter((def) => cells.some((cell) => cell.event_day === day.date && cell.shift_id === def.id));
    const loose = blocks.filter((block) => block.event_day === day.date && !block.shift_id);
    if (!columns.length && !loose.length) return null;
    const rows = areas.map((area) => {
      const values = columns.map((def) => {
        const cell = cells.find((row) => row.event_day === day.date && row.shift_id === def.id && row.area_id === area.id);
        if (!cell) return "—";
        const names = blocks.filter((block) => block.event_day === day.date && block.area_id === area.id && block.shift_id === def.id)
          .map((block) => block.name).sort((a, b) => String(a).localeCompare(String(b), "de"));
        return [cell.overridden ? `${cell.start}–${cell.end}` : "", ...names].filter(Boolean).join("\n");
      });
      const other = loose.filter((block) => block.area_id === area.id).sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at))
        .map((block) => `${clockRange(block.start_at, block.end_at)} ${block.name}`);
      return { id: area.id, area: area.name, cells: loose.length ? [...values, other.join("\n")] : values };
    }).filter((row) => row.cells.some((value) => value && value !== "—"));
    if (!rows.length) return null;
    const heads = [...columns.map((def) => `${def.name}\n${def.start}–${def.end}`), ...(loose.length ? ["Freie Uhrzeit"] : [])];
    return { key: `schicht-${day.date}`, kicker: `Dienstplan · ${dayTitle(day)}`, heads, rows };
  }).filter(Boolean);
}

function dutyShiftRowHeight(row, columnWidth) {
  const lines = Math.max(lineCount(row.area, DUTY_SHIFT_AREA_COL), ...row.cells.map((value) => lineCount(value, columnWidth)));
  return Math.max(DUTYPLAN.minRow, DUTYPLAN.pad + lines * DUTYPLAN.line);
}

export function dutyShiftPages(data, { orientation = PRINT_DEFAULTS.listOrientation } = {}) {
  const capacity = listCapacity(orientation);
  return dutyShiftGroups(data).flatMap((group) => {
    const columnWidth = (sheetBody(orientation).width - DUTY_SHIFT_AREA_COL) / Math.max(1, group.heads.length);
    const headHeight = Math.max(DUTYPLAN.tableHead, DUTYPLAN.pad + Math.max(...group.heads.map((head) => lineCount(head, columnWidth))) * DUTYPLAN.line);
    const pages = [];
    let page = null;
    let left = 0;
    for (const row of group.rows) {
      const height = dutyShiftRowHeight(row, columnWidth);
      if (!page || left < height) {
        page = { kind: "dienstplan", orientation, kicker: group.kicker, shiftHeads: group.heads, headHeight, rows: [], sections: [] };
        pages.push(page);
        left = capacity - headHeight;
      }
      page.rows.push({ ...row, height });
      left -= height;
    }
    return pages;
  });
}

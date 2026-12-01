// Schichten im Dienstplan (#2718): Rechnung fürs Web rund um das Schicht-Raster - dieselben Wörter wie der Server
// (backend/services/duty_shift_defs.py, duty_shift_wishes.py). Die Zeiten der Zellen rechnet der Server (`shift_cells`); hier wird nur
// sortiert, gruppiert und beschriftet.
import { COVERAGE, coverageText, rangeText } from "@/lib/dutyRoster";

export const WISH_ALL = "all";
export const WISH_CANNOT = "cannot";
export const WISH_NOTE_MAX = 200;

/** Die Ansicht des Plans: Uhrzeit-Raster oder Schicht-Raster - als Wort in der Adresse (`?ansicht=`). */
export const PLAN_MODES = [
  { key: "schichten", label: "Schichten" },
  { key: "uhrzeit", label: "Uhrzeit" },
];

/** Ohne Wahl: das Schicht-Raster, sobald das Event Schichten hat - sonst das Uhrzeit-Raster. */
export function planMode(value, view) {
  if (value === "uhrzeit" || value === "schichten") return value;
  return (view?.roster?.shift_defs || []).length ? "schichten" : "uhrzeit";
}

/** Die Schichten eines Tages in der Reihenfolge der Liste - nur die, die an diesem Tag gelten (irgendein Bereich hat eine Zelle). */
export function shiftsOfDay(view, date) {
  const used = new Set((view?.shift_cells || []).filter((cell) => cell.event_day === date).map((cell) => cell.shift_id));
  return (view?.roster?.shift_defs || []).filter((row) => used.has(row.id));
}

/** Die Zellen eines Tages: `${area_id}:${shift_id}` → Zelle. */
export function cellsOfDay(view, date) {
  return new Map((view?.shift_cells || []).filter((cell) => cell.event_day === date).map((cell) => [`${cell.area_id}:${cell.shift_id}`, cell]));
}

/** Gilt eine Schicht in diesem Bereich an diesem Tag - und mit welchen Zeiten? */
export function cellFor(view, areaId, date, shiftId) {
  return (view?.shift_cells || []).find((cell) => cell.area_id === areaId && cell.event_day === date && cell.shift_id === shiftId) || null;
}

/** Die Zeit einer Zelle wie im Raster: „08:00–13:00“, über Mitternacht „22:00–06:00 (So)“. */
export function cellClock(cell) {
  return cell ? rangeText(cell.start_at, cell.end_at) : "";
}

/** Die Besetzung einer Zelle wie ein Abschnitt im Uhrzeit-Raster: Zahl („2 von 3“) und Wort („passt“). */
export function cellStaffing(cell) {
  const segment = { count: cell?.count || 0, min: cell?.min || 0, want: cell?.want || 0, state: cell?.state || "free", staffed: cell?.state !== "free" };
  return { state: segment.state, number: coverageText(segment), word: COVERAGE[segment.state]?.word || "" };
}

/** Ein Satz für Vorlesehilfen: „Früh in Einlass, Sa 14. März 08:00–13:00: 2 eingeteilt, mindestens 3 – fehlt“. */
export function cellSentence(cell, { shift = "", area = "" } = {}) {
  const staffing = cellStaffing(cell);
  const who = `${cell?.count || 0} eingeteilt`;
  const target = cell?.state === "free" ? "ohne Vorgabe" : `mindestens ${cell?.min || 0}${cell?.want > cell?.min ? `, Wunsch ${cell.want}` : ""} – ${staffing.word}`;
  return `${shift} in ${area}, ${cellClock(cell)}: ${who}, ${target}`;
}

/** Die Wünsche eines Tages: Person → Zeile (`choice`, `choice_label`, `note`). */
export function wishesOfDay(view, date) {
  return new Map((view?.shift_wishes?.rows || []).filter((row) => row.event_day === date).map((row) => [row.user_id, row]));
}

/** Wie ein Wunsch zu dieser Schicht steht: `match` (genau diese oder ganzer Tag), `other` (eine andere Schicht), `cannot`, `open`
 * (eingeladen, noch keine Antwort) - oder `null`, wenn die Person nicht gefragt wurde. */
export function wishFit(wish, shiftId) {
  if (!wish) return null;
  if (!wish.choice) return "open";
  if (wish.choice === WISH_CANNOT) return "cannot";
  if (wish.choice === WISH_ALL || wish.choice === shiftId) return "match";
  return "other";
}

/** Das Wort am Namen im Raster: „wünscht Früh“, „ganzer Tag“, „kann nicht“, „noch keine Antwort“. */
export function wishWord(wish) {
  if (!wish) return "";
  if (!wish.choice) return "noch keine Antwort";
  if (wish.choice === WISH_CANNOT) return "kann nicht";
  if (wish.choice === WISH_ALL) return "ganzer Tag";
  return `wünscht ${wish.choice_label || "Schicht"}`;
}

/** „Halber Tag frei“ einer Person an einem Tag - der Text des Servers („ab 13:00 frei“) oder leer. */
export function freeText(view, userId, date) {
  return (view?.day_free || []).find((row) => row.user_id === userId && row.event_day === date)?.text || "";
}

/** Wer an diesem Tag in diesem Bereich schon zu der Zeit Dienst hat - eine Überschneidung sperrt der Server (409). */
export function busyAt(view, userId, cell) {
  if (!cell) return null;
  const from = Date.parse(cell.start_at);
  const to = Date.parse(cell.end_at);
  return (view?.shifts || []).find((shift) => shift.user_id === userId && shift.kind !== "break"
    && Date.parse(shift.start_at) < to && from < Date.parse(shift.end_at)) || null;
}

// ------------------------------------------------------------------ Besetzung je Schicht (Review #2718)
// Die einzige Quelle bleibt `staffing` am Bereich: „Besetzung je Schicht“ legt je Tag und Schicht einen Zeitraum genau mit den Zeiten
// der Zelle an. Die Zelle im Raster nimmt nur Zeiträume, die die Schicht überwiegend abdecken (Server: duty_shift_defs._covers_most).

/** Die Zellen eines Bereichs - auch beim Anlegen und mit den eigenen Zeiten, wie sie gerade im Formular stehen: je Tag und Schicht
 * `{ key, event_day, shift_id, name, start, end }`. `overrides`: Schicht → `{ mode: same|own|off, start, end }`. */
export function areaShiftCells(defs = [], days = [], overrides = {}) {
  const out = [];
  for (const day of days) {
    for (const def of defs) {
      if (def.days && !def.days.includes(day.key) && !def.days.includes(day.date)) continue;
      const own = overrides[def.id];
      if (own?.mode === "off") continue;
      const start = own?.mode === "own" ? own.start : def.start;
      const end = own?.mode === "own" ? own.end : def.end;
      if (!start || !end) continue;
      out.push({ key: `${day.date}|${def.id}`, event_day: day.date, shift_id: def.id, name: def.name, start, end });
    }
  }
  return out;
}

/** Die Besetzung eines Bereichs geteilt: Zeiträume, die genau einer Zelle entsprechen (`perShift`, je Zelle), und die übrigen. */
export function splitStaffing(staffing = [], cells = []) {
  const byTime = new Map(cells.map((cell) => [`${cell.event_day}|${cell.start}|${cell.end}`, cell.key]));
  const perShift = {};
  const free = [];
  for (const row of staffing) {
    const key = byTime.get(`${row.event_day}|${row.start}|${row.end}`);
    if (key && !perShift[key]) perShift[key] = { id: row.id || null, min: row.min, want: row.want };
    else free.push(row);
  }
  return { perShift, free };
}

/** „Besetzung je Schicht“ zurück in Zeiträume: je Zelle mit Mindest- oder Wunschzahl einer, mit den Zeiten der Zelle. */
export function shiftStaffingRows(cells = [], perShift = {}) {
  return cells.map((cell) => ({ cell, value: perShift[cell.key] }))
    .filter(({ value }) => value && ((Number(value.min) || 0) > 0 || (Number(value.want) || 0) > 0))
    .map(({ cell, value }) => ({ id: value.id || null, event_day: cell.event_day, start: cell.start, end: cell.end,
      min: Number(value.min) || 0, want: Math.max(Number(value.want) || 0, Number(value.min) || 0) }));
}

// ------------------------------------------------------------------ Tage einer Schicht (Review #2718: relativ zum Event)

const KEY_WORDS = { event: "Event-Tag", setup: "Aufbau-Tag", teardown: "Abbau-Tag" };
const KEY_TAILS = { event: "", setup: " vor dem Event", teardown: " nach dem Event" };

/** Der Plan-Tag zu einem Tag der Schicht - „event:2“ (so speichert der Server) oder ein Datum aus einer frühen Fassung. */
export function dayOfKey(days = [], key) {
  return days.find((day) => day.key === key || day.date === key) || null;
}

/** „Event-Tag 2“, „Aufbau-Tag 1 vor dem Event“ - für einen Tag, den es im Plan nicht mehr gibt. */
export function keyLabel(key) {
  const [kind, number] = String(key || "").split(":");
  return KEY_WORDS[kind] ? `${KEY_WORDS[kind]} ${number}${KEY_TAILS[kind]}` : String(key || "");
}

/** Die Tage einer Schicht, die es im Plan gibt, als Kennung (`null`: alle Tage) - so steht sie im Formular. */
export function presentKeys(def, days = []) {
  if (!def?.days) return null;
  return [...new Set(def.days.map((key) => dayOfKey(days, key)?.key).filter(Boolean))];
}

/** Eine leere Schicht fürs Formular. */
export function emptyShiftDef() {
  return { key: Math.random().toString(36).slice(2), id: null, name: "", start: "", end: "", days: null };
}

/** Die Schichten eines Satzes als Zeilen fürs Formular - an allen Tagen. */
export function defsFromSet(set) {
  return (set?.shifts || []).map((row) => ({ ...emptyShiftDef(), name: row.name, start: row.start, end: row.end }));
}

/** Der Stand der Abfrage in einem Satz: „Läuft bis Fr 13. März · 4 von 6 haben geantwortet“. */
export function wishRoundText(wishes, formatDeadline) {
  const round = wishes?.round;
  if (!round) return "";
  const who = `${wishes.answered} von ${wishes.invited} ${wishes.invited === 1 ? "hat" : "haben"} geantwortet`;
  if (round.open) return `Läuft bis ${formatDeadline(round.deadline_at)} · ${who}`;
  return `Beendet · ${who}`;
}

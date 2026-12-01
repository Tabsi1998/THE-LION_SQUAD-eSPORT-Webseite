// Dienstplan (#2635): Rechnung fürs Web - dieselbe Zeitregel wie der Server (backend/services/duty_time.py), damit die Vorschau im
// Formular zeigt, was gespeichert wird. Eingabe ist ein Tag des Events plus „von–bis“ in Wiener Uhr; ein Ende vor oder gleich dem
// Beginn heißt „nach Mitternacht“. In der Nacht eines Tages über Mitternacht (Sa 20:00 – So 02:00) gehört ein Beginn vor dem
// Tagesbeginn und spätestens zum Tagesende auf den nächsten Kalendertag. Zeitumstellung über `fromViennaInput` (lib/vienna):
// fehlende Uhrzeit rückt vor, doppelte meint die erste. Die Dauer kommt aus den Zeitpunkten.
import { dayNoon, fromViennaInput, viennaDay } from "@/lib/vienna";
import { formatClock, formatDuration, formatWeekday, formatWhen } from "@/lib/datetime";

const DAY_MS = 24 * 60 * 60 * 1000;
const MINUTE_MS = 60 * 1000;
const CLOCK = /^([01]\d|2[0-3]):([0-5]\d)$/;

// Farben der Bereiche: ruhige, gut unterscheidbare Töne - keine Rolle (Cyan heißt „du“, Orange „Problem“, Grün „frei“).
export const AREA_COLORS = ["#4FD1C5", "#B794F4", "#F687B3", "#63B3ED", "#D6BC8A", "#9AE6B4", "#F6AD55", "#A3BFFA"];

export const COVERAGE = {
  short: { label: "Lücke", word: "fehlt" },
  partial: { label: "Unter Wunsch", word: "unter Wunsch" },
  ok: { label: "Passt", word: "passt" },
  over: { label: "Zu viele", word: "zu viele" },
  free: { label: "Ohne Vorgabe", word: "ohne Vorgabe" },
};

export const HINT_LABELS = {
  tournament_match: "Eigenes Turnierspiel",
  tournament_registration: "Turnier-Anmeldung",
  no_break: "Ohne Pause",
  break_short: "Zu wenig Pause",
  rest: "Ruhezeit",
  outside: "Außerhalb der Event-Zeiten",
  understaffed: "Unter Mindestbesetzung",
  vacated: "Frei geworden",
  day_changed: "Tag geändert",
  reinstated: "Absage zurückgenommen",
  // Schichten (#2718)
  shift_moved: "Schicht geändert",
  wish_cannot: "Schicht-Wunsch: kann nicht",
  shift_day_gone: "Schicht ohne Tag",
};

// Dieselben Grenzen wie am Server (backend/services/duty_checks.py, RULE_LIMITS).
export const RULE_FIELDS = [
  { key: "break_minutes", label: "Pause (Minuten)", hint: "So viel Pause braucht ein langer Diensttag.", min: 0, max: 240 },
  { key: "break_after_minutes", label: "Pause ab (Minuten Dienst am Tag)", hint: "Vorgabe 360 = 6 Stunden.", min: 30, max: 1440 },
  { key: "max_block_minutes", label: "Höchstens am Stück (Minuten)", hint: "Länger ohne Pause gibt einen Hinweis.", min: 30, max: 1440 },
  { key: "rest_minutes", label: "Ruhe zwischen zwei Tagen (Minuten)", hint: "Vorgabe 660 = 11 Stunden.", min: 0, max: 1440 },
];
export const GRID_CHOICES = [5, 10, 15, 30, 60];

export function isClock(value) {
  return CLOCK.test(String(value || ""));
}

export function clockMinutes(value) {
  const match = CLOCK.exec(String(value || ""));
  return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}

/** Der Kalendertag danach - gezählt am Kalender, nicht 24 Stunden weiter (Tage mit 23 und 25 Stunden). */
export function nextDay(day) {
  return new Date(dayNoon(day).getTime() + DAY_MS).toISOString().slice(0, 10);
}

/** Endet der Tag erst am nächsten Kalendertag (nicht genau um 24:00)? */
export function crossesMidnight(day) {
  if (!day?.end_at) return false;
  return viennaDay(day.end_at) > String(day.date) && formatClock(day.end_at) !== "00:00";
}

/** Der Kalendertag eines Beginns - in der Nacht eines Tages über Mitternacht der nächste. */
export function baseDate(day, start) {
  const begin = clockMinutes(start);
  if (crossesMidnight(day) && day.start && day.end && begin !== null) {
    if (begin < clockMinutes(day.start) && begin <= clockMinutes(day.end)) return nextDay(day.date);
  }
  return day.date;
}

/** Tag + „von–bis“ → Zeitpunkte, Dauer und Hinweis „bis zum nächsten Tag“ - oder `error` mit dem Satz des Servers. */
export function resolveShift(day, start, end) {
  if (!day?.date) return { error: "Bitte einen Tag wählen." };
  if (!isClock(start)) return { error: "Der Beginn fehlt oder ist keine Uhrzeit (HH:MM)." };
  if (!isClock(end)) return { error: "Das Ende fehlt oder ist keine Uhrzeit (HH:MM)." };
  if (start === end) return { error: "Beginn und Ende sind gleich." };
  const first = baseDate(day, start);
  const last = clockMinutes(end) < clockMinutes(start) ? nextDay(first) : first;
  const startAt = fromViennaInput(`${first}T${start}`);
  const endAt = fromViennaInput(`${last}T${end}`);
  const minutes = Math.round((Date.parse(endAt) - Date.parse(startAt)) / MINUTE_MS);
  if (!(minutes > 0)) return { error: "Diese Uhrzeit gibt es in der Nacht der Zeitumstellung nicht – bitte Beginn oder Ende anpassen." };
  return { start_at: startAt, end_at: endAt, minutes, startDate: first, endDate: last, crosses: last !== day.date };
}

/** Eine Dauer in Worten wie überall (#1304): „4 Std.“, „4 Std. 30 Min.“, „30 Min.“. */
export function durationText(minutes) {
  return formatDuration(Math.max(0, Math.round(Number(minutes) || 0)) * MINUTE_MS);
}

/** „Sa 14. März“ - ein Kalendertag des Events. */
export function dayLabel(date) {
  return date ? formatWhen(dayNoon(date), { time: false, relative: false }) : "";
}

/** „12:00–16:00“, über Mitternacht mit dem Tag am Ende: „22:00–02:00 (So)“. */
export function rangeText(startAt, endAt) {
  const tail = viennaDay(endAt) !== viennaDay(startAt) && formatClock(endAt) !== "00:00" ? ` (${formatWeekday(endAt)})` : "";
  return `${formatClock(startAt)}–${formatClock(endAt)}${tail}`;
}

// Platz je Zeichen in der kleinen Schrift mit gleich breiten Ziffern, Innenabstand des Blocks und Platz für ein Symbol - großzügig
// gerechnet, damit nie etwas angeschnitten wird.
const CHAR_PX = 7.8;
const PAD_PX = 14;
const ICON_PX = 26;

/** Was in einen Block im Raster passt (Review #2635): die ganze Zeit, nur der Beginn, ein Symbol oder nichts - nie ein halbes Wort.
 * `kind`: full, start, icon, none; `text` nur bei full und start. */
export function blockLabel(shift, widthPx) {
  const fits = (text) => text.length * CHAR_PX + PAD_PX <= widthPx;
  if (shift?.kind === "break") {
    if (fits("Pause")) return { kind: "full", text: "Pause" };
    return { kind: widthPx >= ICON_PX ? "icon" : "none" };
  }
  const full = rangeText(shift.start_at, shift.end_at);
  if (fits(full)) return { kind: "full", text: full };
  const start = formatClock(shift.start_at);
  if (fits(start)) return { kind: "start", text: start };
  return { kind: widthPx >= ICON_PX ? "icon" : "none" };
}

/** Die Farbe eines Bereichs - gespeichert oder nach Reihenfolge aus der Liste. */
export function areaColor(area, index = 0) {
  return area?.color || AREA_COLORS[index % AREA_COLORS.length];
}

/** Die Zeitachse eines Tages im Raster: ganze Stunden um Tageszeit, Besetzung und Blöcke - mindestens sechs Stunden. Ein Aufbau-
 * oder Abbau-Tag ohne Event-Zeiten (#2635) zeigt ohne Blöcke 08:00–20:00. */
export function axisFor(day, items = []) {
  const extraDay = isExtraDay(day) ? [fromViennaInput(`${day.date}T08:00`), fromViennaInput(`${day.date}T20:00`)] : [];
  const points = [day?.door_at, day?.start_at, day?.end_at, ...extraDay, ...items.flatMap((item) => [item.start_at, item.end_at])]
    .filter(Boolean).map((value) => Date.parse(value)).filter((value) => !Number.isNaN(value));
  if (!points.length) return null;
  const hour = 60 * MINUTE_MS;
  let start = Math.floor(Math.min(...points) / hour) * hour;
  let end = Math.ceil(Math.max(...points) / hour) * hour;
  if (end - start < 6 * hour) end = start + 6 * hour;
  if (!day?.end_at && end - start < 12 * hour) end = start + 12 * hour;
  start = Math.min(start, end - hour);
  return { start, end, minutes: Math.round((end - start) / MINUTE_MS) };
}

/**
 * Wo ein Klick ins Raster einen Beginn ergibt, der genau an dieser Stelle liegt (Review #2635): Die Uhrzeit wird wie im Formular
 * gelesen (`baseDate`). Nach Mitternacht eines Tages, der nicht über Mitternacht geht, meinte „01:00“ den frühen Morgen desselben
 * Tages - dort ist das Raster nicht klickbar. `{ from, to }` in Minuten ab Beginn der Achse (der längste Abschnitt), sonst `null`.
 */
export function clickWindow(day, axis, step = 15) {
  let best = null;
  let run = null;
  for (let minute = 0; minute < axis.minutes; minute += step) {
    const at = axis.start + minute * MINUTE_MS;
    const clock = formatClock(at);
    if (Date.parse(fromViennaInput(`${baseDate(day, clock)}T${clock}`)) === at) {
      run = run ? { from: run.from, to: minute } : { from: minute, to: minute };
      if (!best || run.to - run.from > best.to - best.from) best = run;
    } else {
      run = null;
    }
  }
  return best;
}

/** Je Person eine Zeile im Bereich: ihre Dienste dort und ihre Pausen, nach dem ersten Beginn sortiert. */
export function lanesFor(areaId, date, shifts = []) {
  const here = shifts.filter((shift) => shift.area_id === areaId && shift.event_day === date);
  const lanes = new Map();
  for (const shift of here) {
    if (!lanes.has(shift.user_id)) lanes.set(shift.user_id, { userId: shift.user_id, name: shift.name, duties: [], breaks: [] });
    lanes.get(shift.user_id)[shift.kind === "break" ? "breaks" : "duties"].push(shift);
  }
  const first = (lane) => Math.min(...[...lane.duties, ...lane.breaks].map((shift) => Date.parse(shift.start_at)));
  return [...lanes.values()].sort((a, b) => first(a) - first(b) || String(a.name).localeCompare(String(b.name), "de"));
}

/** Was ein Abschnitt der Besetzung sagt: „1 von 2“, „3 von 2“, „2“. */
export function coverageText(segment) {
  if (!segment?.staffed) return `${segment?.count ?? 0}`;
  const target = segment.state === "partial" || segment.state === "over" ? segment.want || segment.min : segment.min || segment.want;
  return `${segment.count} von ${target}`;
}

/** Ein Satz für Vorlesehilfen und den Tooltip eines Abschnitts. */
export function coverageSentence(segment) {
  const range = rangeText(segment.start_at, segment.end_at);
  if (!segment.staffed) return `${range}: ${segment.count} eingeteilt, ohne Vorgabe`;
  const wish = segment.want && segment.want !== segment.min ? `, Wunsch ${segment.want}` : "";
  return `${range}: ${segment.count} eingeteilt, mindestens ${segment.min}${wish} – ${COVERAGE[segment.state]?.word || ""}`;
}

/** Ein Aufbau- oder Abbau-Tag des Plans (#2635) - ohne Event-Zeiten. */
export function isExtraDay(day) {
  return day?.kind === "setup" || day?.kind === "teardown";
}

/** Was über einem Tag steht: „Event 10:00–22:00“ bzw. „Aufbau-Tag“/„Abbau-Tag“. */
export function dayWindowText(day) {
  if (day?.kind === "setup") return "Aufbau-Tag, ohne Event-Zeiten";
  if (day?.kind === "teardown") return "Abbau-Tag, ohne Event-Zeiten";
  return `Event ${day?.start || "–"}${day?.end ? `–${day.end}` : ""}`;
}

/** Die Tage, an denen eingeteilt werden kann, als Auswahl. */
export function dayOptions(days = []) {
  return days.map((day) => [day.date, `${dayLabel(day.date)}${day.title ? ` · ${day.title}` : ""}`]);
}

/** Der Stand des Plans als Wort - „Entwurf“, „Veröffentlicht“, „Änderungen offen“. */
export function rosterState(view) {
  const roster = view?.roster;
  if (!roster || roster.published_version == null) return { key: "draft", label: "Entwurf" };
  if (view?.pending?.has_changes) return { key: "pending", label: "Änderungen offen" };
  return { key: "published", label: "Veröffentlicht" };
}

// ------------------------------------------------------------------------------------------------ Stufe 2: Wünsche

/** Was sich Eingeteilte wünschen können (#2635, Stufe 2) - dieselben Arten wie am Server (services/duty_requests.py, KINDS). Zu einer
 * Pause gehen nur andere Zeit und Sonstiges; bei „kann nicht“ und „Sonstiges“ braucht es einen Grund. */
export const REQUEST_KINDS = [
  { key: "time", label: "Andere Zeit", hint: "Tag und Uhrzeit, die dir passen.", breaks: true },
  { key: "area", label: "Anderer Bereich", hint: "Gleiche Zeit, anderer Bereich." },
  { key: "swap", label: "Tausch mit Person", hint: "Die andere Person sagt zuerst zu, dann entscheidet die Leitung." },
  { key: "cannot", label: "Kann nicht", hint: "Die Leitung sucht dann eine Lösung.", reason: true },
  { key: "other", label: "Sonstiges", hint: "Schreib kurz dazu, worum es geht.", breaks: true, reason: true },
];
export const REASON_MAX = 500;

/** Die Arten, die zu diesem Block passen. */
export function requestKindsFor(block) {
  return REQUEST_KINDS.filter((kind) => block?.kind !== "break" || kind.breaks);
}

/** Der Stand eines Wunsches als Plakette (StatusChip `kind`): offen wartet, bestätigt mit Haken, abgelehnt ein Problem, sonst erledigt. */
export const REQUEST_CHIP = { partner: "waiting", open: "waiting", approved: "joined", rejected: "problem", withdrawn: "done", declined: "problem", obsolete: "done" };

/** Kann zu diesem Block noch ein Wunsch abgegeben werden? Nur vor seinem Ende und nicht bei einem abgesagten Event. */
export function requestable(block, { now = Date.now(), cancelled = false } = {}) {
  if (!block || cancelled) return false;
  const end = Date.parse(block.end_at);
  return Number.isFinite(end) && end > now;
}

/** Der offene Wunsch zu einem Block - oder, wenn keiner offen ist, der zuletzt entschiedene (für die Antwort der Leitung). */
export function requestFor(blockId, requests = []) {
  const own = requests.filter((row) => row.shift_id === blockId);
  return own.find((row) => row.open) || own[0] || null;
}

/** Wogegen getauscht werden kann: veröffentlichte Dienste anderer Personen, die noch nicht vorbei sind - aus dem ganzen Plan. */
export function swapOptions(plan = [], { now = Date.now() } = {}) {
  const out = [];
  for (const day of plan) {
    for (const entry of day.areas || []) {
      for (const block of entry.blocks || []) {
        if (block.me || block.kind === "break" || !(Date.parse(block.end_at) > now)) continue;
        out.push({ id: block.id, name: block.name, area_id: entry.area_id, start_at: block.start_at, end_at: block.end_at, event_day: day.date });
      }
    }
  }
  return out.sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at) || String(a.name).localeCompare(String(b.name), "de"));
}

// ------------------------------------------------------------------------------------------------ Stufe 2: Vorlagen

/** Die höchste Besetzung eines Bereichs über alle Zeiträume - so viel nimmt eine Vorlage als Standard (Review #2635). */
export function highestStaffing(staffing = []) {
  const need = Math.max(0, ...staffing.map((row) => Number(row.min) || 0));
  const want = Math.max(need, ...staffing.map((row) => Number(row.want) || 0));
  return { min: need, want };
}

/** Ein Bereich als Vorlage: Name, Beschreibung, Aufgaben, Farbe und als Standard-Besetzung die höchste der Zeiträume - nie
 * Ansprechperson, Telefon, Standort oder Zeiten. */
export function templateFromArea(area) {
  return { name: String(area?.name || "").trim(), description: area?.description || "", tasks: area?.tasks || [], color: area?.color || null,
    ...highestStaffing(area?.staffing || []) };
}

/** Die Besetzung aus einer Vorlage: je Event-Tag ein Zeitraum über die Zeiten des Tages - nur, wenn die Vorlage eine nennt. Aufbau-
 * und Abbau-Tage haben keine Zeiten und bleiben leer. */
export function templateStaffing(template, days = []) {
  if (!template || !(Number(template.min) || Number(template.want))) return [];
  return days.filter((day) => !isExtraDay(day) && day.start && day.end).map((day) => ({
    event_day: day.date, start: day.start, end: day.end, min: Number(template.min) || 0, want: Math.max(Number(template.want) || 0, Number(template.min) || 0),
  }));
}

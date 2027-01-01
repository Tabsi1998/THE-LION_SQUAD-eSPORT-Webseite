// „Mein Dienst“ am Event (#2635 Stufe 3, Web: frontend/src/pages/public/EventDutyPage.jsx und lib/dutyRoster.js): dieselbe Antwort
// (GET /events/<event>/dienst), dieselben Wörter und dieselbe Rechnung - Wiener Zeit, Pausen im Dienst, in dem sie liegen. Was die
// Person sehen darf, entscheidet der Server: nur Eingeteilte eines veröffentlichten Plans (sonst 404), das Telefon der
// Ansprechperson nur im eigenen Bereich. Änderungswünsche (Stufe 2, Web: lib/dutyRoster.js und DutyRequestSheet) mit denselben Arten,
// derselben Grenze für den Grund und denselben Regeln, was zu welchem Block geht - der Server prüft alles noch einmal.
import { formatRange, formatWhen } from "./format";
import { asInstant, dayNoon, viennaDay, viennaTime } from "./vienna";
import type { StatusKindName } from "./statusKinds";

// ---------------------------------------------------------------- Übersicht „Mein Dienst“ (GET /users/me/duty → `rosters`)

/** Je Event mit veröffentlichtem eigenem Dienst eine Zeile (duty_roster.my_roster_rows am Server, RosterDutyList im Web). */
export type DutyRosterRow = {
  id: string;
  title: string;
  slug?: string | null;
  url?: string | null;
  starts_at?: string | null;
  ends_at?: string | null;
  blocks?: number | null;
  unseen?: boolean;
  cancelled?: boolean;
  parent?: string | null;
};

/** Die Zeilen aus der Antwort - nur brauchbare (mit Kennung); fehlt `rosters` (älterer Server), keine. */
export function rosterRows(data: unknown): DutyRosterRow[] {
  const rows = data && typeof data === "object" ? (data as { rosters?: unknown }).rosters : null;
  if (!Array.isArray(rows)) return [];
  return rows
    .filter((row): row is DutyRosterRow => Boolean(row) && typeof row === "object" && typeof (row as DutyRosterRow).id === "string" && Boolean((row as DutyRosterRow).id))
    .map((row) => ({ ...row, title: String(row.title || "Event") }));
}

/** Wohin die Zeile führt: „Mein Dienst“ des Events - mit Slug, sonst mit Kennung. */
export function rosterTarget(row: DutyRosterRow): string {
  return String(row.slug || row.id);
}

/** Die Zeile unter dem Titel wie im Web: „Nächster Dienst heute 12:00 · 2 Dienste · gehört zu Messe“. */
export function rosterLine(row: DutyRosterRow, now: Date = new Date()): string {
  const count = Math.max(0, Number(row.blocks) || 0);
  return [
    row.starts_at ? `Nächster Dienst ${formatWhen(row.starts_at, { now })}` : "Ohne Uhrzeit",
    count === 1 ? "1 Dienst" : `${count} Dienste`,
    row.parent ? `gehört zu ${row.parent}` : "",
  ].filter(Boolean).join(" · ");
}

export type DutyBlock = {
  id: string;
  kind?: "duty" | "break" | string;
  area_id?: string | null;
  event_day?: string | null;
  start_at: string;
  end_at: string;
  minutes?: number | null;
  /** Beginn und Ende als Uhrzeit in Wien („12:00“) - Vorgabe für „Andere Zeit“. */
  start?: string | null;
  end?: string | null;
};

export type DutyArea = {
  id: string;
  name: string;
  color?: string | null;
  description?: string | null;
  tasks?: string[] | null;
  place?: string | null;
  location?: string | null;
  contact_name?: string | null;
  /** Nur im eigenen Bereich - der Server schickt es sonst nie. */
  contact_phone?: string | null;
  mine?: boolean;
};

export type DutyPlanBlock = DutyBlock & { name: string; me?: boolean };
export type DutyPlanDay = { date: string; areas: Array<{ area_id: string; blocks: DutyPlanBlock[] }> };
export type DutyEventDay = { date: string; kind?: string | null; title?: string | null; start_at?: string | null; end_at?: string | null };

export type DutyView = {
  event: { id: string; name: string; slug?: string | null; status?: string | null; cancelled?: boolean; url?: string | null; days?: DutyEventDay[] };
  published_at?: string | null;
  /** Neu veröffentlicht und noch nicht gesehen - der erste Dienst leuchtet einmal. */
  first_seen?: boolean;
  mine: DutyBlock[];
  areas: DutyArea[];
  plan: DutyPlanDay[];
  /** Die eigenen Wünsche (offene zuerst vom Server, sonst die zuletzt entschiedenen) - fehlt bei einem älteren Server. */
  requests?: DutyRequest[];
  /** Tausch-Anfragen an die Person, die auf ihre Zusage warten. */
  incoming?: DutyIncoming[];
};

/** Ein eigener Änderungswunsch (duty_requests.helper_view am Server). */
export type DutyRequest = {
  id: string;
  shift_id: string;
  kind: string;
  kind_label?: string | null;
  status: string;
  status_label?: string | null;
  open?: boolean;
  wish_text?: string | null;
  answer?: string | null;
  partner_name?: string | null;
  in_plan?: boolean;
};

/** Eine Tausch-Anfrage an die Person: was sie übernimmt und was die andere Person dafür übernimmt. */
export type DutyIncoming = { id: string; from_name?: string | null; take_line?: string | null; give_line?: string | null };

export type DutyRow = DutyBlock & { breaks: DutyBlock[] };

// Farben der Bereiche wie im Web (AREA_COLORS): ruhige Töne - keine Rolle (Cyan heißt „du“, Orange „Problem“, Grün „frei“).
export const AREA_COLORS = ["#4FD1C5", "#B794F4", "#F687B3", "#63B3ED", "#D6BC8A", "#9AE6B4", "#F6AD55", "#A3BFFA"];

/** Die Farbe eines Bereichs - gespeichert oder nach Reihenfolge aus der Liste. */
export function areaColor(area: { color?: string | null } | null | undefined, index = 0): string {
  return area?.color || AREA_COLORS[index % AREA_COLORS.length];
}

/** Die Bereiche nach Kennung, mit Farbe. */
export function areasById(areas: DutyArea[] | null | undefined): Record<string, DutyArea & { color: string }> {
  return Object.fromEntries((areas || []).map((area, index) => [area.id, { ...area, color: areaColor(area, index) }]));
}

const time = (value: string) => asInstant(value).getTime();

/** Die eigenen Blöcke je Tag: Dienste mit den Pausen, die in ihnen liegen; Pausen ohne Dienst stehen für sich. */
export function myDays(mine: DutyBlock[] | null | undefined): Array<{ date: string; blocks: DutyRow[] }> {
  const all = mine || [];
  const duties = all.filter((block) => block.kind !== "break");
  const breaks = all.filter((block) => block.kind === "break");
  const placed = new Set<string>();
  const rows: DutyRow[] = duties.map((duty) => {
    const inside = breaks.filter((pause) => time(pause.start_at) >= time(duty.start_at) && time(pause.start_at) < time(duty.end_at));
    inside.forEach((pause) => placed.add(pause.id));
    return { ...duty, breaks: inside };
  });
  const loose: DutyRow[] = breaks.filter((pause) => !placed.has(pause.id)).map((pause) => ({ ...pause, breaks: [] }));
  const days = new Map<string, DutyRow[]>();
  for (const row of [...rows, ...loose].sort((a, b) => time(a.start_at) - time(b.start_at))) {
    const day = String(row.event_day || viennaDay(row.start_at));
    if (!days.has(day)) days.set(day, []);
    days.get(day)?.push(row);
  }
  return [...days.entries()].map(([date, blocks]) => ({ date, blocks }));
}

const WEEKDAYS = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];

/** „Sa 12. Dezember“ - ein Kalendertag des Events (ohne „heute“/„morgen“, wie im Web). */
export function dayLabel(date?: string | null): string {
  return date ? formatRange(dayNoon(date)) : "";
}

/** Die Uhrzeit in Wien: „14:00“. */
export function clock(value?: string | null): string {
  return value ? viennaTime(value, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : "";
}

/** „12:00–16:00“, über Mitternacht mit dem Tag am Ende: „22:00–02:00 (So)“. */
export function rangeText(startAt: string, endAt: string): string {
  const crosses = viennaDay(endAt) !== viennaDay(startAt) && clock(endAt) !== "00:00";
  const tail = crosses ? ` (${WEEKDAYS[dayNoon(viennaDay(endAt)).getUTCDay()]})` : "";
  return `${clock(startAt)}–${clock(endAt)}${tail}`;
}

/**
 * Eine Dauer in Worten wie im Web (durationText → formatDuration, docs/duration-cases.json): höchstens zwei Einheiten, die größte
 * zuerst - „4 Std.“, „4 Std. 30 Min.“, „30 Min.“, ab einem Tag „1 Tag 2 Std.“; ohne Dauer „0 Sek.“ (Review).
 */
export function durationText(minutes?: number | null): string {
  const total = Math.max(0, Math.round(Number(minutes) || 0));
  const days = Math.floor(total / 1440);
  const hours = Math.floor((total % 1440) / 60);
  const rest = total % 60;
  const dayWord = (count: number) => `${count} ${count === 1 ? "Tag" : "Tage"}`;
  if (days) return hours ? `${dayWord(days)} ${hours} Std.` : dayWord(days);
  if (hours) return rest ? `${hours} Std. ${rest} Min.` : `${hours} Std.`;
  if (rest) return `${rest} Min.`;
  return "0 Sek.";
}

/** „Stand vom Fr 27. November · 19:00“ - ohne „heute“, wie im Web. */
export function standText(publishedAt?: string | null): string {
  return publishedAt ? `Stand vom ${formatRange(publishedAt)} · ${clock(publishedAt)}` : "";
}

/** Der Zeitraum des Events oben: nur die Event-Tage, nicht Aufbau und Abbau. */
export function eventRange(days: DutyEventDay[] | null | undefined): string {
  const eventDays = (days || []).filter((day) => !day.kind || day.kind === "event");
  if (!eventDays.length || !eventDays[0].start_at) return "";
  return formatRange(eventDays[0].start_at, eventDays[eventDays.length - 1].end_at || eventDays[0].start_at);
}

/** Die Titel der Aufbau- und Abbau-Tage (und anderer Tage mit Titel) nach Datum. */
export function dayTitles(days: DutyEventDay[] | null | undefined): Record<string, string> {
  return Object.fromEntries((days || []).filter((day) => day.title).map((day) => [day.date, String(day.title)]));
}

/** Wo der Bereich ist: „Messehalle · Haupteingang“. */
export function areaWhere(area: Pick<DutyArea, "location" | "place"> | null | undefined): string {
  return [area?.location, area?.place].filter(Boolean).join(" · ");
}

/** Die Nummer zum Anrufen: nur Ziffern und „+“. */
export function phoneHref(phone: string): string {
  return `tel:${phone.replace(/[^0-9+]/g, "")}`;
}

// ---------------------------------------------------------------- Änderungswünsche (Stufe 2)

export type RequestKind = { key: "time" | "area" | "swap" | "cannot" | "other"; label: string; hint: string; breaks?: boolean; reason?: boolean };

/** Was sich Eingeteilte wünschen können - wie im Web (REQUEST_KINDS) und am Server (duty_requests.KINDS). */
export const REQUEST_KINDS: RequestKind[] = [
  { key: "time", label: "Andere Zeit", hint: "Tag und Uhrzeit, die dir passen.", breaks: true },
  { key: "area", label: "Anderer Bereich", hint: "Gleiche Zeit, anderer Bereich." },
  { key: "swap", label: "Tausch mit Person", hint: "Die andere Person sagt zuerst zu, dann entscheidet die Leitung." },
  { key: "cannot", label: "Kann nicht", hint: "Die Leitung sucht dann eine Lösung.", reason: true },
  { key: "other", label: "Sonstiges", hint: "Schreib kurz dazu, worum es geht.", breaks: true, reason: true },
];
export const REASON_MAX = 500;

/** Die Arten, die zu diesem Block passen: zu einer Pause nur andere Zeit und Sonstiges. */
export function requestKindsFor(block: Pick<DutyBlock, "kind"> | null | undefined): RequestKind[] {
  return REQUEST_KINDS.filter((kind) => block?.kind !== "break" || kind.breaks);
}

/** Geht zu diesem Block noch ein Wunsch? Nur vor seinem Ende und nicht bei einem abgesagten Event. */
export function requestable(block: Pick<DutyBlock, "end_at"> | null | undefined, { now = Date.now(), cancelled = false } = {}): boolean {
  if (!block || cancelled) return false;
  const end = Date.parse(block.end_at);
  return Number.isFinite(end) && end > now;
}

/** Der offene Wunsch zu einem Block - sonst der zuletzt entschiedene (für die Antwort der Leitung). */
export function requestFor(blockId: string, requests: DutyRequest[] | null | undefined): DutyRequest | null {
  const own = (requests || []).filter((row) => row.shift_id === blockId);
  return own.find((row) => row.open) || own[0] || null;
}

/** Die Art des Schilds zum Wunsch (#1306) wie REQUEST_CHIP im Web: offen wartet, bestätigt heißt „du bist dabei“,
 *  abgelehnt ist orange (rot ist nur „Läuft“), zurückgezogen und überholt ist vorbei. */
export const REQUEST_CHIP: Record<string, StatusKindName> = {
  partner: "waiting", open: "waiting", approved: "joined", rejected: "problem", withdrawn: "done", declined: "problem", obsolete: "done",
};

export function requestKind(status: string): StatusKindName {
  return REQUEST_CHIP[status] || "waiting";
}

export type SwapOption = { id: string; name: string; area_id: string; start_at: string; end_at: string; event_day: string };

/** Wogegen getauscht werden kann: Dienste anderer Personen aus dem ganzen Plan, die noch nicht vorbei sind. */
export function swapOptions(plan: DutyPlanDay[] | null | undefined, { now = Date.now() } = {}): SwapOption[] {
  const out: SwapOption[] = [];
  for (const day of plan || []) {
    for (const entry of day.areas || []) {
      for (const block of entry.blocks || []) {
        if (block.me || block.kind === "break" || !(Date.parse(block.end_at) > now)) continue;
        out.push({ id: block.id, name: block.name, area_id: entry.area_id, start_at: block.start_at, end_at: block.end_at, event_day: day.date });
      }
    }
  }
  return out.sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at) || String(a.name).localeCompare(String(b.name), "de"));
}

const CLOCK = /^([01][0-9]|2[0-3]):([0-5][0-9])$/;

/** „9:5“ oder „930“ wird nicht geraten - nur „HH:MM“ geht an den Server (der rechnet Tag, Nacht und Zeitumstellung). */
export function isClock(value: string | null | undefined): boolean {
  return CLOCK.test(String(value || "").trim());
}

// Die Wege am Server (routes/duty_roster_routes.py). „zurückziehen“ steht dort ohne Umlaut - zusammengesetzt, damit die Umlaut-Wache
// (lib/vienna.test.ts) nur sichtbare Texte prüft und nicht diesen Pfad.
const WITHDRAW = "zur" + "ueckziehen";

/** Wunsch abgeben, zurückziehen bzw. beim Tausch antworten - relativ zu /events/<event>/dienst. */
export const requestPaths = {
  create: "wuensche",
  withdraw: (requestId: string) => `wuensche/${encodeURIComponent(requestId)}/${WITHDRAW}`,
  answer: (requestId: string) => `wuensche/${encodeURIComponent(requestId)}/antwort`,
};

export type RequestForm = { kind: RequestKind["key"]; event_day: string; start: string; end: string; area_id: string; swap_shift_id: string; reason: string };

/** Was an den Server geht (POST /events/<event>/dienst/wuensche) - oder der Satz, was noch fehlt. */
export function requestPayload(block: DutyBlock, form: RequestForm): { payload?: Record<string, string | null>; problem?: string } {
  const kind = requestKindsFor(block).find((row) => row.key === form.kind);
  if (!kind) return { problem: "Bitte wählen, was du dir wünschst." };
  const reason = form.reason.trim();
  if (kind.reason && !reason) return { problem: "Bitte schreib kurz dazu, worum es geht." };
  const payload: Record<string, string | null> = { shift_id: block.id, kind: kind.key, reason: reason || null };
  if (kind.key === "time") {
    if (!isClock(form.start)) return { problem: "Der Beginn fehlt oder ist keine Uhrzeit (HH:MM)." };
    if (!isClock(form.end)) return { problem: "Das Ende fehlt oder ist keine Uhrzeit (HH:MM)." };
    if (form.start.trim() === form.end.trim()) return { problem: "Beginn und Ende sind gleich." };
    Object.assign(payload, { event_day: form.event_day || block.event_day || null, start: form.start.trim(), end: form.end.trim() });
  }
  if (kind.key === "area") {
    if (!form.area_id) return { problem: "Bitte einen Bereich wählen." };
    payload.area_id = form.area_id;
  }
  if (kind.key === "swap") {
    if (!form.swap_shift_id) return { problem: "Bitte einen Dienst zum Tauschen wählen." };
    payload.swap_shift_id = form.swap_shift_id;
  }
  return { payload };
}

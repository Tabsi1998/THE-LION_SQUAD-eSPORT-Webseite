// Teilnehmerliste der Event-Seite als Gesichter (#2676, Web: frontend/src/lib/participantGrid.js → eventParticipant… und
// lib/eventSeats.js): dieselben Regeln und Wörter wie im Web. Die Kopfzeile über der Liste ist die eine Stelle für
// Anmeldungen, Plätze und Warteliste - sie nimmt die Zahlen des Servers (`registration_summary`, die Tür zählt dort mit).
// Ob Einlass ist, entscheidet der Server (`registration_summary.admission_active`). Reine Rechnung, ohne React.
import type { EventRegistration } from "../types";

export type EventParticipantPhase = "before" | "checkin" | "after";
export type SummaryTone = "strong" | "quiet" | "warn" | "ok";
export type SummaryPart = { key: string; value: number | null; word: string; tone: SummaryTone };
export type EventParticipantSummary = { phase: EventParticipantPhase; parts: SummaryPart[]; share: number | null };

type SummaryCounts = {
  registered_count?: number | null;
  waitlist_count?: number | null;
  checked_in_seats?: number | null;
  reserved_seats?: number | null;
  spots_left?: number | null;
  admission_active?: boolean | null;
};

export type ParticipantEvent = {
  status?: string | null;
  max_participants?: number | null;
  public_phase?: { state?: string | null } | null;
  event_phase?: { state?: string | null } | null;
  registration_summary?: SummaryCounts | null;
  registrations?: EventRegistration[] | null;
  waitlist_registrations?: EventRegistration[] | null;
};

/** Anmeldungen, die einen Platz belegen. */
const SEATED = new Set(["approved", "registered", "checked_in"]);
/** Nach dem Ende oder abgesagt: keine Kopfzeile, kein Häkchen. */
const EVENT_OVER = new Set(["completed", "results_published", "archived", "cancelled"]);

function companionsOf(registration?: EventRegistration | null): number {
  return Math.max(0, Number(registration?.companion_count) || 0);
}

/** Plätze einer Anmeldung: die Person und ihre Begleitung - mindestens einer. */
export function seatsOf(registration?: EventRegistration | null): number {
  return Math.max(1, Number(registration?.seat_count) || 1 + companionsOf(registration));
}

/** Die Zeile unter dem Namen: „+1 Begleitung“, „+2 Begleitung“ - ohne Begleitung leer. Ältere Antworten rechnen aus den Plätzen. */
export function companionsLine(registration?: EventRegistration | null): string {
  const extra = Math.max(companionsOf(registration), seatsOf(registration) - 1);
  return extra ? `+${extra} Begleitung` : "";
}

/**
 * Wer als angemeldet steht (#2127, EV10): nur Angemeldete und Eingecheckte, die Warteliste getrennt. Die Verwaltung bekommt
 * alle Stände in einer Liste - Stornierte und Nicht-Erschienene gehören nicht in die Gesichter.
 */
export function participantLists(event?: ParticipantEvent | null): { active: EventRegistration[]; waitlist: EventRegistration[] } {
  const rows = event?.registrations || [];
  return {
    active: rows.filter((row) => !row.status || row.status === "registered" || row.status === "checked_in"),
    waitlist: [...rows.filter((row) => row.status === "waitlist"), ...(event?.waitlist_registrations || [])],
  };
}

/** Zustände, in denen eingelassen wird - wie ADMISSION_STATES am Server (services/event_registration.py). */
export const ADMISSION_STATES = new Set(["check_in", "live", "day_break", "paused"]);

/**
 * Der Einlass-Tisch der Leitung (Review #2676): Das Event ist im Check-in, läuft, macht Tagespause oder ist pausiert - und die
 * Person darf einchecken. Anders als `admission_active` hängt das nicht am ersten Eingelassenen: Sonst spränge die Liste beim
 * ersten Check-in nach oben, und „Rückgängig“ und ein offenes Notizfeld gingen verloren.
 */
export function admissionDesk(event?: (ParticipantEvent & { can_check_in?: boolean | null }) | null): boolean {
  const state = String(event?.public_phase?.state || event?.event_phase?.state || event?.status || "");
  return Boolean(event?.can_check_in) && ADMISSION_STATES.has(state);
}

/**
 * „before“ (Anmeldung), „checkin“ (Einlass) oder „after“. Einlass ist, wenn der Server es sagt
 * (`admission_active`: begonnen bzw. Check-in und schon jemand eingelassen) - ein Event ohne Einlass bleibt bei den Anmeldungen.
 */
export function eventParticipantPhase(event?: ParticipantEvent | null): EventParticipantPhase {
  const state = String(event?.public_phase?.state || event?.event_phase?.state || event?.status || "");
  if (EVENT_OVER.has(state) || event?.status === "cancelled") return "after";
  return event?.registration_summary?.admission_active === true ? "checkin" : "before";
}

function given(value: unknown): value is number | string {
  return value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));
}

function plural(count: number, one: string, many: string): string {
  return count === 1 ? one : many;
}

/**
 * Die Kopfzeile der Liste - getrennt nach Anmeldungen (Personen, die sich angemeldet haben) und Plätzen (samt Begleitung):
 * - vorher „6 Anmeldungen · 8 Plätze belegt · 22 frei“ (bzw. „voll“, ohne Grenze ohne „frei“; noch niemand: „Noch keine
 *   Anmeldung · 30 Plätze frei“), dazu „1 auf der Warteliste“. Balken: belegte an allen Plätzen.
 * - beim Einlass „6 von 8 Personen da · 2 fehlen noch“ bzw. „8 Personen da · alle da“ - Personen samt Begleitung.
 * Nach dem Ende keine Zeile. Ohne Zahlen vom Server zählt die Liste selbst.
 */
export function eventParticipantSummary(
  event: ParticipantEvent | null | undefined,
  registrations: EventRegistration[] | null | undefined,
  phase: EventParticipantPhase = eventParticipantPhase(event),
): EventParticipantSummary | null {
  if (phase === "after") return null;
  const counts = event?.registration_summary || {};
  const seated = (registrations || []).filter((row) => SEATED.has(String(row?.status || "")));
  const reserved = given(counts.reserved_seats) ? Math.max(0, Number(counts.reserved_seats)) : seated.reduce((sum, row) => sum + seatsOf(row), 0);
  const waiting = given(counts.waitlist_count) ? Math.max(0, Number(counts.waitlist_count)) : 0;
  const waitlist: SummaryPart[] = waiting ? [{ key: "waitlist", value: waiting, word: "auf der Warteliste", tone: "quiet" }] : [];
  if (phase === "checkin" && reserved) {
    const listed = seated.filter((row) => row.status === "checked_in").reduce((sum, row) => sum + seatsOf(row), 0);
    const present = Math.min(reserved, given(counts.checked_in_seats) ? Math.max(0, Number(counts.checked_in_seats)) : listed);
    const missing = reserved - present;
    const parts: SummaryPart[] = missing
      ? [
        { key: "present", value: present, word: `von ${reserved} ${plural(reserved, "Person", "Personen")} da`, tone: "strong" },
        { key: "missing", value: missing, word: plural(missing, "fehlt noch", "fehlen noch"), tone: "warn" },
      ]
      : [
        { key: "present", value: present, word: `${plural(present, "Person", "Personen")} da`, tone: "strong" },
        { key: "all", value: null, word: "alle da", tone: "ok" },
      ];
    return { phase, parts: [...parts, ...waitlist], share: present / reserved };
  }
  const max = Number(event?.max_participants) || 0;
  const free = max ? (given(counts.spots_left) ? Math.max(0, Number(counts.spots_left)) : Math.max(0, max - reserved)) : null;
  if (!reserved) {
    const open: SummaryPart[] = free ? [{ key: "free", value: free, word: plural(free, "Platz frei", "Plätze frei"), tone: "quiet" }] : [];
    return { phase, parts: [{ key: "registrations", value: null, word: "Noch keine Anmeldung", tone: "quiet" }, ...open, ...waitlist], share: max ? 0 : null };
  }
  const registered = given(counts.registered_count) ? Math.max(0, Number(counts.registered_count)) : seated.length;
  const parts: SummaryPart[] = [
    { key: "registrations", value: registered, word: plural(registered, "Anmeldung", "Anmeldungen"), tone: "strong" },
    { key: "seats", value: reserved, word: plural(reserved, "Platz belegt", "Plätze belegt"), tone: "strong" },
  ];
  if (free != null) parts.push(free ? { key: "free", value: free, word: "frei", tone: "quiet" } : { key: "free", value: null, word: "voll", tone: "quiet" });
  return { phase, parts: [...parts, ...waitlist], share: max ? Math.min(1, reserved / max) : null };
}

/** Ein Teil der Kopfzeile als Text: „8 Plätze belegt“, „voll“. */
export function summaryPartText(part: SummaryPart): string {
  return [part.value, part.word].filter((bit) => bit !== null && bit !== undefined && bit !== "").join(" ");
}

/** Die Kopfzeile, wie sie dasteht: „6 Anmeldungen · 8 Plätze belegt · 22 frei“. */
export function summaryLine(summary: EventParticipantSummary | null): string {
  return summary ? summary.parts.map(summaryPartText).filter(Boolean).join(" · ") : "";
}

/** Der Satz für Vorleser: „6 Anmeldungen, 8 Plätze belegt, 22 frei“. */
export function summarySpeech(summary: EventParticipantSummary | null): string {
  return summary ? summary.parts.map(summaryPartText).filter(Boolean).join(", ") : "";
}

/** Trägt die Kachel das Häkchen? Eingecheckt, solange es vor dem Ende zählt. */
export function showsCheckMark(registration: EventRegistration | null | undefined, phase: EventParticipantPhase): boolean {
  return registration?.status === "checked_in" && phase !== "after";
}

/** Beim Einlass trägt nur, wer noch fehlt, ein Schild („Fehlt noch“); die Warteliste steht ohnehin für sich. */
export function eventParticipantDeviation(registration: EventRegistration | null | undefined, phase: EventParticipantPhase): string {
  return registration?.status === "registered" && phase === "checkin" ? "Fehlt noch" : "";
}

/**
 * Kürzel ohne Bild (wie initials in frontend/src/lib/slotSource.js): die Anfangsbuchstaben von bis zu zwei Wörtern, auch bei
 * zusammengeschriebenen Namen (NeonFalke → NF). Emoji und Klammern am Wortanfang zählen nicht („[LSQ] Tabsi“ → LT).
 */
export function initials(label?: string | null): string {
  const text = String(label || "").trim();
  if (!text) return "";
  let words = text.split(/[\s_.-]+/).map((word) => word.replace(/^[^\p{L}\p{N}]+/u, "")).filter(Boolean);
  if (words.length === 1) {
    const parts = words[0].replace(/(\p{Ll})(\p{Lu})/gu, "$1 $2").split(" ").filter(Boolean);
    if (parts.length > 1) words = parts;
  }
  return words.slice(0, 2).map((word) => [...word][0] || "").join("").toUpperCase();
}

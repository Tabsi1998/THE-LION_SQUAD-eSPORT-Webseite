// Teilnehmer als Gesichter (#1330): Kopfzeile, Phase und die eine Abweichung je Kachel. Eingecheckt ist der Normalfall
// im Check-in und trägt nur ein kleines Häkchen am Bild; ein Schild bekommt nur, wer abweicht („Fehlt noch“,
// „Warteliste“, „Nicht erschienen“ …). Die Wörter der Schilder kommen aus lib/statusKinds.js.
import { seatsOf } from "@/lib/eventSeats";
import { shownSeats } from "@/lib/seats";

/** Anmeldungen, die einen Platz belegen. */
const SEATED = new Set(["approved", "registered", "checked_in"]);
/** Bestätigt, aber noch nicht eingecheckt. */
const AWAITING = new Set(["approved", "registered"]);
const AFTER_START = new Set(["live", "paused", "completed", "results_published", "archived", "cancelled"]);
const IN_CHECK_IN = new Set(["check_in", "checkin_open"]);

/** Wer nicht (mehr) mitspielt, steht am Ende - in dieser Reihenfolge, wie bisher: Warteliste, Abgelehnt, Abgemeldet,
 *  Nicht erschienen, Disqualifiziert. */
const TAIL_ORDER = { waitlist: 0, waitlisted: 0, rejected: 1, declined: 1, cancelled: 2, withdrawn: 2, no_show: 3, disqualified: 4 };

function registeredAt(row) {
  const ms = Date.parse(row?.created_at || "");
  return Number.isFinite(ms) ? ms : Infinity;
}

/**
 * Reihenfolge der Kacheln (#1330): nach dem Ende der Endplatz (Abnahme #1593), sonst nach Setzplatz, ohne Setzplatz
 * nach Anmeldung - der Zustand verschiebt niemanden, „Fehlt noch“ fällt als Schild auf. Nur Warteliste, Abgelehnte,
 * Abgemeldete (und wer nicht erschienen oder disqualifiziert ist) stehen am Ende.
 * @param {Map<string, number>} [finalRank] Anmeldung → Endplatz, nur nach dem Ende
 */
export function sortParticipants(registrations, finalRank = new Map()) {
  return (registrations || [])
    .map((row, index) => ({ row, index }))
    .sort((a, b) => {
      const rank = (finalRank.get(a.row.id) ?? Infinity) - (finalRank.get(b.row.id) ?? Infinity);
      if (rank) return rank;
      const tail = (TAIL_ORDER[a.row.status] ?? -1) - (TAIL_ORDER[b.row.status] ?? -1);
      if (tail) return tail;
      const seed = (Number(a.row.seed) || Infinity) - (Number(b.row.seed) || Infinity);
      if (seed) return seed;
      return (registeredAt(a.row) - registeredAt(b.row)) || a.index - b.index;
    })
    .map(({ row }) => row);
}

/** „before“ (Anmeldung), „checkin“ oder „after“ (läuft oder vorbei). */
export function participantPhase(tournament) {
  const status = String(tournament?.status || "");
  if (tournament?.started || AFTER_START.has(status)) return "after";
  if (IN_CHECK_IN.has(status)) return "checkin";
  return "before";
}

function countOf(registrations, statuses) {
  return (registrations || []).filter((row) => statuses.has(row?.status)).length;
}

/**
 * Die Kopfzeile der Liste: im Check-in „12 eingecheckt · 1 fehlt noch“ mit Anteil für den Balken, vorher
 * „13 angemeldet · 3 Plätze frei“ (Anteil an den Plätzen). Nach dem Start keine Zeile - dann zählt der Spielplan.
 * @returns {null | { phase, count, countWord, rest, restWord, restTone, share }}
 */
export function participantSummary(registrations, tournament) {
  const phase = participantPhase(tournament);
  if (phase === "after" || !(registrations || []).length) return null;
  if (phase === "checkin") {
    // Überbucht (#2904): öffentlich nie mehr als die Höchstzahl - die Fehlenden füllen nur bis dahin auf.
    const limit = Number(tournament?.max_participants) || 0;
    const present = shownSeats(countOf(registrations, new Set(["checked_in"])), limit);
    const missing = limit ? Math.min(countOf(registrations, AWAITING), Math.max(0, limit - present)) : countOf(registrations, AWAITING);
    const total = present + missing;
    return {
      phase,
      count: present,
      countWord: "eingecheckt",
      rest: missing || null,
      restWord: missing ? (missing === 1 ? "fehlt noch" : "fehlen noch") : present ? "alle da" : "",
      restTone: missing ? "warn" : "ok",
      share: total ? present / total : 0,
    };
  }
  const max = Number(tournament?.max_participants) || 0;
  const seated = shownSeats(countOf(registrations, SEATED), max);
  const free = max ? Math.max(0, max - seated) : null;
  return {
    phase,
    count: seated,
    countWord: "angemeldet",
    rest: free || null,
    restWord: free == null ? "" : free === 0 ? "voll" : free === 1 ? "Platz frei" : "Plätze frei",
    restTone: "quiet",
    share: max ? Math.min(1, seated / max) : null,
  };
}

/** Ein Teil der Kopfzeile als Text: „8 Plätze belegt“, „voll“. */
export function summaryPartText(part) {
  return [part?.value, part?.word].filter((bit) => bit !== null && bit !== undefined && bit !== "").join(" ");
}

/** Der ganze Satz der Kopfzeile, etwa für Vorleseprogramme: „12 eingecheckt, 1 fehlt noch“. */
export function participantSummaryText(summary) {
  if (!summary) return "";
  if (Array.isArray(summary.parts)) return summary.parts.map(summaryPartText).filter(Boolean).join(", ");
  const head = `${summary.count} ${summary.countWord}`;
  if (!summary.restWord) return head;
  return `${head}, ${summary.rest != null ? `${summary.rest} ` : ""}${summary.restWord}`;
}

/** Trägt die Kachel das Häkchen? Eingecheckt, solange es vor dem Start zählt - danach spielen ohnehin alle. */
export function showsCheckMark(registration, phase) {
  return registration?.status === "checked_in" && phase !== "after";
}

/**
 * Die eine Abweichung einer Kachel als Schild - oder null, wenn alles normal ist.
 * `{ status }` nimmt Art und Wort aus der Tabelle (Warteliste, Ausstehend, Abgelehnt, Nicht erschienen …),
 * `{ kind, label }` setzt die Art direkt („Fehlt noch“ im Check-in, orange wie alles, was fehlt).
 */
export function participantDeviation(registration, phase) {
  const status = registration?.status;
  if (!status || status === "checked_in") return null;
  if (AWAITING.has(status)) return phase === "checkin" ? { kind: "problem", label: "Fehlt noch" } : null;
  return { status };
}

// ---------------------------------------------------------------- Events (#2676)
// Dasselbe Raster auf der Event-Seite. Die Kopfzeile ist dort die eine Stelle für Anmeldungen, Plätze und Warteliste - sie
// nimmt die Zahlen des Servers (`registration_summary`); die Tür-Anmeldungen (#2127) zählen dort mit, auch wenn die
// öffentliche Liste sie nicht nennt.

/** Nach dem Ende oder abgesagt: keine Kopfzeile, kein Häkchen. */
const EVENT_OVER = new Set(["completed", "results_published", "archived", "cancelled"]);

/**
 * „before“ (Anmeldung), „checkin“ (Einlass) oder „after“. Ob Einlass ist, entscheidet der Server
 * (`registration_summary.admission_active`): begonnen bzw. Check-in und mindestens eine Anmeldung eingelassen - vor dem
 * Beginn nie. Ein Event ohne Einlass (online, Vereinsabend) bleibt so bei den Anmeldungen. Die App liest dasselbe Feld.
 */
export function eventParticipantPhase(event) {
  const state = String(event?.public_phase?.state || event?.event_phase?.state || event?.status || "");
  if (EVENT_OVER.has(state) || event?.status === "cancelled") return "after";
  return event?.registration_summary?.admission_active === true ? "checkin" : "before";
}

function given(value) {
  return value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));
}

function plural(count, one, many) {
  return count === 1 ? one : many;
}

/**
 * Die Kopfzeile der Event-Liste - die eine Stelle für diese Zahlen auf der Seite. Getrennt nach Anmeldungen (Personen,
 * die sich angemeldet haben) und Plätzen (samt Begleitung):
 * - vorher „6 Anmeldungen · 8 Plätze belegt · 22 frei“ (bzw. „voll“, ohne Grenze ohne „frei“; noch niemand: „Noch keine
 *   Anmeldung · 30 Plätze frei“), dazu „1 auf der Warteliste“. Balken: belegte an allen Plätzen.
 * - beim Einlass „11 von 12 Personen da · 1 fehlt noch“ bzw. „12 Personen da · alle da“ - Personen samt Begleitung.
 * Die Zahlen kommen vom Server (`registration_summary`, die Tür zählt dort mit); ohne sie zählt die Liste selbst.
 * @returns {null | { phase, parts: [{ key, value, word, tone }], share }}
 */
export function eventParticipantSummary(event, registrations, phase = eventParticipantPhase(event)) {
  if (phase === "after") return null;
  const counts = event?.registration_summary || {};
  const seated = (registrations || []).filter((row) => SEATED.has(row?.status));
  const reserved = given(counts.reserved_seats) ? Math.max(0, Number(counts.reserved_seats)) : seated.reduce((sum, row) => sum + seatsOf(row), 0);
  const waiting = given(counts.waitlist_count) ? Math.max(0, Number(counts.waitlist_count)) : 0;
  const waitlist = waiting ? [{ key: "waitlist", value: waiting, word: "auf der Warteliste", tone: "quiet" }] : [];
  if (phase === "checkin" && reserved) {
    const listed = seated.filter((row) => row.status === "checked_in").reduce((sum, row) => sum + seatsOf(row), 0);
    const present = Math.min(reserved, given(counts.checked_in_seats) ? Math.max(0, Number(counts.checked_in_seats)) : listed);
    const missing = reserved - present;
    const parts = missing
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
    const open = free ? [{ key: "free", value: free, word: plural(free, "Platz frei", "Plätze frei"), tone: "quiet" }] : [];
    return { phase, parts: [{ key: "registrations", value: null, word: "Noch keine Anmeldung", tone: "quiet" }, ...open, ...waitlist], share: max ? 0 : null };
  }
  const registered = given(counts.registered_count) ? Math.max(0, Number(counts.registered_count)) : seated.length;
  const parts = [
    { key: "registrations", value: registered, word: plural(registered, "Anmeldung", "Anmeldungen"), tone: "strong" },
    { key: "seats", value: reserved, word: plural(reserved, "Platz belegt", "Plätze belegt"), tone: "strong" },
  ];
  if (free != null) parts.push(free ? { key: "free", value: free, word: "frei", tone: "quiet" } : { key: "free", value: null, word: "voll", tone: "quiet" });
  return { phase, parts: [...parts, ...waitlist], share: max ? Math.min(1, reserved / max) : null };
}

/** Beim Einlass trägt nur, wer noch fehlt, ein Schild („Fehlt noch“); die Warteliste steht ohnehin für sich. */
export function eventParticipantDeviation(registration, phase) {
  return registration?.status === "registered" && phase === "checkin" ? { kind: "problem", label: "Fehlt noch" } : null;
}

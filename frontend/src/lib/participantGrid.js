// Teilnehmer als Gesichter (#1330): Kopfzeile, Phase und die eine Abweichung je Kachel. Eingecheckt ist der Normalfall
// im Check-in und trägt nur ein kleines Häkchen am Bild; ein Schild bekommt nur, wer abweicht („Fehlt noch“,
// „Warteliste“, „Nicht erschienen“ …). Die Wörter der Schilder kommen aus lib/statusKinds.js.

/** Anmeldungen, die einen Platz belegen. */
const SEATED = new Set(["approved", "registered", "checked_in"]);
/** Bestätigt, aber noch nicht eingecheckt. */
const AWAITING = new Set(["approved", "registered"]);
const AFTER_START = new Set(["live", "paused", "completed", "results_published", "archived", "cancelled"]);
const IN_CHECK_IN = new Set(["check_in", "checkin_open"]);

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
    const present = countOf(registrations, new Set(["checked_in"]));
    const missing = countOf(registrations, AWAITING);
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
  const seated = countOf(registrations, SEATED);
  const max = Number(tournament?.max_participants) || 0;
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

/** Der ganze Satz der Kopfzeile, etwa für Vorleseprogramme: „12 eingecheckt, 1 fehlt noch“. */
export function participantSummaryText(summary) {
  if (!summary) return "";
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

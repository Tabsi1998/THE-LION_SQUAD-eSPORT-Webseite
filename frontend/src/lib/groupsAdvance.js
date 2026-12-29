// Gruppenphase → K.-o.-Phase (#1778): Füllt der Server Plätze wie „Sieger Gruppe A“ im Baum, ist das keine Auslosung,
// sondern der Moment „Gruppe A beendet – diese ziehen ein“. Eine Regel für TV (lib/tvMoments) und Web-Baum
// (components/tls/bracket/bracketMotion).
import { slotDraw } from "@/lib/bracketGraph";
import { normalizeSource } from "@/lib/slotSource";

/** Herkunft „Platz n aus Gruppe X“ eines Platzes - nicht, solange er noch auf das Los wartet (`source.draw`). */
export function groupSourceOf(slot) {
  const source = normalizeSource(slot?.source);
  return source?.type === "group" && source.group_key && !slotDraw(slot) ? source : null;
}

const slotOf = (match, registrationId) => (match?.slots || []).find((slot) => slot?.registration_id === registrationId);

/**
 * Aus den Ereignissen von diffBracket: welche `draw`-Ereignisse Einzüge aus Gruppen sind (`events`), die Gruppen
 * (`groups`, sortiert) und ob danach kein Gruppenplatz im Baum mehr leer ist (`done`). Ohne Einzug `null`.
 */
export function groupsAdvance(events = [], matches = []) {
  const byId = new Map((matches || []).map((match) => [match.id, match]));
  const groupOf = (event) => groupSourceOf(slotOf(byId.get(event.matchId), event.registrationId));
  const advanced = events.filter((event) => event.type === "draw" && groupOf(event));
  if (!advanced.length) return null;
  const groups = [...new Set(advanced.map((event) => String(groupOf(event).group_key)))].sort((a, b) => a.localeCompare(b, "de", { numeric: true }));
  const done = (matches || []).every((match) => (match.slots || []).every((slot) => !groupSourceOf(slot) || slot.registration_id));
  return { events: advanced, groups, done };
}

/**
 * „Gruppe A beendet – diese ziehen ein“, „Gruppen A und B beendet …“ - oder „Gruppenphase beendet …“, sobald kein
 * Gruppenplatz im Baum mehr leer ist (`done`).
 */
export function groupsAdvanceText(advance) {
  const tail = "diese ziehen ein";
  if (advance?.done) return `Gruppenphase beendet – ${tail}`;
  const groups = advance?.groups || [];
  if (groups.length === 1) return `Gruppe ${groups[0]} beendet – ${tail}`;
  if (!groups.length) return `Gruppen beendet – ${tail}`;
  return `Gruppen ${groups.slice(0, -1).join(", ")} und ${groups[groups.length - 1]} beendet – ${tail}`;
}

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

// Besetzt ist ein Gruppenplatz mit Namen - oder als Freilos, wenn eine Gruppe weniger Aktive als Weiterkommer hat.
const seated = (slot) => Boolean(slot?.registration_id) || slot?.status === "bye";

/** Gruppen, die schon mindestens einen besetzten Platz im Baum haben, und ob gar kein Gruppenplatz mehr leer ist. */
function seatsOf(matches) {
  const started = new Set();
  let open = 0;
  let any = false;
  for (const match of matches || []) {
    for (const slot of match?.slots || []) {
      const source = normalizeSource(slot?.source);
      if (source?.type !== "group" || !source.group_key) continue;
      any = true;
      if (slotDraw(slot) || !seated(slot)) open += 1;
      else started.add(String(source.group_key));
    }
  }
  return { started, full: any && !open };
}

const byKey = (a, b) => a.localeCompare(b, "de", { numeric: true });

/**
 * Aus den Ereignissen von diffBracket: welche `draw`-Ereignisse Einzüge aus Gruppen sind (`events`), welche Gruppen
 * damit neu in den Baum kommen (`groups`, sortiert), ob damit der letzte Gruppenplatz besetzt ist (`done`) - und
 * aus welchen Gruppen nur jemand nachrückt (`late`: Gleichstand später entschieden, Eingezogener ausgefallen),
 * `count` Namen.
 * Ohne Einzug `null`.
 */
export function groupsAdvance(events = [], matches = [], previous = null) {
  const byId = new Map((matches || []).map((match) => [match.id, match]));
  const groupOf = (event) => groupSourceOf(slotOf(byId.get(event.matchId), event.registrationId));
  const advanced = events.filter((event) => event.type === "draw" && groupOf(event));
  if (!advanced.length) return null;
  const keys = [...new Set(advanced.map((event) => String(groupOf(event).group_key)))].sort(byKey);
  const before = seatsOf(previous);
  const groups = keys.filter((key) => !before.started.has(key));
  const late = keys.filter((key) => before.started.has(key));
  const done = seatsOf(matches).full && !before.full;
  return { events: advanced, groups, late, done, count: advanced.length };
}

/**
 * „Gruppe A beendet – diese ziehen ein“, „Gruppen A und B …“, „Gruppenphase beendet …“, sobald der letzte
 * Gruppenplatz besetzt ist (`done`) - oder „Aus Gruppe A rückt jemand nach“, wenn die Gruppe schon im Baum steht.
 */
export function groupsAdvanceText(advance) {
  const tail = "diese ziehen ein";
  if (advance?.done) return `Gruppenphase beendet – ${tail}`;
  const groups = advance?.groups || [];
  const list = (keys) => (keys.length === 1 ? keys[0] : `${keys.slice(0, -1).join(", ")} und ${keys[keys.length - 1]}`);
  if (groups.length) return `${groups.length === 1 ? "Gruppe" : "Gruppen"} ${list(groups)} beendet – ${tail}`;
  const late = advance?.late || [];
  const count = advance?.count || 1;
  if (late.length) return `Aus ${late.length === 1 ? "Gruppe" : "Gruppen"} ${list(late)} ${count > 1 ? `rücken ${count}` : "rückt jemand"} nach`;
  return `Gruppen beendet – ${tail}`;
}

// Aufruf-Karte der offenen Website (#1164): Ruft die Turnierleitung ein Spiel an eine Station, bekommt die Glocke die
// Meldung „Du bist dran: PC 3“ (Server: services/match_calls.py). Ist die Seite offen, wird daraus eine große Karte über
// der Seite - mit Station, Countdown und Gong. Wird der Aufruf zurückgenommen oder startet das Spiel, schließt sie.
// Die Frist („antreten bis“) rechnet der Server, wie für die Matchseite und den TV.

import { asInstant } from "./vienna";

export { MATCH_CALL_EVENT } from "./overlayGate";

// So lange nach der Frist kommt ein Aufruf noch groß - danach steht er nur noch in der Glocke.
export const CALL_LATE_MS = 5 * 60 * 1000;
// Ohne Frist: so lange nach dem Aufruf.
export const CALL_FRESH_MS = 10 * 60 * 1000;

const TITLE_PREFIX = "Du bist dran:";

function instant(value) {
  if (!value) return null;
  const time = asInstant(value)?.getTime?.();
  return Number.isFinite(time) ? time : null;
}

/** Eine Meldung der Glocke als Aufruf - oder null, wenn sie keiner ist. */
export function callFromNotification(item) {
  if (!item || item.kind !== "match_call") return null;
  const meta = item.meta || {};
  if (!meta.match_id) return null;
  const title = String(item.title || "");
  const fromTitle = title.startsWith(TITLE_PREFIX) ? title.slice(TITLE_PREFIX.length).trim() : "";
  return {
    id: item.id,
    matchId: meta.match_id,
    station: meta.station_text || fromTitle || "deiner Station",
    body: item.body || "",
    url: item.url || `/matches/${meta.match_id}`,
    calledAt: instant(meta.called_at || item.created_at),
    dueAt: instant(meta.report_by),
    withdrawn: Boolean(meta.withdrawn),
  };
}

function stale(card, now) {
  if (card.dueAt !== null) return now > card.dueAt + CALL_LATE_MS;
  return card.calledAt !== null && now > card.calledAt + CALL_FRESH_MS;
}

/**
 * Was die frischen Meldungen für die Karte bedeuten: `show` ist der neueste offene Aufruf (oder null), `close` die Spiele,
 * deren Karte zugehen soll (Aufruf zurückgenommen, Spiel gestartet). Null, wenn nichts davon dabei ist.
 *
 * Eine Rücknahme gilt nur für den Aufruf, den sie nennt (`called_at`), und ältere: War das Handy gesperrt oder offline,
 * kommen Rücknahme und neuer Aufruf desselben Spiels im selben Abruf - der neue Aufruf muss dann trotzdem groß kommen.
 */
export function callEventFrom(rows, now = Date.now()) {
  // Spiel -> bis zu welchem Aufruf (Zeitpunkt) die Karte zugeht. Ohne Zeitpunkt: alle Aufrufe dieses Spiels.
  const closedUpTo = new Map();
  const closeUpTo = (matchId, upTo) => {
    const until = upTo ?? Number.POSITIVE_INFINITY;
    closedUpTo.set(matchId, Math.max(closedUpTo.get(matchId) ?? Number.NEGATIVE_INFINITY, until));
  };
  const open = [];
  for (const item of rows || []) {
    if (item?.kind === "match_station" && item.meta?.match_id) {
      // Das Spiel hat angefangen: jeder Aufruf davor ist erledigt.
      closeUpTo(item.meta.match_id, instant(item.created_at));
      continue;
    }
    const card = callFromNotification(item);
    if (!card) continue;
    if (card.withdrawn) closeUpTo(card.matchId, instant(item.meta?.called_at) ?? instant(item.created_at));
    else open.push({ card, created: String(item.created_at || "") });
  }
  const closed = ({ card }) => {
    if (!closedUpTo.has(card.matchId)) return false;
    return card.calledAt === null || card.calledAt <= closedUpTo.get(card.matchId);
  };
  const candidates = open
    .filter((entry) => !closed(entry) && !stale(entry.card, now))
    .sort((a, b) => b.created.localeCompare(a.created));
  const show = candidates[0]?.card || null;
  if (!show && !closedUpTo.size) return null;
  return { show, close: [...closedUpTo.keys()] };
}

/** Wie viel vom Ring noch übrig ist: 1 direkt nach dem Aufruf, 0 bei „Jetzt geht es los“. */
export function callRingShare(card, now = Date.now()) {
  if (!card || card.dueAt === null || card.calledAt === null || card.dueAt <= card.calledAt) return 1;
  return Math.min(1, Math.max(0, (card.dueAt - now) / (card.dueAt - card.calledAt)));
}

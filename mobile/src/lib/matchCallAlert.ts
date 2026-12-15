// Aufruf-Karte der App (#1164): Ruft die Turnierleitung ein Spiel an eine Station, kommt „Du bist dran: PC 3“ (Server:
// services/match_calls.py). Ist die App offen - oder tippt man die Benachrichtigung an -, wird daraus eine große Karte
// mit Station, Countdown-Ring und „Jetzt geht es los“. Wird der Aufruf zurückgenommen oder startet das Spiel, schließt sie.
// Dieselben Regeln wie die Karte der Website (frontend/src/lib/matchCallAlert.js); die Frist rechnet der Server.

import type { UserNotification } from "../types";
import { asInstant } from "./vienna";

// So lange nach der Frist kommt ein Aufruf noch groß - danach steht er nur noch in der Glocke.
export const CALL_LATE_MS = 5 * 60 * 1000;
// Ohne Frist: so lange nach dem Aufruf.
export const CALL_FRESH_MS = 10 * 60 * 1000;

const TITLE_PREFIX = "Du bist dran:";

export type MatchCallCard = {
  id: string;
  matchId: string;
  station: string;
  body: string;
  url: string;
  calledAt: number | null;
  dueAt: number | null;
  withdrawn: boolean;
};

export type MatchCallEvent = { show: MatchCallCard | null; close: string[] };

function instant(value: unknown): number | null {
  if (!value || typeof value !== "string") return null;
  const time = asInstant(value).getTime();
  return Number.isFinite(time) ? time : null;
}

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

/** Eine Meldung als Aufruf - oder null, wenn sie keiner ist. */
export function callFromNotification(item: UserNotification | null | undefined): MatchCallCard | null {
  if (!item || item.kind !== "match_call") return null;
  const meta = item.meta || {};
  const matchId = text(meta.match_id);
  if (!matchId) return null;
  const title = String(item.title || "");
  const fromTitle = title.startsWith(TITLE_PREFIX) ? title.slice(TITLE_PREFIX.length).trim() : "";
  return {
    id: item.id,
    matchId,
    station: text(meta.station_text) || fromTitle || "deiner Station",
    body: item.body || "",
    url: item.url || `/matches/${matchId}`,
    calledAt: instant(meta.called_at || item.created_at),
    dueAt: instant(meta.report_by),
    withdrawn: Boolean(meta.withdrawn),
  };
}

/** Lange vorbei - dann nicht mehr groß. */
export function callStale(card: MatchCallCard, now: number = Date.now()): boolean {
  if (card.dueAt !== null) return now > card.dueAt + CALL_LATE_MS;
  return card.calledAt !== null && now > card.calledAt + CALL_FRESH_MS;
}

/**
 * Was frische Meldungen für die Karte bedeuten: `show` ist der neueste offene Aufruf (oder null), `close` die Spiele,
 * deren Karte zugehen soll (Aufruf zurückgenommen, Spiel gestartet). Null, wenn nichts davon dabei ist.
 *
 * Eine Rücknahme gilt nur für den Aufruf, den sie nennt (`called_at`), und ältere: Kommen Rücknahme und neuer Aufruf
 * desselben Spiels zusammen (Handy war offline), kommt der neue Aufruf trotzdem groß.
 */
export function callEventFrom(rows: Array<UserNotification | null | undefined>, now: number = Date.now()): MatchCallEvent | null {
  const closedUpTo = new Map<string, number>();
  const closeUpTo = (matchId: string, upTo: number | null) => {
    const until = upTo ?? Number.POSITIVE_INFINITY;
    closedUpTo.set(matchId, Math.max(closedUpTo.get(matchId) ?? Number.NEGATIVE_INFINITY, until));
  };
  const open: Array<{ card: MatchCallCard; created: string }> = [];
  for (const item of rows || []) {
    const startedMatch = item?.kind === "match_station" ? text(item.meta?.match_id) : "";
    if (startedMatch) {
      // Das Spiel hat angefangen: jeder Aufruf davor ist erledigt.
      closeUpTo(startedMatch, instant(item?.created_at));
      continue;
    }
    const card = callFromNotification(item);
    if (!card) continue;
    if (card.withdrawn) closeUpTo(card.matchId, instant(item?.meta?.called_at) ?? instant(item?.created_at));
    else open.push({ card, created: String(item?.created_at || "") });
  }
  const closed = ({ card }: { card: MatchCallCard }) => {
    const upTo = closedUpTo.get(card.matchId);
    if (upTo === undefined) return false;
    return card.calledAt === null || card.calledAt <= upTo;
  };
  const candidates = open
    .filter((entry) => !closed(entry) && !callStale(entry.card, now))
    .sort((a, b) => b.created.localeCompare(a.created));
  const show = candidates[0]?.card || null;
  if (!show && !closedUpTo.size) return null;
  return { show, close: [...closedUpTo.keys()] };
}

/** Wie viel vom Ring noch übrig ist: 1 direkt nach dem Aufruf, 0 bei „Jetzt geht es los“. */
export function callRingShare(card: MatchCallCard | null, now: number = Date.now()): number {
  if (!card || card.dueAt === null || card.calledAt === null || card.dueAt <= card.calledAt) return 1;
  return Math.min(1, Math.max(0, (card.dueAt - now) / (card.dueAt - card.calledAt)));
}

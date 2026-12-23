// Fast Lap vor Ort in der App (#1637, wie frontend/src/lib/fastLapEvent.js aus #1585): der Ziffernblock der
// Schnelleingabe, „Versuch 2 von 3“ und die Liste „Am Start / Als Nächstes“ (GET /f1/challenges/<id>/queue). Die
// Versuchsgrenze setzt der Server durch - hier steht nur, was angezeigt wird.
import { parseLapTime, showLapTime } from "./laptime";

/** Eine Zeile der Liste. Die Leitung bekommt dazu Kennung von Konto oder Gast (`user_id`/`guest_id`), alle anderen nicht. */
export type FastLapQueueRow = {
  id: string;
  state?: "on_track" | "waiting" | string | null;
  track_id?: string | null;
  station?: string | null;
  user_id?: string | null;
  guest_id?: string | null;
  is_guest?: boolean;
  display_name?: string | null;
  attempts_used?: number | null;
  position?: number | null;
};

export type FastLapQueue = {
  challenge_id?: string;
  max_attempts?: number | null;
  on_track?: FastLapQueueRow[];
  next?: FastLapQueueRow[];
  stations?: string[];
};

/** Der gewählte Fahrer der Schnelleingabe - ein Konto oder ein Gast ohne Konto. */
export type FastLapDriver = { id: string; name: string; kind: "user" | "guest"; context?: string; is_club_member?: boolean };

/** Die Tasten des Ziffernblocks - dieselbe Reihenfolge wie auf der Website. */
export const KEYPAD_KEYS = Object.freeze(["7", "8", "9", "4", "5", "6", "1", "2", "3", ":", "0", ","]);

const MAX_INPUT = 9; // „12:34,567“

/** Eine Taste auf den Text anwenden: Ziffern, „:“, „,“ (oder „.“), „back“, „clear“. */
export function keypadInput(text: string | null | undefined, key: string): string {
  const current = String(text ?? "");
  if (key === "clear") return "";
  if (key === "back") return current.slice(0, -1);
  const symbol = key === "." ? "," : key;
  if (/^\d$/.test(symbol)) {
    const comma = current.indexOf(",");
    if (comma >= 0 && current.length - comma > 3) return current;
    return current.length >= MAX_INPUT ? current : current + symbol;
  }
  if (!current || !/\d$/.test(current)) return current;
  if (symbol === ":" && !current.includes(":") && !current.includes(",")) return `${current}:`;
  if (symbol === "," && !current.includes(",")) return `${current},`;
  return current;
}

/** Was unter der Anzeige steht: die gelesene Zeit, „nicht lesbar“ oder nichts. */
export function timePreview(text: string | null | undefined): { ms: number | null; text: string; ok: boolean } {
  const ms = parseLapTime(text ?? "");
  if (ms === null || ms === undefined) return { ms: null, text: "", ok: false };
  if (Number.isNaN(ms) || ms <= 0) return { ms: null, text: "nicht lesbar", ok: false };
  return { ms, text: showLapTime(ms), ok: true };
}

function limitOf(max: number | null | undefined): number | null {
  const value = Number(max);
  return Number.isFinite(value) && value > 0 ? value : null;
}

/** „Versuch 2 von 3“ - der Versuch, der gerade gefahren wird. Ohne Grenze „Versuch 7“. */
export function attemptLabel(used: number | null | undefined, max: number | null | undefined): string {
  const done = Math.max(0, Number(used) || 0);
  const limit = limitOf(max);
  if (limit === null) return `Versuch ${done + 1}`;
  if (done >= limit) return limit === 1 ? "Versuch gefahren" : `Alle ${limit} Versuche gefahren`;
  return `Versuch ${done + 1} von ${limit}`;
}

export function canDriveAgain(used: number | null | undefined, max: number | null | undefined): boolean {
  const limit = limitOf(max);
  return limit === null || (Number(used) || 0) < limit;
}

/** Aus einer Zeile der Liste der Fahrer für die Schnelleingabe - nur mit Kennung (die bekommt nur die Leitung). */
export function driverFromRow(row: FastLapQueueRow | null | undefined): FastLapDriver | null {
  if (!row) return null;
  const name = row.display_name || (row.guest_id ? "Gast" : "Fahrer");
  if (row.guest_id) return { id: row.guest_id, name, kind: "guest" };
  if (row.user_id) return { id: row.user_id, name, kind: "user" };
  return null;
}

/** Steht dieser Fahrer gerade in dieser Zeile? */
export function sameDriver(row: FastLapQueueRow | null | undefined, driver: FastLapDriver | null | undefined): boolean {
  if (!row || !driver) return false;
  return driver.kind === "guest" ? row.guest_id === driver.id : row.user_id === driver.id;
}

/** Die Zeilen dieser Strecke - ältere Server ohne `track_id` zählen überall. */
export function rowsOnTrack(rows: FastLapQueueRow[] | null | undefined, trackId: string | null | undefined): FastLapQueueRow[] {
  return (rows || []).filter((row) => !trackId || !row.track_id || row.track_id === trackId);
}

/** Die zweite Zeile einer Listenzeile: „Simulator 1 · Versuch 2 von 3“. */
export function queueRowLine(row: FastLapQueueRow, max: number | null | undefined): string {
  return [row.station || "", attemptLabel(row.attempts_used, max)].filter(Boolean).join(" · ");
}

/** Welche Zeilen sind seit dem letzten Stand neu am Start? Beim ersten Stand keine - sonst hebt sich beim Öffnen alles. */
export function newlyOnTrack(previous: string[] | null, current: FastLapQueueRow[] | null | undefined): string[] {
  if (previous === null) return [];
  const before = new Set(previous);
  return (current || []).map((row) => row.id).filter((id) => !before.has(id));
}

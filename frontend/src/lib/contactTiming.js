import { asInstant } from "@/lib/vienna";
import { formatDuration } from "@/lib/datetime";

// Bearbeitungszeit einer Anfrage in der Inbox (#2252): wie lange bis zur ersten Antwort des Teams, oder wie lange sie schon wartet.
// Als erste Antwort zählt die früheste Antwort des Teams im Verlauf, ohne Verlauf der Haken „beantwortet“.
const WAITING = new Set(["new", "in_progress"]);

function instant(value) {
  if (!value) return null;
  const date = asInstant(value);
  return Number.isNaN(date.getTime()) ? null : date.getTime();
}

export function handlingTime(message, { now = new Date() } = {}) {
  const created = instant(message?.created_at);
  if (created === null) return "";
  const teamTimes = (message.replies || []).filter((reply) => reply.team !== false).map((reply) => instant(reply.at)).filter((at) => at !== null);
  const first = teamTimes.length ? Math.min(...teamTimes) : instant(message.answered_at);
  if (first !== null) return `Erste Antwort nach ${formatDuration(first - created)}`;
  if (WAITING.has(message.status)) return `Wartet seit ${formatDuration(asInstant(now).getTime() - created)}`;
  return "";
}

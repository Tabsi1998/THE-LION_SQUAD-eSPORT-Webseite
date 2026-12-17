// Melden im Team-, Turnier- und Match-Chat (#2640): dieselbe Form wie die App (mobile/src/lib/moderation.ts,
// reportPayload). Eine Gruppennachricht geht nicht als message_id mit - die gilt nur für Direktnachrichten -, sondern
// hängt mit Kennung und Wortlaut am Text. Der Server prüft die Kennung (services/report_context.py): Ort und
// Zusammenhang gibt es nur, wenn die gemeldete Person die Nachricht geschrieben hat und die meldende den Chat lesen darf.

export const QUOTE_MAX = 300;

/** Wer eine Gruppennachricht geschrieben hat - Chats tragen user_id, sonst die Kennung am Verfasser. */
export function groupMessageAuthorId(message) {
  return message?.user_id || message?.author?.id || "";
}

/** Darf diese Nachricht gemeldet werden? Nur fremde, noch vorhandene Nachrichten, nur angemeldet. */
export function canReportGroupMessage(message, me) {
  const author = groupMessageAuthorId(message);
  return Boolean(me?.id && message?.id && author && author !== me.id && !message.deleted_at);
}

/** Aus Begründung und Nachricht der Aufruf für POST /moderation/reports. */
export function groupReportPayload(message, details) {
  const text = String(details || "").trim();
  const quoted = String(message?.message || "").trim();
  const suffix = quoted ? `\n\nGemeldete Nachricht (${message.id}): „${quoted.slice(0, QUOTE_MAX)}“` : `\n\nGemeldete Nachricht: ${message.id}`;
  return { target_user_id: groupMessageAuthorId(message), category: "other", details: `${text}${suffix}`, message_id: null };
}

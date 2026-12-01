// Personensuche mit Grenze (#2700): Antwortet der Server mit 429, sagt er, wie lange es dauert. Die Suchen zeigen diesen
// Satz statt einer leeren Liste („nichts gefunden“ wäre falsch).
export const SEARCH_LIMIT_FALLBACK = "Zu viele Suchen. Bitte warte kurz.";

export function searchLimitHint(error) {
  if (error?.response?.status !== 429) return "";
  const detail = error.response.data?.detail;
  return typeof detail === "string" && detail.trim() ? detail : SEARCH_LIMIT_FALLBACK;
}

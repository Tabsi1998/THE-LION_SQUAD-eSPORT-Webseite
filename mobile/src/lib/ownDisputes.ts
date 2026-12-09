// „Deine Meldung – Entscheidung“ (#2173, #2124 TP4): wer ein Problem gemeldet hat, sieht auf der Matchseite, was daraus
// wurde - wie im Web (frontend/src/components/tls/results/OwnDisputes.jsx). Der Server liefert der meldenden Seite nur ihre
// eigenen Meldungen (match_public_view: `disputes`) mit `decision` („keep“ Ergebnis bleibt, „change“ korrigiert, „void“
// hinfällig) und der Begründung der Leitung.

export type OwnDispute = {
  at?: string | null;
  category?: string | null;
  decision?: string | null;
  decision_note?: string | null;
  kind?: string | null;
  reason?: string | null;
  resolved_at?: string | null;
  user_id?: string | null;
};

/** Die eigenen Meldungen zu einem Spiel, die neueste zuerst - ohne Liga-Verfahren (`kind`), die haben ihre eigene Karte. */
export function ownDisputes(match: { disputes?: unknown } | null | undefined, userId?: string | null, limit = 3): OwnDispute[] {
  if (!userId || !Array.isArray(match?.disputes)) return [];
  return (match.disputes as unknown[])
    .filter((row): row is OwnDispute => Boolean(row) && typeof row === "object" && (row as OwnDispute).user_id === userId && !(row as OwnDispute).kind)
    .sort((left, right) => String(right.at || "").localeCompare(String(left.at || "")))
    .slice(0, limit);
}

/** Was die Leitung entschieden hat - in einem Satz. */
export function disputeDecisionText(row: OwnDispute, league = false) {
  if (!row.resolved_at) return `Die ${league ? "Liga-Leitung" : "Turnierleitung"} prüft deine Meldung.`;
  if (row.decision === "keep") return "Entschieden: Das Ergebnis bleibt.";
  if (row.decision === "void") return "Erledigt: Die Meldung ist hinfällig.";
  return "Entschieden: Das Ergebnis wurde korrigiert.";
}

// Startplätze einer Liga-Anmeldung als Satz. Eigene Datei, weil die Startseite (lib/leagueHome) ihn braucht und
// sonst lib/leagueApplications ganz im Start-Bundle läge (#3119). lib/leagueApplications reicht ihn weiter.

/** Startplätze für die Ligaseite - ohne Grenze kein Satz. */
export function seatsLine(block) {
  if (!block?.slots) return "";
  if (block.slots_free > 0) return `${block.slots_free} von ${block.slots} Startplätzen frei`;
  if (!block.waitlist) return `Alle ${block.slots} Startplätze vergeben`;
  return block.waitlist_full ? `Alle ${block.slots} Startplätze vergeben, auch die Warteliste ist voll` : `Alle ${block.slots} Startplätze vergeben, die Warteliste ist offen`;
}

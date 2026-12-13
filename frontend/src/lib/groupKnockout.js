// Gruppenphase → K.-o.-Phase (#1778, Teil 2): Runden des Baums, ihre Namen und das Best of je Phase und Runde.
// Leere Felder heißen „wie die Phase“ bzw. „wie am Turnier“ – nichts davon ist fest verdrahtet.

/** Wie viele Runden der Baum hat: so viele, bis aus allen Weiterkommern einer übrig bleibt. */
export function knockoutRounds(groupCount, perGroup) {
  const entrants = Math.max(0, Number(groupCount) || 0) * Math.max(0, Number(perGroup) || 0);
  if (entrants < 2) return 0;
  let size = 1;
  let rounds = 0;
  while (size < entrants) { size *= 2; rounds += 1; }
  return rounds;
}

/** „Finale“, „Halbfinale“, „Viertelfinale“, „Achtelfinale“ – davor „Runde N“ (wie die Liga-Playoffs). */
export function roundLabel(round, total) {
  const left = total - round;
  return ["Finale", "Halbfinale", "Viertelfinale", "Achtelfinale"][left] || `Runde ${round}`;
}

const toNumber = (value) => {
  const number = parseInt(value, 10);
  return Number.isFinite(number) && number >= 1 ? number : null;
};

/** Formular → Anfrage. Leere Runden fallen weg; Runden außerhalb des Baums auch. */
export function bestOfPayload(form, totalRounds) {
  const rounds = Object.entries(form?.rounds || {})
    .map(([round, value]) => ({ round: Number(round), best_of: toNumber(value) }))
    .filter((row) => row.best_of && row.round >= 1 && row.round <= totalRounds)
    .sort((a, b) => a.round - b.round);
  return {
    group_best_of: toNumber(form?.group),
    knockout_best_of: toNumber(form?.knockout),
    best_of_rounds: rounds,
    bronze_best_of: toNumber(form?.bronze),
  };
}

/** Antwort des Servers (`GET …/groups/best-of`) → Formular. */
export function bestOfForm(data) {
  const text = (value) => (value ? String(value) : "");
  const rounds = {};
  for (const row of data?.knockout?.best_of_rounds || []) rounds[row.round] = text(row.best_of);
  return {
    group: text(data?.group_best_of),
    knockout: text(data?.knockout?.best_of),
    rounds,
    bronze: text(data?.knockout?.bronze_best_of),
  };
}

/** Was je Runde gilt, solange das Formular offen ist: Runde → Phase → Turnier. */
export function effectiveRoundBestOf(form, round, tournamentBestOf) {
  return toNumber(form?.rounds?.[round]) || toNumber(form?.knockout) || toNumber(tournamentBestOf) || 1;
}

/** Kurzer Weg für die Vorschau: „Gruppen Bo1 → Viertelfinale Bo3 → Halbfinale Bo3 → Finale Bo5“. */
export function formatPath(form, totalRounds, tournamentBestOf, { bronze = false } = {}) {
  const group = toNumber(form?.group) || toNumber(tournamentBestOf) || 1;
  const parts = [`Gruppen Bo${group}`];
  for (let round = 1; round <= totalRounds; round += 1) {
    parts.push(`${roundLabel(round, totalRounds)} Bo${effectiveRoundBestOf(form, round, tournamentBestOf)}`);
  }
  if (bronze && totalRounds >= 2) {
    parts.push(`Platz 3 Bo${toNumber(form?.bronze) || effectiveRoundBestOf(form, totalRounds, tournamentBestOf)}`);
  }
  return parts.join(" → ");
}

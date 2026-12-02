// Erfolge neu, Stufe 3 (#2741): das Jahr einer Vergabe nach Wiener Uhr - „Silvester dabei“ zeigt im Band das neue Jahr.
// Jahressieger und Saison-MVP zeigen stattdessen das Jahr der Saison (`band_year` vom Server).
export function viennaYear(value) {
  if (!value) return undefined;
  const when = new Date(value);
  if (Number.isNaN(when.getTime())) return undefined;
  return new Intl.DateTimeFormat("de-AT", { timeZone: "Europe/Vienna", year: "numeric" }).format(when);
}

/**
 * Was eine Medaille für Szene bzw. Wappen braucht (#2741): die neutrale Kennung, das Jahr der Saison für das Band und
 * das Jahr der Vergabe - und (Teil B) ob es eine Negativ- bzw. Fun-Plakette ist. Für jede Stelle, an der ein Abzeichen eine
 * Vergabe zeigt: <Badge {...sceneProps(award)} />.
 */
export function sceneProps(award) {
  return {
    scene: award?.scene_id, year: award?.band_year, awardYear: viennaYear(award?.earned_at),
    negative: Boolean(award?.is_negative || award?.negative),
  };
}

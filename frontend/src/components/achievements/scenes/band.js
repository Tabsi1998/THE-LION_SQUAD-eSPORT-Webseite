// Erfolge neu, Stufe 3 (#2741): das Jahr einer Vergabe nach Wiener Uhr - „Silvester dabei“ zeigt im Band das neue Jahr.
// Jahressieger und Saison-MVP zeigen stattdessen das Jahr der Saison (`band_year` vom Server).
export function viennaYear(value) {
  if (!value) return undefined;
  const when = new Date(value);
  if (Number.isNaN(when.getTime())) return undefined;
  return new Intl.DateTimeFormat("de-AT", { timeZone: "Europe/Vienna", year: "numeric" }).format(when);
}

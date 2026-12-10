/**
 * Öffentlich nie mehr Anmeldungen als Plätze (#2904): Hat die Turnierleitung bewusst überbucht, steht „32/32“ bzw.
 * „32 von 32 angemeldet“ - nicht „33 von 32“. Ohne Höchstzahl bleibt die Zahl, wie sie ist.
 */
export function shownSeats(taken, max) {
  const count = Math.max(0, Number(taken) || 0);
  const limit = Number(max) || 0;
  return limit > 0 ? Math.min(count, limit) : count;
}

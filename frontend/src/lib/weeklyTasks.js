// Wochen-Aufgaben (#1669): Rechnen für den Fortschrittsring und die Texte - ohne React, damit es testbar bleibt.

export const RING_SIZE = 40;
export const RING_RADIUS = 16;
export const RING_LENGTH = 2 * Math.PI * RING_RADIUS;

/**
 * Der Ring besteht aus einem Bogen je Schritt (Ziel 3 → drei Bögen). Erreichte Bögen werden nur über die Deckkraft
 * sichtbar - kein Strich wird animiert (nur transform/opacity, #1669). Jeder Bogen liegt fest, gedreht wird er nur
 * über das Attribut `transform`.
 */
export function ringSegments(progress, target) {
  const steps = Math.max(1, Math.min(20, Math.round(Number(target) || 1)));
  const reached = Math.max(0, Math.min(steps, Math.floor(Number(progress) || 0)));
  const gap = steps > 1 ? Math.min(4, RING_LENGTH / steps / 3) : 0;
  const length = RING_LENGTH / steps - gap;
  return Array.from({ length: steps }, (_, index) => ({
    key: index,
    rotate: -90 + (360 / steps) * index + (steps > 1 ? (gap / RING_LENGTH) * 180 : 0),
    dash: `${length.toFixed(2)} ${(RING_LENGTH - length).toFixed(2)}`,
    filled: index < reached,
  }));
}

/** „2 von 3“ - Fortschritt als Text für Screenreader und unter dem Ring. */
export function progressLabel(task) {
  const target = Math.max(1, Number(task?.target) || 1);
  const progress = Math.max(0, Math.min(target, Number(task?.progress) || 0));
  return `${progress} von ${target}`;
}

/** Der Wochenrahmen als „21.–27.12.“ aus den Tagen JJJJ-MM-TT (Wiener Tage vom Server, ohne Umrechnung). */
export function weekRange(starts, ends) {
  const parts = (value) => String(value || "").split("-").map(Number);
  const [, sm, sd] = parts(starts);
  const [, em, ed] = parts(ends);
  if (!sd || !ed) return "";
  return sm === em ? `${sd}.–${ed}.${em}.` : `${sd}.${sm}.–${ed}.${em}.`;
}

/** Kurzer Satz über der Liste - ruhig, ohne Druck. */
export function summaryLine(view) {
  const tasks = view?.tasks || [];
  if (!tasks.length) return "Diese Woche gibt es keine Aufgaben.";
  const done = tasks.filter((task) => task.done).length;
  if (done === tasks.length) return "Alle Aufgaben dieser Woche geschafft.";
  if (!done) return `${tasks.length} Aufgaben für Extra-XP - ganz ohne Eile.`;
  return `${done} von ${tasks.length} geschafft.`;
}

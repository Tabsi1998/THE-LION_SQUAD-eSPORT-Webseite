// Wochen-Aufgaben (#1669): Rechnen für den Fortschrittsring und die Texte - ohne React, damit es testbar bleibt.
import { formatRange } from "./datetime";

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

/** Der Wochenrahmen als „Mo 21. – So 27. Dezember“ aus den Wiener Tagen JJJJ-MM-TT vom Server (Form aus lib/datetime). */
export function weekRange(starts, ends, { now } = {}) {
  if (!starts || !ends) return "";
  return formatRange(String(starts).slice(0, 10), String(ends).slice(0, 10), now ? { now } : {});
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

/** Die XP einer Aufgabe: erledigt, was wirklich gutgeschrieben wurde (für Mitglieder mit Vereinsbonus) - so passt die
 * Zeile zur Summe darüber; offen, was die Aufgabe verspricht. */
export function taskXp(task) {
  if (task?.awarded && Number(task.awarded_xp) > 0) return Number(task.awarded_xp);
  return Number(task?.bonus) || 0;
}

/** Die Extra-XP, die dieser Abruf gerade erst gutgeschrieben hat (`just_awarded`) - nur sie feiern den Abschluss. */
export function justAwardedXp(view) {
  return (view?.tasks || []).filter((task) => task.just_awarded).reduce((sum, task) => sum + (Number(task.awarded_xp) || 0), 0);
}

/**
 * Hochzählen im Rang nach einer Gutschrift: von der alten zur neuen XP-Zahl (gesamt), mit eigenem Schlüssel zum
 * Abspielen. Fehlt ein Stand oder ginge es rückwärts, steht der neue Wert ohne Zählen da.
 */
export function rankCount(before, after, key) {
  const from = Number(before);
  const to = Number(after);
  if (!Number.isFinite(from) || !Number.isFinite(to) || from >= to) return null;
  return { from, key: String(key) };
}

// Wochen-Aufgaben (#1669): Rechnen für Ring und Texte, wie im Web (frontend/src/lib/weeklyTasks.js) - ohne React.
import { formatRange } from "./format";

export type WeeklyTask = {
  id: string;
  title: string;
  description?: string;
  source?: string;
  target: number;
  progress: number;
  done: boolean;
  bonus: number;
  awarded: boolean;
  awarded_xp?: number;
  just_awarded?: boolean;
};

export type WeeklyTasksView = {
  week: string;
  starts: string;
  ends: string;
  tasks: WeeklyTask[];
  done?: number;
  bonus_earned?: number;
  bonus_open?: number;
};

export const RING_SIZE = 40;
export const RING_RADIUS = 16;
export const RING_LENGTH = 2 * Math.PI * RING_RADIUS;

export type RingSegment = { key: number; rotate: number; dash: string; filled: boolean };

/** Ein Bogen je Schritt (Ziel 3 → drei Bögen); erreichte Bögen erscheinen nur über die Deckkraft. */
export function ringSegments(progress: number, target: number): RingSegment[] {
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

/** „2 von 3“. */
export function progressLabel(task: Pick<WeeklyTask, "progress" | "target">): string {
  const target = Math.max(1, Number(task?.target) || 1);
  const progress = Math.max(0, Math.min(target, Number(task?.progress) || 0));
  return `${progress} von ${target}`;
}

/** Erledigt: die gutgeschriebenen XP (für Mitglieder mit Vereinsbonus); offen: was die Aufgabe verspricht. */
export function taskXp(task: Pick<WeeklyTask, "awarded" | "awarded_xp" | "bonus">): number {
  if (task?.awarded && Number(task.awarded_xp) > 0) return Number(task.awarded_xp);
  return Number(task?.bonus) || 0;
}

/** Der Satz über der Liste - ruhig, ohne Druck. */
export function summaryLine(view: WeeklyTasksView | null): string {
  const tasks = view?.tasks || [];
  if (!tasks.length) return "Diese Woche gibt es keine Aufgaben.";
  const done = tasks.filter((task) => task.done).length;
  if (done === tasks.length) return "Alle Aufgaben dieser Woche geschafft.";
  if (!done) return `${tasks.length} Aufgaben für Extra-XP – ganz ohne Eile.`;
  return `${done} von ${tasks.length} geschafft.`;
}

/** „Mo 21. – So 27. Dezember“ aus den Wiener Tagen vom Server. */
export function weekRange(starts?: string, ends?: string, { now }: { now?: Date } = {}): string {
  if (!starts || !ends) return "";
  return formatRange(String(starts).slice(0, 10), String(ends).slice(0, 10), now ? { now } : {});
}

/** Die Extra-XP, die gerade erst gutgeschrieben wurden (`just_awarded`) - nur sie feiern den Abschluss. */
export function justAwardedXp(view: WeeklyTasksView | null): number {
  return (view?.tasks || []).filter((task) => task.just_awarded).reduce((sum, task) => sum + (Number(task.awarded_xp) || 0), 0);
}

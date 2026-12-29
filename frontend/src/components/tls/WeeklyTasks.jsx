import { useCallback, useEffect, useRef, useState } from "react";
import { Target } from "lucide-react";
import { api } from "@/lib/api";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { RING_RADIUS, RING_SIZE, justAwardedXp, progressLabel, ringSegments, summaryLine, taskXp, weekRange } from "@/lib/weeklyTasks";
import { CountUp } from "@/components/tls/motion/CountUp";
import "./weeklyTasks.css";

// Wochen-Aufgaben (#1669): drei Aufgaben je Woche für Extra-XP im Löwen-Rang - im Profil und auf Home. Keine
// Druck-Mechanik: kein Countdown, keine Serie, keine Strafe; eine verpasste Woche kostet nichts.
// Der Abschluss-Moment (Haken setzt sich, Extra-XP zählen hoch, Rang lädt nach) spielt nur, wenn dieser Abruf die
// Aufgabe gerade gutgeschrieben hat (`just_awarded`) - beim nächsten Laden steht der Haken einfach da.

export function TaskRing({ task }) {
  const [ready, setReady] = useState(false);
  // Erst nach dem ersten Bild umschalten, damit sich die Bögen sichtbar füllen (statt gefüllt aufzutauchen).
  useEffect(() => {
    const frame = typeof window !== "undefined" && window.requestAnimationFrame ? window.requestAnimationFrame(() => setReady(true)) : null;
    if (frame === null) setReady(true);
    return () => { if (frame !== null) window.cancelAnimationFrame?.(frame); };
  }, []);
  const center = RING_SIZE / 2;
  const segments = ringSegments(task.progress, task.target);
  return (
    <svg
      viewBox={`0 0 ${RING_SIZE} ${RING_SIZE}`} width={RING_SIZE} height={RING_SIZE} aria-hidden="true"
      className={`tls-wt-ring shrink-0 ${task.done ? "text-ok" : "text-brand"}`}
      data-ready={ready ? "true" : "false"} data-done={task.done ? "true" : "false"} data-celebrate={task.just_awarded ? "true" : "false"}
      data-testid={`weekly-task-ring-${task.id}`}
    >
      <circle cx={center} cy={center} r={RING_RADIUS} fill="none" stroke="currentColor" strokeOpacity="0.08" strokeWidth="3" />
      {segments.map((segment) => (
        <circle
          key={segment.key} cx={center} cy={center} r={RING_RADIUS} fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="butt"
          strokeDasharray={segment.dash} transform={`rotate(${segment.rotate} ${center} ${center})`}
          className="tls-wt-seg" data-filled={segment.filled ? "true" : "false"} style={{ "--tls-wt-i": segment.key }}
        />
      ))}
      <text x={center} y={center + 4} textAnchor="middle" className="tls-wt-count" fill="currentColor" fontSize="11" fontWeight="700">
        {Math.min(task.progress, task.target)}
      </text>
      <path className="tls-wt-check" d="M13 20.5l4.5 4.5L27 15.5" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function WeeklyTaskRow({ task }) {
  return (
    <li className="flex items-center gap-3 py-2.5" data-testid={`weekly-task-${task.id}`} data-done={task.done ? "true" : "false"}>
      <TaskRing task={task} />
      <div className="min-w-0 flex-1">
        <div className={`tls-type-card leading-tight ${task.done ? "text-white" : "text-white/90"}`}>{task.title}</div>
        {task.description ? <div className="tls-type-small text-quiet">{task.description}</div> : null}
        <div className="sr-only">{task.done ? "Geschafft" : progressLabel(task)}</div>
      </div>
      <div className={`tls-type-label tabular-nums whitespace-nowrap ${task.awarded ? "text-ok" : "text-quiet"}`} data-testid={`weekly-task-bonus-${task.id}`}>
        {task.awarded ? "✓ " : ""}+{taskXp(task)} XP
      </div>
    </li>
  );
}

/** Die Liste aus einem geladenen Stand - ohne eigenes Laden, für Tests und Vorschau. */
export function WeeklyTasksView({ view, compact = false }) {
  const tasks = view?.tasks || [];
  const earned = Number(view?.bonus_earned || 0);
  const fresh = justAwardedXp(view);
  return (
    <section className="border border-white/10 bg-[#121212] rounded-sm px-4 py-3" data-testid="weekly-tasks" aria-labelledby="weekly-tasks-title">
      <header className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="weekly-tasks-title" className="tls-type-label text-white inline-flex items-center gap-2">
          <Target className="w-4 h-4 text-brand" aria-hidden="true" /> Wochen-Aufgaben
          {view?.starts ? <span className="text-quiet font-normal">{weekRange(view.starts, view.ends)}</span> : null}
        </h2>
        {earned > 0 ? (
          <span className="tls-type-label text-ok tabular-nums" data-testid="weekly-tasks-earned">
            +<CountUp value={earned} from={earned - fresh} play={fresh > 0} format={(n) => Math.round(n).toLocaleString("de-DE")} /> XP im Löwen-Rang
          </span>
        ) : null}
      </header>
      {!compact ? <p className="mt-1 tls-type-small text-quiet" data-testid="weekly-tasks-summary">{summaryLine(view)}</p> : null}
      {tasks.length ? (
        <ul className="mt-1 divide-y divide-white/5">{tasks.map((task) => <WeeklyTaskRow key={task.id} task={task} />)}</ul>
      ) : compact ? <p className="mt-1 tls-type-small text-quiet">{summaryLine(view)}</p> : null}
    </section>
  );
}

// Was den Fortschritt ändern kann: Spiele, Fast Lap, Events, Turnier-Anmeldung und Check-in.
const INVALIDATING_RESOURCES = ["tournaments", "matches", "fastlap", "events"];

/** Lädt die eigenen Aufgaben. `onAwarded(xp)` meldet frisch gutgeschriebene Extra-XP - der Rang lädt dann nach. */
export function useWeeklyTasks(enabled = true, onAwarded = null) {
  const [view, setView] = useState(null);
  const awardedRef = useRef(onAwarded);
  useEffect(() => { awardedRef.current = onAwarded; }, [onAwarded]);
  const load = useCallback(() => {
    if (!enabled) return;
    // Über ein Promise, damit auch ein fehlender oder leerer Abruf (Tests, alte Antwort) nur „nichts zeigen“ heißt.
    Promise.resolve().then(() => api.get("/me/weekly-tasks")).then((response) => {
      const next = response?.data?.tasks ? response.data : null;
      setView(next);
      const fresh = justAwardedXp(next);
      if (fresh > 0) awardedRef.current?.(fresh);
    }).catch(() => {}); // Bewusst still: Nebenkasten, der letzte Stand bleibt stehen (beim ersten Laden: nichts).
  }, [enabled]);
  useEffect(() => { load(); }, [load]);
  // Ergebnis bestätigt, Runde gefahren, Check-in: der Fortschritt kommt ohne Neuladen (wie Rang und Listen der Seite).
  useApiInvalidation(load, INVALIDATING_RESOURCES, { debounceMs: 800 });
  return [view, load];
}

/** Lädt die eigenen Aufgaben der Woche und zeigt sie; ohne Antwort (Fehler) bleibt der Platz leer. */
export function WeeklyTasks({ compact = false, onAwarded = null }) {
  const [view] = useWeeklyTasks(true, onAwarded);
  if (!view) return null;
  return <WeeklyTasksView view={view} compact={compact} />;
}

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CalendarCheck, Plus, Target } from "lucide-react";
import { api } from "@/lib/api";
import { INPUT_CLASS } from "@/components/tls/FormFields";
import { Panel, errorText } from "./shared";

// Wochen-Aufgaben (#1669): den Vorrat pflegen, aus dem jede Woche drei Aufgaben gezogen werden. Gelöscht wird nichts -
// eine Aufgabe, die nicht mehr passt, ruht. Änderungen gelten ab der nächsten Woche; die laufende steht fest.

const EMPTY = { title: "", description: "", source: "match_played", target: 1, bonus: 25, active: true };

function TaskForm({ value, sources, limits, onSave, onCancel, busy, testId }) {
  const [draft, setDraft] = useState(value);
  const set = (key) => (event) => setDraft((old) => ({ ...old, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value }));
  const submit = (event) => {
    event.preventDefault();
    onSave({ ...draft, target: Number(draft.target), bonus: Number(draft.bonus) });
  };
  return (
    <form onSubmit={submit} className="grid gap-2 sm:grid-cols-2" data-testid={testId}>
      <input value={draft.title} onChange={set("title")} placeholder="Titel, z. B. Ein Spiel spielen" aria-label="Titel" maxLength={80} required className={`${INPUT_CLASS} sm:col-span-2`} data-testid={`${testId}-title`} />
      <input value={draft.description} onChange={set("description")} placeholder="Kurz erklärt (optional)" aria-label="Beschreibung" maxLength={200} className={`${INPUT_CLASS} sm:col-span-2`} data-testid={`${testId}-description`} />
      <label className="tls-type-small text-quiet">Was zählt
        <select value={draft.source} onChange={set("source")} className={INPUT_CLASS} data-testid={`${testId}-source`}>
          {sources.map((source) => <option key={source.value} value={source.value}>{source.label}</option>)}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label className="tls-type-small text-quiet">Wie oft
          <input type="number" min={limits.target[0]} max={limits.target[1]} value={draft.target} onChange={set("target")} className={INPUT_CLASS} data-testid={`${testId}-target`} />
        </label>
        <label className="tls-type-small text-quiet">Extra-XP
          <input type="number" min={limits.bonus[0]} max={limits.bonus[1]} step={5} value={draft.bonus} onChange={set("bonus")} className={INPUT_CLASS} data-testid={`${testId}-bonus`} />
        </label>
      </div>
      <label className="tls-type-small text-white/70 inline-flex items-center gap-2">
        <input type="checkbox" checked={draft.active} onChange={set("active")} data-testid={`${testId}-active`} /> Im Vorrat (wird gezogen)
      </label>
      <div className="flex gap-2 sm:justify-end">
        {onCancel ? <button type="button" onClick={onCancel} className="tls-btn tls-btn--quiet">Abbrechen</button> : null}
        <button type="submit" disabled={busy} className="tls-btn tls-btn--primary" data-testid={`${testId}-save`}>Speichern</button>
      </div>
    </form>
  );
}

export function WeeklyTasksTab() {
  const [data, setData] = useState(null);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [formKey, setFormKey] = useState(0);

  const load = useCallback(() => {
    Promise.resolve().then(() => api.get("/admin/weekly-tasks")).then((response) => setData(response?.data || null)).catch((err) => toast.error(errorText(err)));
  }, []);
  useEffect(() => { load(); }, [load]);

  const save = async (task, id = null) => {
    setBusy(true);
    try {
      if (id) await api.put(`/admin/weekly-tasks/${encodeURIComponent(id)}`, task);
      else await api.post("/admin/weekly-tasks", task);
      toast.success(id ? "Aufgabe gespeichert" : "Aufgabe angelegt");
      setEditing(null);
      setFormKey((key) => key + 1);
      load();
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (!data) return <p className="tls-type-small text-quiet" data-testid="weekly-tasks-admin-loading">Lädt …</p>;
  const label = Object.fromEntries((data.sources || []).map((source) => [source.value, source.label]));
  // Der Server nimmt nur bekannte Quellen an - fehlt das Wort trotzdem, steht kein Rohwert da.
  const counts = (source) => label[source] || "Andere Quelle";
  const limits = data.limits || { target: [1, 20], bonus: [10, 500] };
  const current = data.current?.tasks || [];
  return (
    <div className="space-y-6" data-testid="ach-weekly">
      <Panel title={`Diese Woche${data.current?.week ? ` (${data.current.week})` : ""}`} icon={CalendarCheck} hint="Sobald jemand die Woche aufruft, stehen ihre drei Aufgaben fest. Danach gelten Änderungen am Vorrat ab Montag." testId="weekly-tasks-current">
        {current.length ? (
          <ul className="space-y-1 tls-type-small">
            {current.map((task) => <li key={task.id}>{task.title} · {task.target}× {counts(task.source)} · +{task.bonus} XP</li>)}
          </ul>
        ) : <p className="tls-type-small text-quiet">{data.current ? "Keine aktive Aufgabe im Vorrat." : "Noch nicht gezogen – Änderungen am Vorrat gelten noch für diese Woche."}</p>}
      </Panel>
      <Panel title="Vorrat" icon={Target} hint="Fair und in einer normalen Woche erreichbar - keine Strafen, keine Serien. Ruhende Aufgaben werden nicht gezogen." testId="weekly-tasks-pool">
        <ul className="divide-y divide-white/5">
          {(data.tasks || []).map((task) => (
            <li key={task.id} className="py-3" data-testid={`weekly-pool-${task.id}`}>
              {editing === task.id ? (
                <TaskForm value={{ ...EMPTY, ...task }} sources={data.sources} limits={limits} busy={busy} onSave={(value) => save(value, task.id)} onCancel={() => setEditing(null)} testId="weekly-edit" />
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className={`tls-type-card leading-tight ${task.active ? "text-white" : "text-quiet"}`}>{task.title}{task.active ? "" : " · ruht"}</div>
                    <div className="tls-type-small text-quiet">{task.target}× {counts(task.source)} · +{task.bonus} XP</div>
                  </div>
                  <button type="button" onClick={() => setEditing(task.id)} className="tls-btn tls-btn--quiet" data-testid={`weekly-pool-edit-${task.id}`}>Bearbeiten</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </Panel>
      <Panel title="Neue Aufgabe" icon={Plus} testId="weekly-tasks-new">
        <TaskForm key={formKey} value={EMPTY} sources={data.sources || []} limits={limits} busy={busy} onSave={(value) => save(value)} testId="weekly-new" />
      </Panel>
    </div>
  );
}

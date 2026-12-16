import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { CheckField, SelectField, TextField } from "@/components/tls/FormFields";
import { copyPayload, copyTarget, nextYearStart } from "@/lib/itemCopies";

const WORDS = {
  fastlap: { title: "Fast Lap als Vorlage kopieren", label: "Titel", path: "fastlap" },
  event: { title: "Event als Vorlage kopieren", label: "Name", path: "event" },
};

// „Als Vorlage kopieren“ (#1658, aus #1385) für Fast Lap und Event: fragt nur Titel, Beginn und beim Fast Lap das
// Event; das Event wahlweise mit seinen Turnieren und Fast Laps. Die Kopie entsteht als Entwurf - danach geht es in
// ihre Bearbeitung. Am Handy ein Vollbild-Blatt, am PC von rechts (AdminSheet).
export function CopyItemSheet({ kind, item, onClose }) {
  const nav = useNavigate();
  const words = WORDS[kind];
  const [form, setForm] = useState(() => ({
    title: item?.title || item?.name || "", start_date: nextYearStart(item?.start_date), event_id: "", with_program: true,
  }));
  const [events, setEvents] = useState([]);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    if (kind !== "fastlap") return;
    api.get("/events?include_drafts=true").then(({ data }) => setEvents(Array.isArray(data) ? data : [])).catch(() => setEvents([]));
  }, [kind]);

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = async (event) => {
    event.preventDefault();
    if (!form.title.trim()) {
      setProblem(`Bitte einen ${words.label} angeben.`);
      return;
    }
    setSaving(true);
    setProblem("");
    try {
      const { data } = await api.post(`/copies/${words.path}/${encodeURIComponent(item.id)}`, copyPayload(kind, form));
      const extra = kind === "event" && form.with_program
        ? ` – mit ${(data.copied_tournaments || []).length} Turnieren und ${(data.copied_fastlaps || []).length} Fast Laps`
        : "";
      toast.success(`Als Entwurf angelegt${extra}.`);
      nav(copyTarget(kind, data.id));
    } catch (error) {
      setProblem(formatApiError(error?.response?.data?.detail) || "Kopieren ging nicht.");
      setSaving(false);
    }
  };

  return (
    <AdminSheet title={words.title} eyebrow="Als Vorlage" onClose={onClose} onSubmit={submit} saving={saving}
      submitLabel="Als Entwurf anlegen" savingLabel="Kopiere …" submitTestId="copy-item-submit" testId="copy-item-sheet" noValidate>
      <p className="tls-type-small text-white/55">
        Aus „{item?.title || item?.name}“: alle Einstellungen{kind === "fastlap" ? " und Strecken" : ""}, die Zeiten verschoben
        mit dem Beginn. Teilnehmer, {kind === "fastlap" ? "Rundenzeiten" : "Anmeldungen"} und Startgeld kommen nicht mit.
      </p>
      <TextField label={words.label} value={form.title} onChange={(v) => set("title", v)} required maxLength={200} testId="copy-item-title" />
      <TextField label="Beginn" type="datetime-local" value={form.start_date} onChange={(v) => set("start_date", v)} testId="copy-item-start"
        hint="Vorschlag: derselbe Wochentag ein Jahr später." />
      {kind === "fastlap" ? (
        <SelectField label="Event" value={form.event_id} onChange={(v) => set("event_id", v)} testId="copy-item-event"
          options={[["", "— ohne Event —"], ...events.map((e) => [e.id, e.name || e.title || e.slug])]} />
      ) : (
        <CheckField label="Mit seinen Turnieren und Fast Laps" checked={form.with_program} onChange={(v) => set("with_program", v)}
          testId="copy-item-program" hint="Sie entstehen ebenfalls als Entwürfe im neuen Event, um denselben Abstand verschoben. Liga-Staffeln nicht." />
      )}
      {problem ? <p className="tls-type-small text-warn" data-testid="copy-item-problem">{problem}</p> : null}
    </AdminSheet>
  );
}

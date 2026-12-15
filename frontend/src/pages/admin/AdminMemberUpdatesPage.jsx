import { useCallback, useEffect, useState } from "react";
import { Plus, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { TextAreaField, TextField } from "@/components/tls/FormFields";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { StatusChip } from "@/components/tls/StatusChip";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { formatWhen } from "@/lib/datetime";
import { sentenceHint } from "@/lib/memberUpdates";

// „Was ist neu“ für Mitglieder (#3056): die Redaktion schreibt nach einem Update ein paar Sätze in Alltagssprache und
// gibt sie frei. Erst dann sehen Mitglieder sie - einmal als Karte auf dem Dashboard und oben auf /neu. Ein Entwurf
// bleibt unsichtbar; Zurückziehen macht eine Notiz wieder zum Entwurf.

const PATH = "/admin/member-updates";
const CURRENT_VERSION = /^\d+\.\d+\.\d+$/.test(import.meta.env.VITE_APP_VERSION || "") ? import.meta.env.VITE_APP_VERSION : "";

function errorText(err) {
  return formatApiError(err?.response?.data?.detail);
}

export default function AdminMemberUpdatesPage() {
  const [rows, setRows] = useState(null);
  const [editing, setEditing] = useState(null);
  const confirm = useConfirm();

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(PATH);
      setRows(Array.isArray(data?.items) ? data.items : []);
    } catch (err) {
      setRows([]);
      toast.error(errorText(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const act = async (note, action) => {
    if (action === "publish" && !await confirm({
      title: "Update-Notiz freigeben?",
      description: "Mitglieder sehen sie danach einmal als Karte auf dem Dashboard und oben auf „Neu“.",
      confirmLabel: "Freigeben",
    })) return;
    try {
      await api.post(`${PATH}/${note.id}/${action}`);
      toast.success(action === "publish" ? "Freigegeben." : "Zurückgezogen – jetzt wieder ein Entwurf.");
      load();
    } catch (err) {
      toast.error(errorText(err));
    }
  };

  const remove = async (note) => {
    if (!await confirm({ title: "Update-Notiz löschen?", description: "Sie verschwindet auch bei den Mitgliedern.", confirmLabel: "Löschen" })) return;
    try {
      await api.delete(`${PATH}/${note.id}`);
      toast.success("Gelöscht.");
      load();
    } catch (err) {
      toast.error(errorText(err));
    }
  };

  return (
    <AdminLayout>
      <div className="max-w-4xl space-y-6" data-testid="admin-member-updates">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <div>
            <span className="tls-type-label text-brand">Content</span>
            <h1 className="tls-type-title mt-1 inline-flex items-center gap-2"><Sparkles className="w-6 h-6 text-brand" aria-hidden="true" /><ShortCaps>Was ist neu</ShortCaps></h1>
            <p className="tls-type-small text-white/60 mt-1 max-w-2xl">
              Nach einem Update zwei bis fünf Sätze in Alltagssprache: Was ist neu, was haben Mitglieder davon? Erst nach der Freigabe sichtbar.
            </p>
          </div>
          <button type="button" onClick={() => setEditing({})} className="tls-btn tls-btn--primary min-h-11 inline-flex items-center gap-2 px-4 tls-type-label rounded-sm" data-testid="member-updates-new">
            <Plus className="w-4 h-4" aria-hidden="true" /> Neue Notiz
          </button>
        </div>

        {rows === null ? <p className="tls-type-small text-white/60">Lade die Update-Notizen …</p> : null}
        {rows?.length === 0 ? (
          <p className="border border-dashed border-white/15 rounded-sm p-8 text-center text-white/55" data-testid="member-updates-empty">
            Noch keine Update-Notiz. Schreib nach dem nächsten Update ein paar Sätze für die Mitglieder.
          </p>
        ) : null}
        {rows?.length ? (
          <ul className="divide-y divide-white/10 border border-white/10 rounded-sm" data-testid="member-updates-list">
            {rows.map((note) => {
              const live = note.status === "published";
              return (
                <li key={note.id} className="p-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start" data-testid={`member-updates-row-${note.id}`}>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusChip kind={live ? "free" : "waiting"} label={live ? "Freigegeben" : "Entwurf"} pulse={false} testId={`member-updates-status-${note.id}`} />
                      {note.version ? <span className="tls-type-small text-quiet">Version {note.version}</span> : null}
                      {live && note.published_at ? <span className="tls-type-small text-quiet">seit {formatWhen(note.published_at)}</span> : null}
                    </div>
                    <h2 className="tls-type-card mt-1 break-words">{note.title}</h2>
                    <p className="tls-type-small text-white/65 mt-1 line-clamp-3 whitespace-pre-line break-words">{note.text}</p>
                  </div>
                  <div className="flex flex-wrap gap-2 sm:justify-end">
                    <button type="button" onClick={() => setEditing(note)} className="tls-btn tls-btn--quiet min-h-11 px-3 tls-type-label rounded-sm" data-testid={`member-updates-edit-${note.id}`}>Bearbeiten</button>
                    {live ? (
                      <button type="button" onClick={() => act(note, "unpublish")} className="tls-btn tls-btn--quiet min-h-11 px-3 tls-type-label rounded-sm" data-testid={`member-updates-unpublish-${note.id}`}>Zurückziehen</button>
                    ) : (
                      <button type="button" onClick={() => act(note, "publish")} className="tls-btn tls-btn--secondary min-h-11 px-3 tls-type-label rounded-sm" data-testid={`member-updates-publish-${note.id}`}>Freigeben</button>
                    )}
                    <button type="button" onClick={() => remove(note)} className="tls-btn tls-btn--danger min-h-11 px-3 tls-type-label rounded-sm" data-testid={`member-updates-delete-${note.id}`}>Löschen</button>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : null}
      </div>
      {editing ? <NoteSheet note={editing} onClose={() => setEditing(null)} onSaved={load} /> : null}
    </AdminLayout>
  );
}

function NoteSheet({ note, onClose, onSaved }) {
  const isNew = !note?.id;
  const [form, setForm] = useState({
    title: note.title || "",
    text: note.text || "",
    image_url: note.image_url || "",
    version: note.version || (isNew ? CURRENT_VERSION : ""),
  });
  const [saving, setSaving] = useState(false);
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const hint = sentenceHint(form.text);

  const submit = async (event) => {
    event.preventDefault();
    setSaving(true);
    try {
      if (isNew) await api.post(PATH, form);
      else await api.patch(`${PATH}/${note.id}`, form);
      toast.success(isNew ? "Als Entwurf gespeichert." : "Gespeichert.");
      onSaved();
      onClose();
    } catch (err) {
      toast.error(errorText(err));
    }
    setSaving(false);
  };

  return (
    <AdminSheet title={isNew ? "Neue Update-Notiz" : "Update-Notiz bearbeiten"} eyebrow="Was ist neu" onClose={onClose} onSubmit={submit} saving={saving} submitTestId="member-update-save" testId="member-update-sheet">
      <TextField label="Überschrift" value={form.title} onChange={(v) => set("title", v)} required maxLength={80} placeholder="Die Website lädt sich jetzt selbst neu" testId="member-update-title" />
      <TextAreaField label="Text" value={form.text} onChange={(v) => set("text", v)} rows={6} required testId="member-update-text"
        placeholder="Was ist neu, und was hast du davon? Ohne Technik-Wörter, so wie du es einem Mitglied erzählen würdest."
        hint={<span className={hint.ok ? "" : "text-warn"} data-testid="member-update-hint">{hint.text}</span>} />
      <TextField label="Version (optional)" value={form.version} onChange={(v) => set("version", v)} placeholder="1.140.0" testId="member-update-version" />
      <ImageUpload value={form.image_url} onChange={(v) => set("image_url", v)} label="Bild (optional)" testId="member-update-image" variant="wide" allowLibrary />
    </AdminSheet>
  );
}

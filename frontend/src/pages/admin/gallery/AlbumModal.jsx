// Galerie (#223): Album anlegen und bearbeiten.
import { useState } from "react";
import { api, formatRequestError } from "@/lib/api";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid } from "@/components/tls/AdminForm";
import { CheckField, FieldLabel, SelectField, TextAreaField, TextField } from "@/components/tls/FormFields";
import { GermanDateField } from "@/components/tls/GermanDateField";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { toast } from "sonner";
import { ALBUM_VISIBILITY } from "./shared";
import { albumForm, albumPayload, slugFrom } from "./albumForm";

export function AlbumModal({ album, events, onClose, onSaved }) {
  const isNew = !album?.id;
  const [form, setForm] = useState(() => albumForm(album));
  const [saving, setSaving] = useState(false);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = albumPayload(form);
      if (isNew) await api.post("/gallery", payload);
      else await api.patch(`/gallery/${album.id}`, payload);
      toast.success("Gespeichert.");
      onSaved();
      onClose();
    } catch (err) {
      toast.error(formatRequestError(err, "Album konnte nicht gespeichert werden.", { slug: form.slug, title: form.title }));
    }
    setSaving(false);
  };

  // Seitenblatt statt Fenster (#435).
  return (
    <AdminSheet title={isNew ? "Neues Album" : "Album bearbeiten"} eyebrow="Galerie" onClose={onClose} onSubmit={submit} saving={saving} submitTestId="album-save" testId="album-sheet">
      <FormGrid>
        <TextField label="Titel" value={form.title} onChange={(v) => { set("title", v); if (isNew && !form.slug) set("slug", slugFrom(v)); }} testId="album-title" required />
        <TextField label="Slug" value={form.slug} onChange={(v) => set("slug", v)} testId="album-slug" required />
      </FormGrid>
      <TextAreaField label="Beschreibung" value={form.description} onChange={(v) => set("description", v)} rows={2} testId="album-description" />
      <FieldLabel label="Cover-Bild">
        <ImageUpload value={form.cover_url} onChange={(v) => set("cover_url", v)} testId="album-cover" variant="wide" allowLibrary />
      </FieldLabel>
      <FormGrid>
        <SelectField label="Verknüpftes Event" value={form.event_id || ""} onChange={(v) => set("event_id", v)} options={[["", "— keines —"], ...events.map((e) => [e.id, e.name])]} testId="album-event" />
        <GermanDateField id="gallery-taken-at" label="Aufgenommen am" value={form.taken_at || ""} onChange={(v) => set("taken_at", v)} testId="gallery-taken-at" />
        <SelectField label="Sichtbarkeit" value={form.visibility} onChange={(v) => set("visibility", v)} options={Object.entries(ALBUM_VISIBILITY)} testId="album-visibility" />
        <TextField label="Sortierung" value={form.order_index} onChange={(v) => set("order_index", v)} testId="album-order" />
      </FormGrid>
      <CheckField label="Veröffentlicht" checked={form.published} onChange={(v) => set("published", v)} testId="album-published" />
    </AdminSheet>
  );
}
